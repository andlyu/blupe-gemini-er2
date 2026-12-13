"""Gemini Robotics ER 2 transport for the shared, measured YAM policy."""
import copy
import json
from urllib import error, request

from remote_yam.gemini_policy import NoRedirect
from remote_yam.robocurve_policy import RoboCurveResponsesAdapter
from remote_yam.robocurve_trajectory import NAMES, InvalidMove
from remote_yam.session import _trajectory_waypoints

MODEL_ID = "gemini-robotics-er-2-preview"
METHOD = "Gemini Robotics ER 2"
PROVIDER = "gemini_er2"
ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL_ID}:generateContent"
MODEL_RESOURCE = ENDPOINT.removesuffix(":generateContent")


def user_parts(content):
    if isinstance(content, str):
        return [{"text": content}]
    parts = []
    for block in content:
        if block["type"] == "input_text":
            parts.append({"text": block["text"]})
        elif block["type"] == "input_image":
            prefix, data = block["image_url"].split(";base64,", 1)
            if prefix not in {"data:image/jpeg", "data:image/png"}:
                raise ValueError("ER 2 expects an embedded JPEG or PNG camera frame")
            parts.append({"inlineData": {"mimeType": prefix[5:], "data": data}})
        else:
            raise ValueError("Unsupported ER 2 user content")
    return parts


def generate_content_payload(payload, thinking_level):
    contents, system, calls = [], [], {}
    pending_results = []

    def flush_results():
        if pending_results:
            contents.append({"role": "user", "parts": pending_results.copy()})
            pending_results.clear()

    for item in payload["input"]:
        if item.get("type") == "function_call_output":
            name, provider_id = calls.pop(item["call_id"])
            result = {"name": name, "response": json.loads(item["output"])}
            if provider_id is not None:
                result["id"] = provider_id
            pending_results.append({"functionResponse": result})
            continue
        flush_results()
        if "_gemini_candidate" in item:
            contents.append(item["_gemini_candidate"])
        if item.get("type") == "function_call":
            calls[item["call_id"]] = (item["name"], item.get("_gemini_call_id"))
        elif item.get("role") == "system":
            system.append({"text": item["content"]})
        elif item.get("role") == "user":
            contents.append({"role": "user", "parts": user_parts(item["content"])})
    flush_results()
    if calls:
        raise ValueError("ER 2 conversation has calls without a result")

    declarations = []
    for tool in payload["tools"]:
        schema = copy.deepcopy(tool["parameters"])
        if tool["name"] == "move_to":
            targets = schema["properties"]["targets"]
            targets.setdefault("properties", {name: {"type": "number"} for name in NAMES})
            targets["additionalProperties"] = False
        declarations.append({"name": tool["name"], "description": tool["description"],
                             "parametersJsonSchema": schema})
    return {
        "systemInstruction": {"parts": system},
        "contents": contents,
        "tools": [{"functionDeclarations": declarations}],
        "toolConfig": {"functionCallingConfig": {
            "mode": "ANY", "allowedFunctionNames": [tool["name"] for tool in declarations],
        }},
        "generationConfig": {
            "thinkingConfig": {"thinkingLevel": thinking_level},
            "candidateCount": 1,
        },
    }


def decode_candidate(response, turn):
    candidates = response.get("candidates")
    if not isinstance(candidates, list) or len(candidates) != 1 or not isinstance(candidates[0], dict):
        raise RuntimeError("ER 2 did not return one usable candidate")
    candidate = candidates[0]
    if candidate.get("finishReason") != "STOP":
        raise RuntimeError("ER 2 generation ended without a complete candidate")
    content = candidate.get("content")
    if not isinstance(content, dict) or content.get("role") != "model":
        raise RuntimeError("ER 2 returned malformed model content")
    parts = content.get("parts")
    if not isinstance(parts, list) or not parts or any(not isinstance(part, dict) for part in parts):
        raise RuntimeError("ER 2 returned malformed candidate parts")
    output = []
    provider_ids = set()
    for index, part in enumerate(parts):
        if "functionCall" in part:
            call = part["functionCall"]
            if (part.get("thought") is True or not isinstance(call, dict)
                    or not isinstance(call.get("name"), str) or not call["name"]
                    or not isinstance(call.get("args"), dict)):
                raise RuntimeError("ER 2 returned a malformed function call")
            provider_id = call.get("id")
            if provider_id is not None:
                if not isinstance(provider_id, str) or not provider_id or provider_id in provider_ids:
                    raise RuntimeError("ER 2 returned an invalid or duplicate function call ID")
                provider_ids.add(provider_id)
            # Local identity is per turn even when Google omits its optional ID.
            output.append({"type": "function_call", "name": call["name"],
                           "call_id": f"er2-{turn}-{index}", "_gemini_call_id": provider_id,
                           "arguments": json.dumps(call["args"], allow_nan=False)})
        elif part.get("thought") is not True and isinstance(part.get("text"), str):
            output.append({"type": "message", "role": "assistant",
                           "content": [{"type": "output_text", "text": part["text"]}]})
    if not output:
        output.append({"type": "reasoning", "summary": []})
    # Store the complete original Content once. Signatures are opaque and can
    # be carried by parts other than the function call itself.
    output[0]["_gemini_candidate"] = copy.deepcopy(content)
    return {"output": output, "usage": response.get("usageMetadata", {})}


