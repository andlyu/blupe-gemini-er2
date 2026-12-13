import asyncio
from io import BytesIO
import json
import math
import time
from urllib import request

import numpy as np
import pytest

import canonical_trajectory as canonical
from er2_policy import ENDPOINT, ER2Adapter, METHOD, MODEL_ID, PROVIDER, decode_candidate
from remote_yam.cameras import CameraFrame
from remote_yam.controller import RunnerController
from remote_yam.providers import PolicyComplete
from remote_yam.robocurve_trajectory import InvalidMove
from remote_yam.session import MAX_WAYPOINTS_PER_PACKET, SessionAPIError, _trajectory_waypoints
from serve import ER2SessionAPI, LocalPlayground, RUN_CREDENTIALS, make_app

ARMS = ("left", "right")
STATIONS = ("yam-1", "robot-ba8413962083809c")
SESSION, EPISODE, LEASE = "offline-session", "ep_offline", "offline-lease"


class Cameras:
    reads = 0

    def capture(self, observation):
        self.reads += 1
        return [CameraFrame(name, b"synthetic-jpeg-" + name.encode(), 123.0)
                for name in ("left", "top", "right")]


def observation():
    return {
        "source": "simulation", "episode_id": EPISODE, "lease_id": LEASE,
        "step_id": 0, "settled": True,
        "left_gripper": 0.9992793312193716, "right_gripper": 0.9992793312193716,
        "left_joints_deg": np.rad2deg([-.0311, .794, .6167, -.3748, -.0364, -.0246]).tolist(),
        "right_joints_deg": np.rad2deg([-.0227, .7929, .6193, -.3794, -.033, -.028]).tolist(),
    }


def result(targets=None, *, name="move_to", call_id=None, finish="STOP"):
    args = {"targets": targets, "note": "Fixture motion."}
    if name == "done":
        args = {"summary": "Fixture finished.", "hindsight": "none"}
    if name == "give_up":
        args = {"reason": "Fixture blocked.", "hindsight": "none"}
    call = {"name": name, "args": args}
    if call_id is not None:
        call["id"] = call_id
    return {"modelVersion": MODEL_ID, "candidates": [{
        "finishReason": finish, "content": {"role": "model", "parts": [
            {"thought": True, "text": "Opaque fixture thought", "thoughtSignature": "opaque-a"},
            {"functionCall": call, "thoughtSignature": "opaque-b"},
        ]},
    }]}


def model_fixture(*replies, station="yam-1"):
    policy = ER2Adapter("fixture-key", runner_name="Fixture Runner", camera_source=Cameras())
    policy.configure_robot_workspace(station)
    posted = []
    responses = iter(replies)

    def model_open(req, timeout):
        assert req.full_url == ENDPOINT and req.get_method() == "POST"
        assert req.get_header("X-goog-api-key") == "fixture-key"
        assert timeout == 25
        posted.append(json.loads(req.data))
        try:
            reply = next(responses)
        except StopIteration:
            reply = replies[-1]
        return BytesIO(json.dumps(reply).encode())

    policy._urlopen = model_open
    return policy, posted


def station_spy(monkeypatch, observed, *, timeout=False):
    received = []
    api = ER2SessionAPI("https://offline.invalid", supports_trajectories=True)
    api._session_capabilities[SESSION] = "fixture-capability"

    def transport(req, timeout_s=None, **kwargs):
        assert req.full_url == f"https://offline.invalid/v1/sessions/{SESSION}/trajectories"
        assert req.get_method() == "POST"
        assert req.get_header("Authorization") == "Bearer fixture-capability"
        wire = json.loads(req.data)
        now = time.time()
        wire.update(type="joint_trajectory", session_id=SESSION, dispatched_at=now)
        parsed = canonical.parse_joint_trajectory(
            wire, expected_session_id=SESSION, expected_episode_id=EPISODE,
            expected_lease_id=LEASE, expected_step_id=observed["step_id"], now_s=now,
        )
        grips = canonical.resolve_gripper_waypoints(
            parsed, left_start=observed["left_gripper"], right_start=observed["right_gripper"],
        )
        received.append((wire, parsed, grips))
        if timeout:
            raise TimeoutError("fixture response lost after dispatch")
        return BytesIO(json.dumps({
            "schema_version": 1, "accepted": True, "duplicate": False,
            "session_id": SESSION, "episode_id": EPISODE, "lease_id": LEASE,
            "trajectory_id": parsed.trajectory_id, "first_step_id": parsed.first_step_id,
            "last_step_id": parsed.last_step_id, "waypoint_count": len(parsed.waypoints),
            "dispatched_at": now,
        }).encode())

    monkeypatch.setattr(request, "urlopen", transport)
    return api, received


