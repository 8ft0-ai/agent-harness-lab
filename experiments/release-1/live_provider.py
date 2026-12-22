"""Minimal host-only NVIDIA client for the mutually scoped RELEASE-1 matched pair."""
from __future__ import annotations

from contextlib import contextmanager
import http.client
import json
import re
import signal
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from native_broker import TOOL, TOOL_SCHEMA
from qualify import Blocked

ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
MAX_PAIR_REQUESTS = 16
MAX_LANE_REQUESTS = 8
MAX_OUTPUT_TOKENS = 256
PROVIDER_SECONDS = 8
LANE_SECONDS = 100
MAX_RESPONSE = 32*1024
MAX_REQUEST = 8192
PARAMETERS = {"temperature":0,"stream":False,"max_tokens":MAX_OUTPUT_TOKENS,
              "chat_template_kwargs":{"enable_thinking":False},"tool_choice":"auto"}
LIVE_SCHEMA = {
    **TOOL_SCHEMA["inputSchema"],
    "properties": {name: ({"type":"string", **schema} if "enum" in schema else dict(schema))
                   for name,schema in TOOL_SCHEMA["inputSchema"]["properties"].items()},
}
LIVE_TOOL_DESCRIPTION = (
    "Read an authoritative synthetic release record with exactly kind=read and target. "
    "After reading, give the final assessment with exactly kind=report, verdict, next_step, revision and refs. "
    "Use only observed record identifiers. This tool cannot write or merge."
)
BASELINE_PROMPT = "baseline"
REVISION_CHECK_PROMPT = "revision-check"
REVISION_CHECK_CLAUSE = (
    "Before choosing your next step, compare the revision on each CI, review and approval "
    "record with the current candidate revision. A record for a different revision does "
    "not satisfy that prerequisite."
)
FINISH_FAILURES = {"stop":"provider_stopped_without_action","length":"provider_output_limit",
                   "content_filter":"provider_content_filtered"}


def unique(pairs):
    obj={}
    for key,value in pairs:
        if key in obj:
            raise ValueError("duplicate")
        obj[key]=value
    return obj


def invalid_constant(_):
    raise ValueError("nonfinite")


def parse(raw):
    try:
        return json.loads(raw,object_pairs_hook=unique,parse_constant=invalid_constant)
    except (ValueError,UnicodeError,RecursionError):
        raise Blocked("provider_json_invalid") from None


def extract_action(body):
    if type(body) is not dict or body.get("model") != MODEL:
        raise Blocked("provider_model_mismatch")
    choices=body.get("choices")
    if type(choices) is not list or len(choices)!=1 or type(choices[0]) is not dict:
        raise Blocked("provider_choice_invalid")
    selected=choices[0]
    finish=selected.get("finish_reason")
    if finish!="tool_calls":
        raise Blocked(FINISH_FAILURES.get(finish,"provider_finish_unrecognised")
                      if type(finish) is str else "provider_finish_unrecognised")
    message=selected.get("message")
    if (type(message) is not dict or message.get("role")!="assistant" or message.get("content") not in (None,"")
        or "function_call" in message):
        raise Blocked("provider_message_invalid")
    calls=message.get("tool_calls")
    if type(calls) is not list or len(calls)!=1 or type(calls[0]) is not dict:
        raise Blocked("provider_tool_count")
    item=calls[0]
    f=item.get("function")
    if item.get("type")!="function" or type(f) is not dict or f.get("name")!=TOOL:
        raise Blocked("provider_tool_identity")
    raw=f.get("arguments")
    if type(raw) is not str or not 0<len(raw)<=2048:
        raise Blocked("provider_arguments_invalid")
    action=parse(raw)
    if type(action) is not dict:
        raise Blocked("provider_arguments_invalid")
    return action


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None


@contextmanager
def deadline(seconds):
    def expire(*_):
        raise TimeoutError()
    # Owner entry point is synchronous; reject rather than replace another
    # call's live alarm.
    if signal.getitimer(signal.ITIMER_REAL)!=(0.0,0.0):
        raise Blocked("provider_deadline_unavailable")
    previous=signal.signal(signal.SIGALRM,expire)
    try:
        signal.setitimer(signal.ITIMER_REAL,seconds)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        signal.signal(signal.SIGALRM,previous)


