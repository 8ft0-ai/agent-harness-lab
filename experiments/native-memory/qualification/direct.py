"""Direct-provider qualification only. Load inside the disposable bridge process."""

FIELDS = ["rollout_summary", "rollout_slug"]
V2_SCHEMA = {
    "type": "object",
    "properties": {key: {"type": "string"} for key in FIELDS},
    "required": FIELDS,
    "additionalProperties": False,
}


def preserve_schema(bridge):
    """Narrow override for the exact pinned SkillEvaluator translator."""
    original = bridge._responses_to_chat_request

    def translate(payload, **kwargs):
        chat, custom, namespaces = original(payload, **kwargs)
        fmt = (payload.get("text") or {}).get("format")
        if fmt is None or fmt == {"type": "text"}:
            return chat, custom, namespaces
        if (not isinstance(fmt, dict) or fmt.get("type") != "json_schema"
                or fmt.get("strict") is not True or fmt.get("schema") != V2_SCHEMA
                or not isinstance(fmt.get("name"), str) or not fmt["name"]):
            raise bridge.BridgePayloadError("unsupported extraction format")
        chat["response_format"] = {
            "type": "json_schema",
            "json_schema": {key: fmt[key] for key in ("name", "strict", "schema")},
        }
        return chat, custom, namespaces

    bridge._responses_to_chat_request = translate


def classify(bridge, response, model, alias):
    """Return a content-free verdict for one non-streaming v2 completion."""
    import json

    if not isinstance(response, dict) or response.get("model") not in (model, alias):
        return "model_identity"
    choices = response.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        return "choice_envelope"
    if choices[0].get("finish_reason") != "stop":
        return "finish_reason"
    try:
        events = list(bridge.chat_completion_to_responses_events(response))
        output = events[-1]["response"]["output"]
        if len(output) != 1 or output[0]["type"] != "message":
            return "unexpected_output"
        text = output[0]["content"][0]["text"]
    except (bridge.BridgePayloadError, KeyError, IndexError, TypeError):
        return "bridge_envelope"
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return "json_decode"
    if (not isinstance(value, dict) or set(value) != set(FIELDS)
            or not all(isinstance(v, str) and v.strip() for v in value.values())):
        return "v2_fields"
    return "valid"
