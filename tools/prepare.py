"""Materialize the shared runner and canonical validator from pinned Git objects."""
import argparse
import io
from pathlib import Path
import re
import subprocess
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / ".blupe-cache"
RUNNER_REV = "5d8e056c47ea837a78dd8b9f6e05f08847b48e18"
CONTROL_REV = "a358d7e4018919e46f4e23678e05dd07adefb102"
RUNNER_URL = "https://github.com/andlyu/blupe-remote-bots.git"
CONTROL_URL = "https://github.com/andlyu/blupe-playground-robot-controller.git"
RUNNER_ROOT = CACHE / f"{RUNNER_REV[:12]}-{CONTROL_REV[:12]}-v4"
CONTROL_PATH = "src/blupe_controller/runtime/YAM_control/joint_trajectory.py"
RUNNER_FILES = (
    "config", "models", "src", "static", "playground.py", "local_playground.py",
    "multi_robot.py", "gemini_playground.py", "requirements.txt",
)


def pinned_git(local, url, revision, temporary, *args):
    if local is None:
        local = temporary
        subprocess.run(["git", "init", "-q", str(local)], check=True)
        subprocess.run(["git", "-C", str(local), "fetch", "-q", "--depth=1", url, revision], check=True)
    return subprocess.check_output(["git", "-C", str(local), *args])


def replace_once(path, old, new):
    text = path.read_text()
    if text.count(old) != 1:
        raise RuntimeError(f"Shared source changed at {path.name}; review the integration against its pin.")
    path.write_text(text.replace(old, new, 1))


def prepare(runner, controller):
    CACHE.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        stage = Path(tmp)
        archive = pinned_git(runner, RUNNER_URL, RUNNER_REV, stage / "runner-git",
                             "archive", RUNNER_REV, *(f"codex-runner/{name}" for name in RUNNER_FILES))
        with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
            bundle.extractall(stage, filter="data")
        root = stage / "codex-runner"
        # The shared HTTP client retries stable-ID packets. This integration
        # uses one outbound attempt even when a gateway response is ambiguous.
        replace_once(root / "src/remote_yam/session.py",
                     'safe_retry = method == "GET" or (',
                     'safe_retry = method == "GET" or (getattr(self, "retry_idempotent_motion", True) and')
        replace_once(root / "playground.py",
                     'recording_root=directory, robot_id=self.robot_id, joint_counts=self.joint_counts,',
                     'recording_root=directory, robot_id=self.robot_id, joint_counts=self.joint_counts,\n'
                     '            submit_attempts=getattr(self, "submit_attempts", 2),')
        # The shared operator fallback embeds private contact details. This site
        # directs operators through the normal queue UI.
        ui = root / "static/hosted.js"
        original = ui.read_text()
        safe, count = re.subn(
            r"    if \(\$\('message'\)\.querySelector\('a\[href=\"tel:[^\"]+\"\]'\)\) return;.*?"
            r"    \$\('message'\)\.replaceChildren\(.*?\);",
            "    message('Use the station operator controls in the BluPe playground.');",
            original, count=1, flags=re.S,
        )
        if count != 1:
            raise RuntimeError("Review shared operator contact redaction.")
        ui.write_text(safe)
        replace_once(ui, "      if (actual === 'claude-fable-5-2' || requested === 'claude-fable-5-2') {",
                     """      if (own.provider === 'gemini_er2' || live.model_name === 'Gemini Robotics ER 2') {
        lines.push('Model: Gemini Robotics ER 2');
        const policy = own.underlying_models?.policy;
        if (policy?.requested_id || actual?.startsWith('gemini-robotics-'))
          lines.push('Requested Google model: ' + (policy?.requested_id || actual));
        const version = policy?.resolved_id || (live.events || [])
          .find(event => event.kind === 'model_version')?.details?.resolved_model;
        if (version) lines.push('Provider-reported model: ' + version);
      } else if (actual === 'claude-fable-5-2' || requested === 'claude-fable-5-2') {""")
        replace_once(ui, "const providerNames = {codex:", "const providerNames = {gemini_er2:'Google Gemini Developer API',codex:")
        replace_once(ui, "    $('apiKey').required = keyed && !$('providerFields').hidden && !saved;",
                     "    const needsKey = configuredProviders[$('provider').value]?.needs_key ?? (keyed && !saved);\n"
                     "    $('apiKey').required = needsKey && !$('providerFields').hidden;")
        replace_once(ui, "  $('liveConversationMessages').before(sampleButton);",
                     "  $('er2ExampleActions').append(sampleButton);")
        replace_once(ui, "  sampleTitle.textContent = 'Sample conversation';",
                     "  sampleTitle.textContent = 'Gemini Robotics ER 2 example';")
        replace_once(ui, "  sampleNote.textContent = 'Illustrative example only. This does not start a robot run.';",
                     "  sampleNote.textContent = 'Illustrative walkthrough. It does not start a robot run.';")
        replace_once(ui, "  sampleButton.textContent = 'View sample conversation';",
                     "  sampleButton.textContent = 'View block-to-box walkthrough';")
        shared = ui.read_text()
        start = shared.index("    const turns = [\n", shared.index("  function showSampleConversation()"))
        end = shared.index("    sampleList.scrollTop", start)
        ui.write_text(shared[:start] +
                      "    renderConversation(window.yamApplication.sampleConversation(), 'sampleConversationMessages');\n"
                      + shared[end:])
        replace_once(ui,
                     "      heading.append(speakerLabel, timestamp);",
                     "      heading.append(speakerLabel);\n      if (event.timestamp != null) heading.append(timestamp);")
        replace_once(root / "static/meeting.js", "hostedWorksLink.href = '/hosted_works/';",
                     "hostedWorksLink.href = 'https://playground.blupe.io/hosted_works/';")
        replace_once(root / "static/meeting.js", "apiLink.href = 'https://blupe.io/docs/robot-api/';",
                     "apiLink.href = 'https://github.com/andlyu/blupe-gemini-er2/blob/main/docs/API.md';")
        policy = root / "src/remote_yam/robocurve_policy.py"
        replace_once(policy, "message = 'Astra gave up: '", "message = 'Model gave up: '")
        replace_once(policy, "message = 'Astra reported done: '", "message = 'Model reported done: '")
        canonical = pinned_git(controller, CONTROL_URL, CONTROL_REV, stage / "controller-git",
                               "show", f"{CONTROL_REV}:{CONTROL_PATH}")
        (root / "canonical_trajectory.py").write_bytes(canonical)
        (root / ".pins").write_text(f"{RUNNER_REV}\n{CONTROL_REV}\n")
        # This cache is generated and ignored. Refuse to replace a directory a
        # running process may be using. Changes to pins create a new cache key.
        destination = RUNNER_ROOT
        if not destination.exists():
            root.rename(destination)
        else:
            for file in ("playground.py", "static/hosted.js", "static/meeting.js", "src/remote_yam/session.py",
                         "src/remote_yam/robocurve_policy.py",
                         "canonical_trajectory.py", ".pins"):
                if (destination / file).read_bytes() != (root / file).read_bytes():
                    raise RuntimeError(f"Generated cache differs at {file}. Stop the runner and remove {destination}.")
    print(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runner-checkout", type=Path)
    parser.add_argument("--controller-checkout", type=Path)
    args = parser.parse_args()
    prepare(args.runner_checkout, args.controller_checkout)
