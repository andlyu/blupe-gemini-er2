#!/usr/bin/env python3
"""Serve Gemini Robotics ER 2 on the pinned BluPe playground."""
import argparse
from contextvars import ContextVar
import json
import os
from pathlib import Path
import re
import sys

from tools.prepare import RUNNER_ROOT as RUNNER

ROOT = Path(__file__).resolve().parent
if not (RUNNER / ".pins").is_file():
    raise SystemExit("Run python tools/prepare.py to install the pinned BluPe sources.")
sys.path[:0] = [str(RUNNER), str(RUNNER / "src")]

from gemini_playground import load_api_key
from local_playground import LocalPlayground, PUBLIC_SESSION_API
from multi_robot import fleet
from playground import HostedSessionAPI, RequestError
from er2_policy import ER2Adapter, METHOD, MODEL_ID, PROVIDER

EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
RUN_CREDENTIALS = ContextVar("er2_run_credentials")
PLACEHOLDER_NAMES = {"anonymous", "automated", "autonomous", "local runner"}
ROBOT_CATALOG = tuple(robot for robot in json.loads((RUNNER / "config/robots.json").read_text())
                      if robot.get("hardware") == "yam" and robot.get("joint_counts") == [6, 6])


def valid_gemini_key(key):
    return (isinstance(key, str) and 8 <= len(key) <= 4096
            and all(33 <= ord(char) <= 126 for char in key))


class ER2SessionAPI(HostedSessionAPI):
    retry_idempotent_motion = False


class ER2Playground(LocalPlayground):
    submit_attempts = 1

    def __init__(self, *, gemini_key=None, thinking_level="LOW", live=False, **kwargs):
        self.gemini_key = gemini_key
        self.thinking_level = thinking_level
        self.live = live
        if live:
            robot_id = kwargs["robot_id"]
            kwargs["api_factory"] = lambda: ER2SessionAPI(
                PUBLIC_SESSION_API, supports_trajectories=True, robot_id=robot_id,
                joint_counts=kwargs["joint_counts"],
            )
        super().__init__(**kwargs, default_provider=PROVIDER)
        self.extra_providers[PROVIDER] = self.er2_provider

    def er2_provider(self, model, directory):
        key, runner_name = RUN_CREDENTIALS.get()
        return ER2Adapter(key, runner_name=runner_name, thinking_level=self.thinking_level,
                          camera_source=self.camera_source, recording_root=directory)

    def page(self):
        return (super().page()
                .replace(b"<title>BluPe \xc2\xb7 Run a policy</title>", f"<title>BluPe · {METHOD}</title>".encode())
                .replace(b"<!-- application-head -->", b'<script src="/er2.js" defer></script>')
                .replace(b'https://github.com/andlyu/blupe-remote-yam/blob/main/docs/API.md"',
                         b'https://github.com/andlyu/blupe-gemini-er2/blob/main/docs/API.md"')
                .replace(b'<div class="mainChatSteering">',
                         b'<details><summary>Task examples</summary>'
                         b'<div id="er2ExampleActions" class="runDataChatStarters"></div></details>'
                         b'<div class="mainChatSteering">')
                .replace(b'Email (optional)</label><input id="email"', b'Email</label><input id="email" required')
                .replace(b'autocomplete="nickname"', b'autocomplete="name"')
                .replace(b'Astra notes', b'Model notes')
                .replace('Astra’s next note'.encode(), b'The next model note')
                .replace('Astra’s replies'.encode(), b'Model replies')
                .replace(b'Your name, task, and readable Astra conversation will be visible to everyone watching.',
                         b'Your name and task will be visible to visitors.')
                .replace(b"This project is super new. We'd love to follow up about your experience.",
                         b'Used for BluPe queue admission and run attribution.')
                .replace(b'<div class="runVideoEmailSetting">', b'<div class="runVideoEmailSetting" hidden>'))

    async def http(self, scope, receive, send):
        if scope["path"] in {"/research", "/research/", "/hosted_works", "/hosted_works/"}:
            raise RequestError(404, "Not found")
        if scope["path"] == "/er2.js" and scope["method"] == "GET":
            headers = dict(scope.get("headers", ()))
            if headers.get(b"host", b"").decode("ascii", "replace") != self.authority:
                raise RequestError(421, "Unrecognized website host")
            return await self.respond(send, 200, (ROOT / "er2.js").read_bytes(), "text/javascript")
        return await super().http(scope, receive, send)

    async def session_extension(self, cookies, visitor):
        metadata, headers = await super().session_extension(cookies, visitor)
        access = ("managed" if self.gemini_key else "visitor") if self.live else "preview"
        help_text = (f"Standard preview · {MODEL_ID} · {self.thinking_level.lower()} thinking. "
                     "The policy checks camera frames and measured robot state before each move.")
        if access == "managed":
            help_text = "BluPe provides Gemini access. " + help_text
        return {**metadata, "read_only": not self.live, "configured_providers": {
            PROVIDER: {"label": METHOD, "model": METHOD, "endpoint_model": MODEL_ID,
                       "api_key_mode": access, "needs_key": access == "visitor", "help": help_text,
                       "default_run_duration_s": 180},
        }}, headers

    def launch(self, visitor, payload, *, paid=False, provider_transform=None):
        if not self.live:
            raise RequestError(403, "Preview is read-only. Robot runs are disabled.")
        if (payload.get("provider") != PROVIDER or payload.get("model") != METHOD
                or payload.get("executor") or payload.get("use_api_depth")):
            raise RequestError(400, f"Choose {METHOD} on this playground.")
        if payload.get("system_prompt") or payload.get("system_prompt_preset"):
            raise RequestError(400, "This integration uses the recorded ER 2 system prompt.")
        name, email = (payload.get(field) for field in ("runner_name", "email"))
        if (not isinstance(name, str) or not 1 <= len(name.strip()) <= 32
                or name.strip().casefold() in PLACEHOLDER_NAMES or "@" in name
                or any(ord(char) < 32 or ord(char) == 127 for char in name)):
            raise RequestError(400, "Enter the real name to display with this run.")
        if not isinstance(email, str) or len(email) > 254 or not EMAIL.fullmatch(email.strip()):
            raise RequestError(400, "Enter a valid queue email address.")
        key = self.gemini_key or payload.get("api_key")
        if not valid_gemini_key(key):
            raise RequestError(400, "Enter a Gemini Developer API key.")
        if provider_transform is not None:
            raise RequestError(400, "This integration only runs the standard ER 2 policy.")

        # The shared queue receives the runner identity. Google only receives
        # the task, cameras, measured state and tool exchanges.
        clean = {**payload, "runner_name": name.strip(), "email": email.strip(),
                 "api_key": "", "email_run_video": False, "share_conversation": True}
        token = RUN_CREDENTIALS.set((key, name.strip()))
        try:
            return super().launch(visitor, clean, paid=paid)
        finally:
            RUN_CREDENTIALS.reset(token)

    async def action_extension(self, path, visitor, payload, cookies, send):
        if not self.live and path == "/api/operator":
            raise RequestError(403, "Preview is read-only.")
        return await super().action_extension(path, visitor, payload, cookies, send)