def dispatch(api, policy, obs):
    runner = RunnerController(api, submit_attempts=1)
    runner._session_id, runner._episode_id, runner._lease_id = SESSION, EPISODE, LEASE
    runner._provider, runner._status, runner._command_limit = policy, "running", 3000
    runner._dispatch_trajectory(policy.build_trajectory, policy, "Fixture task", obs,
                                SESSION, EPISODE, LEASE, obs["step_id"])


@pytest.mark.parametrize("station", STATIONS)
@pytest.mark.parametrize("arm", ARMS)
@pytest.mark.parametrize("target", [0.0, 0.2, 0.999, 1.0])
def test_gripper_waypoints_cross_real_dispatch_and_canonical_validator(monkeypatch, station, arm, target):
    obs = observation()
    api, received = station_spy(monkeypatch, obs)
    policy, _ = model_fixture(result({f"{arm}_gripper": target}), station=station)
    dispatch(api, policy, obs)
    ((wire, parsed, grips),) = received
    assert parsed.cadence_hz == 10
    assert parsed.last_step_id < MAX_WAYPOINTS_PER_PACKET
    assert [point.step_id for point in parsed.waypoints] == list(range(len(grips)))
    other = "right" if arm == "left" else "left"
    values = [point[f"{arm}_gripper"] for point in wire["waypoints"]]
    assert values[-1] == target
    assert all(math.isfinite(value) and 0 <= value <= 1 for value in values)
    for before, after in zip([obs[f"{arm}_gripper"], *values], values):
        assert abs(after - before) <= 0.1
    if len(values) > 2:
        assert min(values[0], target) < values[len(values) // 2] < max(values[0], target)
    for point in wire["waypoints"]:
        assert point[f"{other}_gripper"] == obs[f"{other}_gripper"]
        for side in ARMS:
            assert point[f"{side}_joints_deg"] == obs[f"{side}_joints_deg"]


@pytest.mark.parametrize("station", STATIONS)
@pytest.mark.parametrize("arm", ARMS)
@pytest.mark.parametrize("axis,delta", [
    ("x", .008), ("y", .008), ("z", .012), ("yaw", .03), ("pitch", 0), ("roll", 0),
])
def test_cartesian_slots_use_ik_and_preserve_idle_arm(monkeypatch, station, arm, axis, delta):
    obs = observation()
    api, received = station_spy(monkeypatch, obs)
    holder = ER2Adapter("fixture-key", runner_name="Fixture Runner")
    holder.configure_robot_workspace(station)
    _, start, _ = holder._geometry.observe(obs)
    index = (0 if arm == "left" else 7) + ("x", "y", "z", "yaw", "pitch", "roll").index(axis)
    target = float(start[index] + delta) if delta else 0.0
    policy, _ = model_fixture(result({f"{arm}_{axis}": target}), station=station)
    dispatch(api, policy, obs)
    ((wire, parsed, _),) = received
    final = wire["waypoints"][-1]
    _, measured, _ = policy._geometry.observe({**obs, **final})
    assert measured[index] == pytest.approx(target, abs=.0015 if index % 7 < 3 else .012)
    other = "right" if arm == "left" else "left"
    assert all(point[f"{other}_joints_deg"] == obs[f"{other}_joints_deg"]
               for point in wire["waypoints"])
    assert all(point[f"{side}_gripper"] == obs[f"{side}_gripper"]
               for point in wire["waypoints"] for side in ARMS)
    assert parsed.waypoints[-1].joints_rad == pytest.approx(np.deg2rad(
        final["left_joints_deg"] + final["right_joints_deg"]))


@pytest.mark.parametrize("station", STATIONS)
@pytest.mark.parametrize("arm", ARMS)
@pytest.mark.parametrize("axis", ["x", "y", "z", "yaw", "pitch", "roll"])
@pytest.mark.parametrize("side", ["low", "high"])
def test_cartesian_boundaries_through_dispatch(monkeypatch, station, arm, axis, side):
    obs = observation()
    api, received = station_spy(monkeypatch, obs)
    holder = ER2Adapter("fixture-key", runner_name="Fixture Runner")
    holder.configure_robot_workspace(station)
    index = (0 if arm == "left" else 7) + ("x", "y", "z", "yaw", "pitch", "roll").index(axis)
    boundary = float(getattr(holder._geometry, side)[index])
    field = f"{arm}_{axis}"
    legal, _ = model_fixture(result({field: boundary}), station=station)
    try:
        dispatch(api, legal, obs)
    except RuntimeError:
        # Numeric workspace endpoints need not be reachable from this measured
        # pose. The real solver may reject that path before sending any packet.
        failure = json.loads(legal._history[-1]["output"])
        assert failure["code"] in {"unreachable_target", "joint_pacing_limit", "joint_limits"}
        assert not received
    else:
        ((wire, _, _),) = received
        _, angles, _ = legal._geometry.observe({**obs, **wire["waypoints"][-1]})
        close = abs(float(angles[index]) - boundary)
        if axis == "yaw":
            close = min(close, abs(close - 2 * math.pi))
        assert close <= (.0015 if index % 7 < 3 else .012)

    received.clear()
    outside = math.nextafter(boundary, -math.inf if side == "low" else math.inf)
    illegal, _ = model_fixture(result({field: outside}), station=station)
    with pytest.raises(RuntimeError):
        dispatch(api, illegal, obs)
    assert json.loads(illegal._history[-1]["output"])["code"] == "target_out_of_bounds"
    assert not received


@pytest.mark.parametrize("arm", ARMS)
@pytest.mark.parametrize("value", [-1e-18, 1.0000000000000002, True, "0.3", None, float("nan"), float("inf")])
def test_invalid_target_dispatches_zero_commands(monkeypatch, arm, value):
    obs = observation()
    api, received = station_spy(monkeypatch, obs)
    policy, _ = model_fixture(result({f"{arm}_gripper": value}))
    with pytest.raises((ValueError, RuntimeError)):
        dispatch(api, policy, obs)
    assert not received


def test_generated_packet_rejection_identifies_incorrect_value_before_dispatch(monkeypatch):
    obs = observation()
    api, received = station_spy(monkeypatch, obs)
    policy, _ = model_fixture(result({"left_gripper": 0.0}))
    original = policy._geometry.build

    def damaged(*args, **kwargs):
        points = original(*args, **kwargs)
        points[-1]["left_gripper"] = -1.1102230246251565e-16
        return points

    monkeypatch.setattr(policy._geometry, "build", damaged)
    with pytest.raises(InvalidMove, match=r"waypoint 9 left_gripper=-1.1102230246251565e-16"):
        dispatch(api, policy, obs)
    report = json.loads(policy._history[-1]["output"])
    assert report["stage"] == "local_validation" and report["steps"] == 0
    assert policy._pending is None and not received


def test_freshness_lease_budget_and_settled_feedback(monkeypatch):
    obs = observation()
    api, received = station_spy(monkeypatch, obs)
    policy, _ = model_fixture(result({"left_gripper": 0.0}))
    with pytest.raises(RuntimeError, match="settled"):
        dispatch(api, policy, {**obs, "settled": False})
    assert not received
    with pytest.raises(InvalidMove, match="budget"):
        policy._geometry.build({"left_gripper": 0.0}, obs, 2999)
    dispatch(api, policy, obs)
    wire, parsed, _ = received[0]
    expectations = dict(expected_session_id=SESSION, expected_episode_id=EPISODE,
                        expected_step_id=parsed.first_step_id, now_s=parsed.dispatched_at)
    with pytest.raises(canonical.TrajectorySchemaError, match="lease_mismatch"):
        canonical.parse_joint_trajectory(wire, expected_lease_id="wrong-lease", **expectations)
    expectations["now_s"] += 15
    with pytest.raises(canonical.TrajectorySchemaError, match="stale_trajectory"):
        canonical.parse_joint_trajectory(wire, expected_lease_id=LEASE, **expectations)
    bad = [{**wire["waypoints"][0], "left_gripper": float("inf")}]
    with pytest.raises(ValueError, match="left_gripper"):
        _trajectory_waypoints(bad)


def test_ambiguous_dispatch_timeout_happens_once(monkeypatch):
    obs = observation()
    api, received = station_spy(monkeypatch, obs, timeout=True)
    policy, posted = model_fixture(result({"left_gripper": 0.0}))
    with pytest.raises(SessionAPIError, match="Server contact issue"):
        dispatch(api, policy, obs)
    assert len(received) == len(posted) == 1
    with pytest.raises(RuntimeError, match="motion timed out"):
        policy.trajectory_failed("joint_settle_timeout", "fixture", 10)


@pytest.mark.parametrize("terminal", ["done", "give_up"])
def test_signed_round_trip_preserves_calls_results_and_fresh_images(terminal):
    obs = observation()
    initial = result({"left_gripper": .2}, call_id="provider-call")
    policy, posted = model_fixture(initial, result(name=terminal))
    points = policy.build_trajectory("Fixture task", obs, 0)
    measured = {**obs, **points[-1], "step_id": len(points)}
    policy.trajectory_completed(measured, len(points))
    with pytest.raises(PolicyComplete):
        policy.build_trajectory("Fixture task", measured, len(points))
    assert policy._camera_source.reads == 2
    last = posted[-1]
    model_turn = next(turn for turn in last["contents"] if turn["role"] == "model")
    assert model_turn == initial["candidates"][0]["content"]
    reply = last["contents"][last["contents"].index(model_turn) + 1]["parts"][0]["functionResponse"]
    assert reply["id"] == "provider-call" and reply["response"]["status"] == "completed"
    images = [part["inlineData"] for turn in last["contents"] for part in turn["parts"]
              if "inlineData" in part]
    assert len(images) == 6 and all(image["mimeType"] == "image/jpeg" for image in images)
    tools = last["tools"][0]["functionDeclarations"]
    assert [tool["name"] for tool in tools] == ["move_to", "done", "give_up"]
    assert last["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "LOW"}
    assert "Fixture Runner" not in json.dumps(last)
    config = policy.public_config()
    assert config["model"] == METHOD and config["runner_name"] == "Fixture Runner"
    assert config["underlying_models"]["policy"]["resolved_id"] == MODEL_ID


def test_rejects_incomplete_generation_and_stopped_inference(monkeypatch):
    with pytest.raises(RuntimeError, match="complete candidate"):
        decode_candidate(result({"left_gripper": 0}, finish="MAX_TOKENS"), 1)
    obs = observation()
    api, received = station_spy(monkeypatch, obs)
    policy, posted = model_fixture(result({"left_gripper": 0}))
    policy.cancelled = lambda: True
    assert policy.build_trajectory("Fixture task", obs, 0) == []
    assert not posted and not received


def asgi_request(app, method, path, *, data=None, headers=()):
    sent = []
    async def receive():
        return {"type": "http.request", "body": json.dumps(data or {}).encode()}
    async def send(message):
        sent.append(message)
    scope = {"type": "http", "method": method, "path": path, "query_string": b"",
             "headers": [(b"host", b"127.0.0.1:8796"),
                         (b"origin", b"http://127.0.0.1:8796"),
                         (b"content-type", b"application/json"), *headers]}
    asyncio.run(app(scope, receive, send))
    return sent[0], b"".join(message.get("body", b"") for message in sent[1:])


def test_preview_ui_and_frozen_configuration():
    app = make_app(origin="http://127.0.0.1:8796", station="yam-1")
    status, page = asgi_request(app, "GET", "/")
    assert status["status"] == 200 and b"Gemini Robotics ER 2" in page
    assert b'id="email" required' in page
    assert b'<summary>Task examples</summary>' in page and b'id="er2ExampleActions"' in page
    status, data = asgi_request(app, "POST", "/api/session")
    session = json.loads(data)
    assert session["read_only"] is True
    assert session["configured_providers"][PROVIDER]["endpoint_model"] == MODEL_ID
    cookie = next(value for key, value in status["headers"] if key == b"set-cookie").split(b";")[0]
    registered = [(b"cookie", cookie), (b"x-yam-runner-token", session["csrf"].encode())]
    status, _ = asgi_request(app, "POST", "/api/run", headers=registered,
                             data={"provider": PROVIDER, "model": METHOD})
    assert status["status"] == 403


@pytest.mark.parametrize("managed_key", [None, "synthetic-managed-key"])
def test_run_api_uses_the_configured_access_mode(monkeypatch, managed_key):
    launch_credentials = []

    def capture_launch(self, visitor, payload, *, paid):
        launch_credentials.append(RUN_CREDENTIALS.get())
        assert payload["api_key"] == ""
        assert payload["runner_name"] == "Fixture Runner"
        assert payload["email"] == "fixture@example.invalid"
        return {"status": "queued"}

    monkeypatch.setattr(LocalPlayground, "launch", capture_launch)
    app = make_app(origin="http://127.0.0.1:8796", station="yam-1", live=True, gemini_key=managed_key)
    status, body = asgi_request(app, "POST", "/api/session")
    session = json.loads(body)
    config = session["configured_providers"][PROVIDER]
    assert config["api_key_mode"] == ("managed" if managed_key else "visitor")
    assert config["needs_key"] is (managed_key is None)
    assert b"synthetic-managed-key" not in body
    cookie = next(value for name, value in status["headers"] if name == b"set-cookie").split(b";")[0]
    registered = [(b"cookie", cookie), (b"x-yam-runner-token", session["csrf"].encode())]
    payload = {"provider": PROVIDER, "model": METHOD, "prompt": "Fixture task",
               "runner_name": "Fixture Runner", "email": "fixture@example.invalid"}
    status, body = asgi_request(app, "POST", "/api/run", data=payload, headers=registered)
    if managed_key:
        assert status["status"] == 200 and b"synthetic-managed-key" not in body
        assert launch_credentials == [(managed_key, "Fixture Runner")]
    else:
        assert status["status"] == 400 and not launch_credentials
        status, _ = asgi_request(app, "POST", "/api/run",
                                 data={**payload, "api_key": "synthetic-visitor-key"}, headers=registered)
        assert status["status"] == 200
        assert launch_credentials == [("synthetic-visitor-key", "Fixture Runner")]
