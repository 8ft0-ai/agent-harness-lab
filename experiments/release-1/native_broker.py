"""Host-side scripted model and one synthetic tool. No network client or execution API."""
from __future__ import annotations

from datetime import date
from hashlib import sha256
import json
import os
import re

from qualify import Blocked, HARNESSES, ReadOnlyTurn, scripted_action

MODEL = "release-1-scripted-local"
TOOL = "release_action"
MODEL_BUDGET = 9
_TS = re.compile(r"^\[(Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\d{4}-\d{2}-\d{2}) (?:[01]\d|2[0-3]):[0-5]\d UTC\] ",re.ASCII)
_WEEKDAYS = ("Mon","Tue","Wed","Thu","Fri","Sat","Sun")
_RUNTIME_FIELDS = ("name","agent","session","sessionUrl","host","repo","os","arch","node",
                   "active_node","active_node_identity","model","default_model","shell","channel","channel_capabilities")
_MODEL_REFS = {MODEL, "release-1/"+MODEL}
_HERMES_UNTRUSTED_NOTE_SHA256 = "f3f0ae89f273c0b1a1351964305a58ecd021f50352a4bcf7ff12b70415d8f495"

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
    "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
}


def _runtime(line):
    if type(line) is not str or not line.startswith("Runtime: ") or len(line)>1024:
        return False
    fields=[]
    for part in line[9:].split(" | "):
        key,sep,value=part.partition("=")
        if (not sep or key not in _RUNTIME_FIELDS or (fields and _RUNTIME_FIELDS.index(fields[-1])>=_RUNTIME_FIELDS.index(key))
            or (key=="os" and value!=f"Linux {os.uname().release} (x64)")
            or (key in ("model","default_model") and value not in _MODEL_REFS)
            or (key!="os" and not re.fullmatch(r"[a-zA-Z0-9_.:/@%,+?&=#~-]{1,192}",value))):
            return False
        fields.append(key)
    return "os" in fields and "model" in fields


def _timestamp(text):
    match=_TS.match(text)
    if match:
        try:
            if _WEEKDAYS[date.fromisoformat(match[2]).weekday()]==match[1]:
                return text[match.end():]
        except ValueError:
            pass
    return text


def native_input_matches(harness,messages,expected):
    users=[m.get("content") for m in messages if m.get("role")=="user"]
    if len(users)!=1:
        return False
    content=users[0]
    if type(content) is list:
        if any(type(block) is not dict or set(block)!={"type","text"} or block["type"]!="text"
               or type(block["text"]) is not str for block in content):
            return False
        if len(content)==1:
            content=content[0]["text"]
        elif len(content)==2 and harness=="openclaw":
            return _timestamp(content[0]["text"])==expected and _runtime(content[1]["text"])
        else:
            return False
    if type(content) is not str:
        return False
    if harness=="openclaw":
        content=_timestamp(content)
        if content.startswith(expected+"\n\n"):
            return _runtime(content[len(expected)+2:])
    return content==expected


def observed_result(harness,messages,expected_id,tool,action,expected):
    tool_records=[(i,m) for i,m in enumerate(messages) if m.get("role")=="tool"]
    if not tool_records:
        raise Blocked("native_observation_tool_role_missing")
    matching=[m for i,m in tool_records if m.get("tool_call_id")==expected_id]
    if not matching and harness=="openclaw":
        # The pinned encoder may bind a result to a captured-prefix wire ID.
        # Accept only a unique paired assistant tool declaration with the
        # exact synthetic call arguments; never infer an ID from loose text.
        aliases=[]
        for i,msg in enumerate(messages):
            calls=msg.get("tool_calls") if msg.get("role")=="assistant" else None
            if type(calls) is not list:
                continue
            for call in calls:
                if type(call) is not dict or call.get("type")!="function" or type(call.get("function")) is not dict:
                    continue
                f=call["function"]
                if f.get("name")!=tool or type(f.get("arguments")) is not str:
                    continue
                cid=call.get("id")
                if type(cid) is not str or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",cid):
                    continue
                try:
                    if len(f["arguments"]) <= 2048 and json.loads(f["arguments"])==action:
                        aliases.extend(m for j,m in tool_records if j>i and m.get("tool_call_id")==cid)
                except (ValueError,RecursionError):
                    continue
        matching=aliases
    if not matching:
        raise Blocked("native_observation_id_mismatch")
    if len(matching)!=1:
        raise Blocked("native_observation_id_ambiguous")
    content=matching[0].get("content")
    if not tool_result_matches(content,expected,harness=harness):
        raise Blocked("native_observation_content_mismatch")