def make_app(*, origin, live=False, station=None, gemini_key=None, thinking_level="LOW",
             recording_root=None):
    if live and station is None:
        raise ValueError("Select the approved station with --station for live operation.")
    robots = [robot for robot in ROBOT_CATALOG if station in (None, robot["id"])]
    if not robots:
        raise ValueError("Unknown bimanual YAM station.")
    return fleet(ER2Playground, {
        "public_origin": origin, "session_api": PUBLIC_SESSION_API if live else None,
        "camera_origin": PUBLIC_SESSION_API if live else "http://127.0.0.1:1",
        "development": origin.startswith("http://127.0.0.1:"), "hardware_control": live,
        "live": live, "gemini_key": gemini_key, "thinking_level": thinking_level,
        "recording_root": recording_root,
    }, robots)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Use the existing BluPe queue and physical station")
    parser.add_argument("--station", choices=[robot["id"] for robot in ROBOT_CATALOG])
    parser.add_argument("--port", type=int, default=int(os.getenv("PORT", "8796")))
    parser.add_argument("--bind", default="127.0.0.1")
    parser.add_argument("--public-origin", default=os.getenv("BLUPE_ER2_ORIGIN"))
    parser.add_argument("--thinking", choices=["LOW", "HIGH"], default="LOW")
    credentials = parser.add_mutually_exclusive_group()
    credentials.add_argument("--env-file", help="Optional local Gemini API key file")
    credentials.add_argument("--managed-key-file", type=Path, help="Mounted secret containing the managed Gemini key")
    parser.add_argument("--recording-root", type=Path, help="Loopback runner recording directory")
    args = parser.parse_args()
    origin = (args.public_origin or f"http://127.0.0.1:{args.port}").rstrip("/")
    if not args.public_origin and args.bind != "127.0.0.1":
        parser.error("Non-loopback binding requires an HTTPS public origin")
    if args.managed_key_file and not args.live:
        parser.error("--managed-key-file requires live operation")
    try:
        if args.managed_key_file:
            try:
                key = args.managed_key_file.read_text(encoding="ascii").strip()
            except (OSError, UnicodeError):
                parser.error("Unable to read the mounted managed Gemini key file")
            if not valid_gemini_key(key):
                parser.error("The managed Gemini key file must contain one valid API key")
        else:
            key = load_api_key(args.env_file) if args.live and args.env_file else None
            if args.live and not key and origin.startswith("http://127.0.0.1:"):
                key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
            if key and not origin.startswith("http://127.0.0.1:"):
                parser.error("Use a mounted --managed-key-file for public deployments")
        app = make_app(origin=origin, live=args.live, station=args.station, gemini_key=key,
                       thinking_level=args.thinking, recording_root=args.recording_root)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    import uvicorn
    print(f"{METHOD} · {origin}", flush=True)
    uvicorn.run(app, host=args.bind, port=args.port, access_log=False)


if __name__ == "__main__":
    main()
