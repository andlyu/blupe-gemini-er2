# Gemini Robotics ER 2 verification

## Scope

The researcher chose Gemini Robotics ER 2. The selected baseline is the Google
Gemini Developer API standard preview `gemini-robotics-er-2-preview`, with
`LOW` thinking and the non-streaming `generateContent` endpoint.
`--thinking HIGH` is available and changes the recorded configuration.
The proposed representative task is moving a block into a box. Final
acceptance depends on the deployed station, selected arms, and observed outcome.

## Provider verification

On December 12, 2026, Google's model resource returned
`models/gemini-robotics-er-2-preview`, resource version `2-preview`, and
`generateContent` capability. The adapter sent a synthetic PNG and the real
three-function declaration. The first response called `give_up` and the
second called `done` after replaying the original signed turn and sending an
inert result. Both turns included thought signatures and returned
`modelVersion=gemini-robotics-er-2-preview`. Google returned a preview model ID
with no immutable build identifier. Andrew's confirmed name was retained only
in local test context. This probe sent no email, camera footage, or commands.

## Deployed playground

The initial deployment of the [public YAM-1 playground](https://gemini-er2.54.209.185.15.sslip.io/) used source
[`46e0316`](https://github.com/andlyu/blupe-gemini-er2/commit/46e031674f28d2bddd3a6d2ad5e6c0414fe23544).
Logged-out HTTPS homepage and health returned 200. The robot catalog reported
YAM-1 connected, the anonymous browser session reported live mode, and the
browser showed the ER 2 method, three-minute default, and Gemini API key field.
The [release workflow](https://github.com/andlyu/blupe-gemini-er2/actions/runs/49075084109) passed its offline and image jobs. The loaded image
label matched the release SHA, and the transferred archive matched SHA-256
`a9ddb9c4b12817f30672501123779cd5ad1bbd22e334160aa06b5a0b075970fb`.

YAM-1 had disconnected because its existing Session API bridge was stopped.
On December 12, 2026, the bridge was restored while the recovery guard reported
idle and the queue was empty. Public status changed to connected with a fresh
hardware observation. Local status was controller disabled, hardware unopened,
and automatic queue admission paused. The bridge restore issued no motion.

### Public run form and replay library

On December 12, 2026, the deployed run form showed editable, required name and
email fields. Both were blank in the fresh browser session. The public library
returned 12 YAM-1 runs and zero runs under the Gemini Robotics ER 2 filter.
Selecting the prior Dream-1 Beta recording `ep_946d5e25b0214550` in the
[run library](https://gemini-er2.54.209.185.15.sslip.io/#past-runs) displayed
inline processing status and then played the retained video. Playback advanced
from 3.4 to 11.5 seconds with no media error. This verifies playback for an
existing YAM-1 recording. An ER 2 recording and its replay remain pending.

The BluPe queue reported YAM-1 connected with no active or queued runs.
The station returned `mode=DISABLED`, `queue_ready=false`, `homed=false`
and `settled=false`. The website displayed “Waiting for operator readiness.”

### Task examples

On December 13, 2026, a fresh Chromium preview verified that both presets fill
the main and compact task inputs, and that preset buttons disable while a run
is active. The eight-turn Gemini block-to-box walkthrough opened from the task
form and from `?preview=conversation`. Interacting with the examples sent no
run or steering request. The offline gate passed all 109 cases.

The [example release](https://github.com/andlyu/blupe-gemini-er2/commit/c1a42557960fcfd0a356d1d52ee062b48d3ba47f)
passed the [release workflow](https://github.com/andlyu/blupe-gemini-er2/actions/runs/49117519214).
The deployment host verified the GitHub artifact SHA-256 and image revision
before switching the existing public service. A fresh Chromium check passed in
3.21 seconds over public HTTPS. The live form opened the Gemini Developer API
key prompt and the required editable name and email dialog. Both presets and
the eight-turn walkthrough worked, including the direct preview link. The
browser submitted no run or steering request and sent no credentials.

YAM-1 was connected and settled, with `mode=STOPPED`, `queue_ready=false`
and `homed=false`. The queue was empty and the Gemini Robotics ER 2 replay
filter returned zero runs. The walkthrough is illustrative. Physical task
acceptance and a matching replay are pending.

### Robo-house YAM playground

On December 13, 2026, the same [CI-tested example release](https://github.com/andlyu/blupe-gemini-er2/actions/runs/49117519214)
was deployed at the [Robo-house YAM playground](https://gemini-er2-robohouse.54.209.185.15.sslip.io/),
with a separate service configured for `--live --station robot-ba8413962083809c`.
The [Robo-house catalog](https://gemini-er2-robohouse.54.209.185.15.sslip.io/api/robots)
reported the station connected. The public session reported live mode and
required a visitor-provided Gemini key for `gemini-robotics-er-2-preview`.
The browser displayed Robo-house YAM, Gemini Robotics ER 2, Task examples,
and playing station video. The YAM-1 catalog remained available at its
existing address.

The Robo-house queue was empty with auto-queue enabled. Station observation
reported `DISABLED` and `hardware_not_initialized`, and the site displayed
“Stopped but ready.” The Robo-house ER 2 replay filter returned zero runs.
Earlier, the 44 Robo-house saved-profile cases passed with
`./preflight.sh -k robot-ba8413962083809c`. Physical ER 2 execution, task
outcome, timing and replay remain unverified on Robo-house.

### Managed Gemini access and the run API

The Robo-house site runs
[`25b2d61`](https://github.com/andlyu/blupe-gemini-er2/commit/25b2d6165d4def8fc334dd189c25c145c7ed4f9c).
The [release workflow](https://github.com/andlyu/blupe-gemini-er2/actions/runs/49121570196)
passed all 111 offline cases, including the managed and visitor credential
paths through session creation and run validation. The hosted runner uses a
private mounted secret. A synthetic Google function call verified the
configured `gemini-robotics-er-2-preview` model before deployment.

The [Robo-house run API](API.md) reported `api_key_mode=managed` and
`needs_key=false` over public HTTPS. In 2.92 seconds the smoke check opened a
session, read idle status, and confirmed a request missing runner identity was
rejected before queuing. In 4.24 seconds a fresh browser opened the Run identity
dialog with the key field hidden and verified the API link. Public verification
queued no physical run. A separate visitor-key browser regression confirmed
the missing-key prompt still appears after repeated status polls.

### Robo-house model provenance and joint stop

On December 13, 2026, Google returned
`modelVersion=gemini-robotics-er-2-preview` for the first model response in
Robo-house episode `ep_fae5b6e408444efd`. The journal matched the episode and
the deployed runner image revision `25b2d61`. It contained seven model
responses and seven gateway-accepted motion packets.

The gateway reported all 14 waypoint progress events for the last packet,
through step 193. At 15:35:24.800 UTC the controller reported a three-second
settle timeout for the second joint on the left arm. The measured position
was 1.725223 rad, the target 1.867220 rad, the residual 0.141996 rad, and the
allowed residual 0.100 rad. The runner's Stop was acknowledged at 15:35:24.897 UTC.
The cause of the tracking error remains unverified. An offline check fed the
exact gateway result to both timeout-handling branches and confirmed that
each aborts with zero new dispatches.

The [matching replay](https://gemini-er2-robohouse.54.209.185.15.sslip.io/?run=ep_fae5b6e408444efd)
played and accepted seeking in the website player. Its catalog entry displays
“Model not recorded” and a generic stopped result. The model ID and precise
stop reason above come from the matched run journal. Task success, physical
start timing and replay model attribution remain open.

## Offline release gate

Run `./preflight.sh` after `tools/prepare.py`. GitHub Actions runs the gate
and retains a JUnit report. The Docker release build runs the same tests
before it can produce an image. The local command passed 109 tests in 8.99 seconds of pytest runtime.

- Shared BluPe source at
  [5d8e056c47ea](https://github.com/andlyu/blupe-remote-bots/commit/5d8e056c47ea837a78dd8b9f6e05f08847b48e18).
- Canonical trajectory validator at
  [a358d7e40189](https://github.com/andlyu/blupe-playground-robot-controller/commit/a358d7e4018919e46f4e23678e05dd07adefb102),
  file blob `389132db24af4a731077fdb1867574338c1a7357`. The deployed
  controller is a separate build. YAM-1's active validator blob was
  `9cfa49e36e540347e7e3fe062e1d6dc8a244cffe`. All 109 cases passed against that
  exact active module in 9.84 seconds of pytest runtime. The station parser is
  fixed to six joints per arm. The ER 2 generator retained its 0.1 fraction
  per waypoint pacing throughout the gripper cases.
- Runtime used for the local checks was Python 3.14.7, MuJoCo 3.12.0, NumPy
  2.5.2, SciPy 1.18.1, Uvicorn 0.52.4, Pillow 12.1.1, and pytest 9.1.1.
- The tests send no network requests. Model responses and measured state are
  fixtures. The actual ER 2 response parser and shared IK, controller dispatch,
  and HTTP serialization feed the canonical controller parser at the transport
  spy. Static station profiles supply the configured Cartesian limits.

| Surface | Covered path |
| --- | --- |
| State and cameras | Settled measured joint degrees and normalized grippers. The model receives camera bytes and state from fresh observation turns. Unsettled state fails before transport. |
| Cartesian `move_to` | Both arms on both saved station profiles. Position targets are in metres in each arm's base frame. Yaw, pitch and roll are in radians relative to the start attitude. The station tool schema publishes per-axis bounds. Shared IK emits bimanual joint-degree waypoints at 10 Hz and preserves the uninstructed arm and both grippers. Each configured low/high axis endpoint reaches the canonical serializer or yields a local IK/pacing/limit rejection from the fixture pose. The next representable value outside each bound is rejected without dispatch. |
| Gripper `move_to` | Both arms on both profiles. Exact endpoints 0 and 1, interior values, and the measured fractional close start 0.9992793312193716. The first, interior, and last packets retain finite values, exact target, cadence and IDs. Idle joints and the other gripper retain measured values. |
| Validation | Tiny negative and above-one targets, NaN, infinity, malformed values, stale dispatch, lease mismatch, waypoint budget, and a generated negative residual. The locally rejected cases submit zero packets. |
| Timeout and Stop | Simulated lost acknowledgement after dispatch issues one POST. Measured settling timeout ends the run. The stopped policy performs no inference or dispatch. |
| `done` and `give_up` | Signed tool-call history and matching function responses survive another request. Terminal tools produce no actuator packet. |
| Preview | Shared HTML and session configuration advertise the chosen approach and exact endpoint. The preview rejects launch at the server. |

Regression fixture for a generated close command uses the reported residual
`-1.1102230246251565e-16` and measured start `0.9992793312193716`. The
malformed packet is rejected with its waypoint and value. The unchanged
endpoint-safe interpolation produces a serialized final close of exactly zero.

The offline suite does not exercise the live workspace or predictive-contact
service, calibrated camera alignment or known-station readiness. These remain
part of the physical acceptance.
