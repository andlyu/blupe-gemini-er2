# Gemini Robotics ER 2 run API

The [Robo-house playground](https://gemini-er2-robohouse.54.209.185.15.sslip.io/)
uses BluPe-managed Gemini access for `gemini-robotics-er-2-preview`. API clients
use the same queue, station limits, and Stop control as the site. Runs use the
confirmed name and queue email supplied by the caller. Run prompts and replay
records may be public. The queue email is used for robot admission.

## Open a session

The examples use Bash, curl, and jq. Keep the cookie file and session token
private. Make POST requests with the playground origin and JSON content type.

```sh
er2_origin=https://gemini-er2-robohouse.54.209.185.15.sslip.io
er2_cookies="$(mktemp)"
trap 'rm -f "$er2_cookies"' EXIT

er2_session="$(curl --fail-with-body --silent --show-error \
  --cookie-jar "$er2_cookies" -H "Origin: $er2_origin" \
  -H 'Content-Type: application/json' --data '{}' "$er2_origin/api/session")"
er2_token="$(jq -er .csrf <<<"$er2_session")"
jq '{robot_id, read_only, model: .configured_providers.gemini_er2}' <<<"$er2_session"
```

The session reports the station ID and whether the service provides Gemini
access in `configured_providers.gemini_er2.api_key_mode`. Robo-house uses
`managed`. Use the same cookie throughout the run.

## Start a run

The next command joins the physical robot queue. Set `BLUPE_RUNNER_NAME` and
`BLUPE_RUNNER_EMAIL` to your confirmed details, and `BLUPE_TASK` to the task you
intend to run on the station. The run duration is in seconds and accepts
integer values from 60 to 600.

```sh
jq -n --arg name "${BLUPE_RUNNER_NAME:?Set your confirmed name}" \
  --arg email "${BLUPE_RUNNER_EMAIL:?Set your queue email}" \
  --arg task "${BLUPE_TASK:?Set the robot task}" \
  '{runner_name:$name, email:$email, prompt:$task, run_duration_s:180,
    provider:"gemini_er2", model:"Gemini Robotics ER 2"}' |
  curl --fail-with-body --silent --show-error --cookie "$er2_cookies" \
    -H "Origin: $er2_origin" -H "X-YAM-Runner-Token: $er2_token" \
    -H 'Content-Type: application/json' --data-binary @- "$er2_origin/api/run"
```

Keep the returned `attempt_id`. A queued response means the request entered the
normal queue. If the launch response is lost, check status before starting a
new run.

## Check status or stop

```sh
curl --fail-with-body --silent --show-error --cookie "$er2_cookies" \
  "$er2_origin/api/status" |
  jq '{attempt_id, status, error, session_id, episode_id}'

# Cancel your queued run or stop your active run.
curl --fail-with-body --silent --show-error --cookie "$er2_cookies" \
  -H "Origin: $er2_origin" -H "X-YAM-Runner-Token: $er2_token" \
  -H 'Content-Type: application/json' --data '{}' "$er2_origin/api/stop"
```

The [run library](https://gemini-er2-robohouse.54.209.185.15.sslip.io/#past-runs)
shows retained replays once recordings are available.