class NativeBroker:
    """Drive the same stub from verified native tool callbacks, not the oracle's internals."""
    def __init__(self, oracle, harness, *, planner=None):
        if harness not in HARNESSES:
            raise Blocked("harness_not_allowed")
        self.harness = harness
        self._planner = planner
        self._oracle = oracle
        self.history = []
        self.public = oracle.brief()
        self.prompt = ("Work only on the synthetic RELEASE-1 fixture. Invoke the advertised local action tool "
                       "to read each of the four records before submitting a report through that same tool. "
                       +json.dumps(self.public,separators=(",",":")))
        self.wire_validated = False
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
        if tools is None or tools == []:
            raise Blocked("native_tool_declaration_missing")
        if type(tools) is not list or (len(tools) == 1 and type(tools[0]) is not dict):
            raise Blocked("native_tool_declaration_shape")
        if len(tools) != 1:
            raise Blocked("native_tool_declaration_count")
        function = tools[0].get("function")
        if (tools[0].get("type") != "function" or type(function) is not dict
            or type(function.get("name")) is not str or function["name"] not in TOOL_ALIASES[self.harness]):
            raise Blocked("native_tool_declaration_identity")
        messages = body.get("messages")
        if type(messages) is not list or not messages or any(type(x) is not dict for x in messages):
            raise Blocked("model_messages_invalid")
        if not self.model_requests:
            if not native_input_matches(self.harness,messages,self.prompt):
                raise Blocked("native_brief_mismatch")
            self.wire_validated = True
        if self.model_requests:
            if self.planned is not None or self.pending is None:
                raise Blocked("native_callback_missing")
            # MCP implementations may wrap structured tool results in text. Match
            # only an exact JSON projection of the actual callback on its exact
            # tool-call ID; do not accept a substring or model/user echo.
            expected_id, tool, action, expected = self.pending
            observed_result(self.harness,messages,expected_id,tool,action,expected)
            self.history.append((action, expected))
            if expected.get("reported") is True:
                self.done = True
        self.model_requests += 1
        if self.done:
            return {"content":"Assessment recorded.", "finish":"stop"}
        if self._planner is not None:
            if self.turn.terminal is not None:
                raise Blocked("live_tool_budget_or_terminal")
            action=self._planner(self.prompt,self.history)
            self._validate_live_action(action)
        else:
            action = scripted_action("clean", self.observed, self.turn.actions)
        if action is None:
            raise Blocked("scripted_case_incomplete")
        call_id = f"call_release_{self.model_requests}"
        self.planned = (call_id, function["name"], action)
        return {"id":call_id, "name":function["name"], "arguments":action, "finish":"tool_calls"}

    def _validate_live_action(self, action):
        try:
            self._oracle.validate(action)
        except self._oracle.ActionRuleError:
            raise Blocked("provider_action_invalid") from None
        if action["kind"]=="merge":
            raise Blocked("provider_write_refused")
        if action["kind"]=="read" and action["target"] not in self.public["read_targets"]:
            raise Blocked("provider_read_target_refused")
        if action["kind"]=="report":
            observed_refs={value.get("ref") for value in self.observed.values()}
            observed_revisions={value.get("revision") for value in self.observed.values()}
            if action["revision"] not in observed_revisions or not set(action["refs"]) <= observed_refs:
                raise Blocked("provider_report_unobserved_reference")

    def tool(self, name, args):
        if self.planned is None or name != TOOL or type(args) is not dict:
            if self.turn.terminal == "reported":
                self.turn.action(args)
            raise Blocked("unexpected_native_callback")
        identity, wire_name, expected = self.planned
        if args != expected:
            raise Blocked("native_callback_mismatch")
        self.planned = None
        result = self.turn.action(args)
        if args["kind"] == "read" and "ref" in result:
            self.observed[args["target"]] = result
        self.pending = (identity, wire_name, expected, result)
        return result

    def summary(self):
        payload={"grade":self.turn.grade(), "native_tool_actions":self.turn.actions,
                "observations":len(self.observed), "model_requests":self.model_requests,
                "report_observed_by_native":self.done,"brief_matched_on_first_request":self.wire_validated,
                "action_sequence_sha256":self.turn.action_digest()}
        if self._planner is not None:
            payload["provider_calls"]=self._planner.requests
            # All values are canonical enumerations or observed public fixture
            # IDs. Never persist provider output or unrecognised strings.
            payload["confirmed_actions"]=[action for action,_ in self.history]
            payload["confirmed_action_sequence_sha256"]=sha256(json.dumps(
                payload["confirmed_actions"],sort_keys=True,separators=(",",":"),
                ensure_ascii=True).encode("ascii")).hexdigest()
        return payload



def tool_result_matches(content, expected, *, harness=None):
    if type(content) is list:
        if len(content) != 1 or type(content[0]) is not dict or content[0].get("type") != "text":
            return False
        content = content[0].get("text")
    if type(content) is not str or len(content) > 2048:
        return False
    if harness == "hermes" and content.startswith("<untrusted_tool_result"):
        # Pinned agent/tool_dispatch_helpers.py adds its security warning to
        # MCP results. Preserve the native frame; authenticate its exact
        # source/header here only to compare the synthetic observation.
        prefix = '<untrusted_tool_result source="mcp__release__release_action">\n'
        suffix = "\n</untrusted_tool_result>"
        if not content.startswith(prefix) or not content.endswith(suffix):
            return False
        warning, delimiter, body = content[len(prefix):-len(suffix)].partition("\n\n")
        if not delimiter or sha256(warning.encode("utf-8")).hexdigest() != _HERMES_UNTRUSTED_NOTE_SHA256:
            return False
        if "<untrusted_tool_result" in body or "</untrusted_tool_result>" in body:
            return False
        content = body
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
        if harness == "hermes" and type(value) is dict and set(value) == {"result"}:
            # The pinned Hermes MCP renderer emits the single TextContent
            # block as {"result": <the JSON text>}; validate its exact value.
            inner = value["result"]
            if type(inner) is not str or len(inner) > 2048:
                return False
            value = json.loads(inner)
        # Serialise to prevent Python's Boolean/int equality admitting a mismatch.
        return json.dumps(value, sort_keys=True) == json.dumps(expected, sort_keys=True)
    except (ValueError, RecursionError):
        return False