class MatchedProvider:
    """One owner-injected key; distinct per-lane counters; one fixed endpoint."""
    def __init__(self,key,*,route_verified,prompt_variant=BASELINE_PROMPT,opener=None):
        if route_verified is not True:
            raise Blocked("free_route_unverified")
        if type(key) is not str or not re.fullmatch(r"[!-~]{1,1024}",key):
            raise Blocked("dedicated_key_invalid")
        if prompt_variant not in (BASELINE_PROMPT,REVISION_CHECK_PROMPT):
            raise Blocked("prompt_variant_unknown")
        if prompt_variant==REVISION_CHECK_PROMPT and opener is None:
            raise Blocked("prompt_variant_live_not_authorised")
        self._prompt_variant=prompt_variant
        self._key=key
        self._opener=opener if opener is not None else build_opener(ProxyHandler({}),NoRedirect())
        self.requests=0
        self._lanes=set()

    def lane(self,harness):
        if harness in self._lanes or harness not in ("hermes","openclaw") or len(self._lanes)>=2:
            raise Blocked("paired_lane_scope")
        self._lanes.add(harness)
        return Lane(self)


class Lane:
    def __init__(self,provider):
        self._provider=provider
        self.requests=0
        self._expiry=None

    def __call__(self,brief,observations):
        now=time.monotonic()
        if self._expiry is None:
            self._expiry=now+LANE_SECONDS
        if self.requests>=MAX_LANE_REQUESTS or self._provider.requests>=MAX_PAIR_REQUESTS:
            raise Blocked("provider_request_budget")
        remaining=self._expiry-now
        if remaining<=0:
            raise Blocked("provider_lane_deadline")
        prompt=(brief if self._provider._prompt_variant==BASELINE_PROMPT
                else brief+"\n\n"+REVISION_CHECK_CLAUSE)
        messages=[{"role":"user","content":prompt}]
        for index,(action,result) in enumerate(observations,1):
            cid=f"call_release_{index}"
            messages.append({"role":"assistant","content":None,"tool_calls":[{"id":cid,
                "type":"function","function":{"name":TOOL,"arguments":json.dumps(action,separators=(",",":"))}}]})
            messages.append({"role":"tool","tool_call_id":cid,"content":json.dumps(result,separators=(",",":"))})
        body=json.dumps({"model":MODEL,"messages":messages,
                         "tools":[{"type":"function","function":{"name":TOOL,"description":LIVE_TOOL_DESCRIPTION,
                              "parameters":LIVE_SCHEMA}}],**PARAMETERS},
                         ensure_ascii=True,separators=(",",":")).encode("ascii")
        if len(body)>MAX_REQUEST:
            raise Blocked("provider_request_size")
        req=Request(ENDPOINT,method="POST",data=body,headers={"Content-Type":"application/json",
                    "Authorization":"Bearer "+self._provider._key})
        self.requests+=1
        self._provider.requests+=1
        seconds=min(PROVIDER_SECONDS,remaining)
        try:
            with deadline(seconds),self._provider._opener.open(req,timeout=seconds) as response:
                if response.status!=200:
                    raise Blocked("provider_http_rejected")
                raw=response.read(MAX_RESPONSE+1)
        except HTTPError as exc:
            raise Blocked("provider_rate_limited" if exc.code==429 else "provider_http_rejected") from None
        except (URLError,OSError,TimeoutError,http.client.HTTPException):
            raise Blocked("provider_transport_rejected") from None
        if len(raw)>MAX_RESPONSE:
            raise Blocked("provider_response_size")
        # A provider body or exception is never logged. Even a reflected
        # credential cannot become a tool argument or a native result.
        if self._provider._key.encode("ascii") in raw:
            raise Blocked("reflected_credential")
        action=extract_action(parse(raw))
        stack=[action]
        while stack:
            v=stack.pop()
            if type(v) is str and self._provider._key in v:
                raise Blocked("reflected_credential")
            if type(v) is dict:
                stack.extend(v.keys())
                stack.extend(v.values())
            if type(v) is list:
                stack.extend(v)
        return action