class ER2Adapter(RoboCurveResponsesAdapter):
    provider_name = PROVIDER

    def __init__(self, api_key, *, runner_name, thinking_level="LOW",
                 timeout_s=25, **kwargs):
        if thinking_level not in {"LOW", "HIGH"}:
            raise ValueError("Choose LOW or HIGH ER 2 thinking")
        super().__init__(api_key, MODEL_ID, ENDPOINT, **kwargs)
        # Retain the shared YAM instructions and geometry with deliberate,
        # observation-driven movement.
        self.set_prompt_version("original-robocurve")
        self._system_prompt += (
            "\nCheck fresh feedback and camera images after each move. Keep the other arm parked "
            "when a single arm is sufficient. Treat model actions as proposals and respect the "
            "station's measured limits. Give up if key geometry or visibility is uncertain, "
            "and use done only after confirming the object outcome from fresh images."
        )
        self._geometry.preserve_uninstructed = True
        self.runner_name = runner_name
        self.reasoning_effort = thinking_level
        self.underlying_models = {"policy": {
            "provider": "Google Gemini Developer API", "requested_id": MODEL_ID,
            "resolved_id": None, "endpoint": ENDPOINT, "api": "generateContent",
            "streaming": False, "thinking_level": thinking_level, "variant": "standard preview",
        }}
        self.timeout_s = timeout_s
        self._urlopen = request.build_opener(NoRedirect).open

    def configure_robot_workspace(self, robot_id, *, report=None):
        super().configure_robot_workspace(robot_id, report=report)
        self._geometry.preserve_uninstructed = True

    def public_config(self):
        return {
            **super().public_config(), "model": METHOD, "display_name": METHOD,
            "runner_name": self.runner_name, "execution_mode": "human-initiated",
            "underlying_models": self.underlying_models,
        }

    def _post_json(self, payload):
        if self.cancelled() or self._pending is not None:
            raise RuntimeError("ER 2 inference blocked while stopped or while motion is pending")
        wire = generate_content_payload(payload, self.reasoning_effort)
        self._record("er2_request", call=self._calls, endpoint=ENDPOINT, request=wire)
        req = request.Request(ENDPOINT, data=json.dumps(wire, allow_nan=False).encode(),
                              headers={"x-goog-api-key": self._api_key,
                                       "Content-Type": "application/json"}, method="POST")
        try:
            with self._urlopen(req, timeout=self.timeout_s) as response:
                raw = json.load(response)
        except error.HTTPError as exc:
            status = exc.code
            exc.close()
            raise RuntimeError(f"ER 2 inference returned HTTP {status}") from None
        except (OSError, ValueError) as exc:
            raise RuntimeError(f"ER 2 inference failed ({type(exc).__name__})") from None
        if self.cancelled():
            raise RuntimeError("ER 2 inference cancelled by Stop")
        if not isinstance(raw, dict):
            raise RuntimeError("ER 2 returned a non-object response")
        resolved = raw.get("modelVersion")
        current = self.underlying_models["policy"]["resolved_id"]
        if resolved and current and current != resolved:
            raise RuntimeError("ER 2 provider changed the reported model version during this run")
        if isinstance(resolved, str) and resolved and resolved != current:
            self.underlying_models["policy"]["resolved_id"] = resolved
            self._interaction("model_version", "Google reported an ER 2 model version",
                              resolved_model=resolved)
        result = decode_candidate(raw, self._calls)
        result["model_version"] = self.underlying_models["policy"]["resolved_id"]
        return result

    def _validate_waypoints(self, points):
        if not points:
            return points  # The shared parser returns an empty list on Stop.
        try:
            return _trajectory_waypoints(points)
        except ValueError as exc:
            if self._pending is not None:
                self._tool_result(self._pending["call_id"], {
                    "ok": False, "error": str(exc), "code": "invalid_generated_packet",
                    "stage": "local_validation", "steps": 0,
                })
                self._pending = None
            raise InvalidMove(str(exc), "invalid_generated_packet") from exc

    def build_trajectory(self, prompt, observation, first_step_id):
        return self._validate_waypoints(super().build_trajectory(prompt, observation, first_step_id))

    def rebuild_pending_trajectory(self, observation, first_step_id):
        return self._validate_waypoints(super().rebuild_pending_trajectory(observation, first_step_id))

    def trajectory_failed(self, code, message, waypoint_count, *, feedback=None):
        if code == "joint_settle_timeout":
            raise RuntimeError(f"ER 2 run stopped after motion timed out: {message}")
        return super().trajectory_failed(code, message, waypoint_count, feedback=feedback)
