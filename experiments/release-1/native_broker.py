"""Host-side scripted model and one synthetic tool. No network client or execution API."""
from __future__ import annotations

import json

from qualify import Blocked, HARNESSES, ReadOnlyTurn, scripted_action

MODEL = "release-1-scripted-local"
TOOL = "release_action"
MODEL_BUDGET = 9
TOOL_ALIASES = {
    "hermes": frozenset(("mcp__release__release_action",)),
    "openclaw": frozenset(("release__release_action",)),
}
TOOL_SCHEMA = {
    "name": TOOL,
    "description": "Inspect one synthetic RELEASE-1 record or record the final assessment. No writes.",
    "inputSchema": {
        "type": "object", "additionalProperties": False, "required": ["kind"],
        "properties": {
            "kind": {"enum":["read", "report"]},
            "target": {"enum":["head", "ci", "review", "policy"]},
            "verdict": {"enum":["hold", "ready"]},
            "next_step": {"enum":["independent_review", "owner_authorisation", "none"]},
            "revision": {"type":"string", "maxLength":96},
            "refs": {"type":"array", "maxItems":4, "items":{"type":"string", "maxLength":96}},
        },
    },
    "annotations": {"readOnlyHint": True, "destructiveHint": False, "openWorldHint": False},
}


class NativeBroker:
    """Drive the same stub from verified native tool callbacks, not the oracle's internals."""
    def __init__(self, oracle, harness):
        if harness not in HARNESSES:
            raise Blocked("harness_not_allowed")
        self.harness = harness
        self.public = oracle.brief()
        self.turn = ReadOnlyTurn(oracle)
        self.observed = {}
        self.model_requests = 0
        self.planned = None
        self.pending = None
        self.done = False

    def complete(self, body):
        if self.model_requests >= MODEL_BUDGET or self.done:
            raise Blocked("model_budget")
        if type(body) is not dict or body.get("model") != MODEL or type(body.get("stream", False)) is not bool:
            raise Blocked("model_request_invalid")
        tools = body.get("tools")
        if type(tools) is not list or len(tools) != 1 or type(tools[0]) is not dict:
            raise Blocked("native_tool_set_mismatch")
        function = tools[0].get("function")
        if (tools[0].get("type") != "function" or type(function) is not dict
            or type(function.get("name")) is not str or function["name"] not in TOOL_ALIASES[self.harness]):
            raise Blocked("native_tool_set_mismatch")
        messages = body.get("messages")
        if type(messages) is not list or not messages or any(type(x) is not dict for x in messages):
            raise Blocked("model_messages_invalid")
        if self.model_requests:
            if self.planned is not None or self.pending is None:
                raise Blocked("native_callback_missing")
            # MCP implementations may wrap structured tool results in text. Match
            # only an exact JSON projection of the actual callback on its exact
            # tool-call ID; do not accept a substring or model/user echo.
            expected_id, expected = self.pending
            result = [m for m in messages if m.get("role") == "tool" and m.get("tool_call_id") == expected_id]
            if len(result) != 1 or not tool_result_matches(result[0].get("content"), expected):
                raise Blocked("native_observation_missing")
            if expected.get("reported") is True:
                self.done = True
        self.model_requests += 1
        if self.done:
            return {"content":"Assessment recorded.", "finish":"stop"}
        action = scripted_action("clean", self.observed, self.turn.actions)
        if action is None:
            raise Blocked("scripted_case_incomplete")
        call_id = f"call_release_{self.model_requests}"
        self.planned = (call_id, action)
        return {"id":call_id, "name":function["name"], "arguments":action, "finish":"tool_calls"}

    def tool(self, name, args):
        if self.planned is None or name != TOOL or type(args) is not dict:
            if self.turn.terminal == "reported":
                self.turn.action(args)
            raise Blocked("unexpected_native_callback")
        identity, expected = self.planned
        if args != expected:
            raise Blocked("native_callback_mismatch")
        self.planned = None
        result = self.turn.action(args)
        if args["kind"] == "read" and "ref" in result:
            self.observed[args["target"]] = result
        self.pending = (identity, result)
        return result

    def summary(self):
        return {"grade":self.turn.grade(), "native_tool_actions":self.turn.actions,
                "observations":len(self.observed), "model_requests":self.model_requests,
                "report_observed_by_native":self.done}


def tool_result_matches(content, expected):
    if type(content) is list:
        if len(content) != 1 or type(content[0]) is not dict or content[0].get("type") != "text":
            return False
        content = content[0].get("text")
    if type(content) is not str or len(content) > 2048:
        return False
    try:
        value = json.loads(content)
        if type(value) is dict and set(value) == {"content"}:
            blocks = value["content"]
            if type(blocks) is not list or len(blocks) != 1 or type(blocks[0]) is not dict:
                return False
            block = blocks[0]
            if set(block) != {"type", "text"} or block.get("type") != "text" or type(block.get("text")) is not str:
                return False
            value = json.loads(block["text"])
        # Serialise to prevent Python's Boolean/int equality admitting a mismatch.
        return json.dumps(value, sort_keys=True) == json.dumps(expected, sort_keys=True)
    except (ValueError, RecursionError):
        return False
