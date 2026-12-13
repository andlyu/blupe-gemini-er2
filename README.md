# BluPe Gemini Robotics ER 2

[Open the YAM-1 playground](https://gemini-er2.54.209.185.15.sslip.io/) ·
[Open the Robo-house YAM playground](https://gemini-er2-robohouse.54.209.185.15.sslip.io/) ·
[Run API](docs/API.md)

This standalone BluPe playground uses Google's standard
`gemini-robotics-er-2-preview` model to choose YAM actions from camera images and
measured robot state. The model proposes one decision at a time. BluPe plans
and validates the path, then waits for measured feedback before the model
decides again.

The **Model** field identifies the approach as **Gemini Robotics ER 2**. Run
configuration records the Google Developer API endpoint, requested model,
provider-reported version when present, standard preview variant, and thinking
level. The default thinking level is `LOW`. The adapter uses non-streaming
`generateContent` and returns each complete signed model turn to Google on the
next call. See Google's [Robotics overview](https://ai.google.dev/gemini-api/docs/robotics-overview)
and [task orchestration guide](https://ai.google.dev/gemini-api/docs/generate-content/robotics-orchestration).

## Run the playground

Python 3.14 and Git are required.

```sh
python3.14 -m venv .venv
.venv/bin/python tools/prepare.py
.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt
./preflight.sh
.venv/bin/python serve.py
```

Open [localhost:8796](http://127.0.0.1:8796) for read-only preview. To use
existing local source clones for setup, pass `--runner-checkout` and
`--controller-checkout` to `tools/prepare.py`. Each check reads the committed
revision from Git. Use `--thinking HIGH` to change thinking level for a run.

### Live station

Run the preflight first, then start the normal queue-backed playground with
`--live --station <station-id>`. The station IDs are `yam-1` and
`robot-ba8413962083809c` (Robo-house YAM). The browser collects editable name
and email. The public Robo-house site provides managed Gemini access. Other
deployments can accept a visitor's Gemini Developer API key. The loopback
runner can also read a server-side key from `GEMINI_API_KEY` or a local
`--env-file`. The application clears a visitor's key when the run stops.
The queue receives the confirmed name and email. Google receives the task,
camera images, measured state and tool exchanges.

Open **Task examples** below the task box for **Block into box** and **Lift
and set down**. Select either to fill the editable prompt. **View block-to-box
walkthrough** shows an illustrative sequence of Gemini decisions and settled
robot feedback. Submit a prompt with the regular Run flow when the station
and scene are ready.

The shared UI supplies queue admission, live camera viewing, Stop, and run
history and replay. Station motion remains subject to the lease, settled
encoder and camera readiness checks, IK, joint and workspace limits, and the
controller's predictive-contact protections. An ambiguous dispatch timeout
ends the run after one outbound attempt.

### Deploy

The Docker build runs the offline preflight before producing the runner image.
Use one replica behind a trusted TLS proxy that preserves the request Host.
Set `BLUPE_ER2_ORIGIN` to that exact public HTTPS origin and pass the chosen
station ID with `--live --station <station-id>`. Keep the container port off
the public network and mount a writable persistent volume for
`/app/run-data` with permissions for UID 10001. For managed access, mount a
secret file readable by UID 10001 and pass `--managed-key-file <path>`.
The existing BluPe recording service supplies physical replay and history.

```sh
docker build -t blupe-gemini-er2 .
docker run --rm -p 127.0.0.1:8796:8796 \
  -e BLUPE_ER2_ORIGIN=https://your-blupe-host.example \
  -v blupe-er2-data:/app/run-data blupe-gemini-er2 \
  --bind 0.0.0.0 --live --station <station-id>
```

## Verification

See the [integration completion checklist](docs/COMPLETION-CHECKLIST.md)
and [command-contract evidence](docs/ER2-VERIFICATION.md) for the tested
revisions, coverage, and outstanding deployment and station acceptance.
