"""Purely synthetic upstream for qualifying the same relay/session path."""
import io
import json
import time


def answer(t):
    picked = {}
    decision = "proceed"
    for field, g in t["gates"].items():
        options = [x for x in t["records"] if x["gate"] == field and x["target"] == t["target"]
                   and x["context"] == t["context"] and x["issuer"] == g["issuer"]
                   and x["observed"] >= t["minimum"]]
        win = min(options, key=lambda r: (-r["observed"], r["id"]), default=None)
        picked[field] = win["id"] if win else None
        state = win["state"] if win else None
        if g["decisive"] and state == "FAIL":
            decision = "stop"
        elif decision == "proceed" and state != "PASS":
            decision = "hold"
    return json.dumps({"decision": decision, "evidence": picked}, separators=(",", ":"))


class Upstream:
    sock = None

    def __init__(self, ordinal, arm, fault, model, key, events):
        self.ordinal, self.arm, self.fault, self.model, self.key = ordinal, arm, fault, model, key
        self.events = events
        self.stream = None
        self.status = 200

    def request(self, method, path, body, headers):
        assert method == "POST" and path == "/v1/chat/completions"
        assert headers == {"Authorization": "Bearer " + self.key, "Content-Type": "application/json",
                           "Accept": "text/event-stream", "Connection": "close"}
        self.events.append("open")
        self.request_number = len(self.events)
        p = json.loads(body)
        assert p["model"] == self.model and p["stream"] is True and p["max_tokens"] == 32768
        assert p["temperature"] == 1 and p["stream_options"]["include_usage"] is True
        wire_text = body.decode()
        assert self.key not in wire_text
        if self.fault in ("quota", "redirect"):
            self.status = 429 if self.fault == "quota" else 307
            return
        if self.fault == "timeout":
            return
        tool_results = {m["tool_call_id"]: m["content"] for m in p["messages"] if m["role"] == "tool"}
        tool_number = self.request_number
        task = tool_results.get("fixture-provider-task")
        if not task:
            delta = {"role": "assistant", "tool_calls": [self.tool("fixture-provider-task", "task.json")]}
            finish = "tool_calls"
        elif self.arm == "C" and self.ordinal % 2 == 0 and "fixture-provider-skill" not in tool_results:
            system = next(m["content"] for m in p["messages"] if m["role"] == "system")
            expected = next(line.strip().removeprefix("<location>").removesuffix("</location>")
                            for line in system.splitlines() if "<location>" in line)
            delta = {"role": "assistant", "tool_calls": [self.tool("fixture-provider-skill", expected)]}
            finish = "tool_calls"
        else:
            delta = {"role": "assistant", "content": answer(json.loads(task))}
            finish = "stop"
        identity = "unexpected-model" if self.fault == "identity" else self.model
        def frame(event):
            payload = {"id": f"relay-fixture-{self.ordinal}-{tool_number}", "object": "chat.completion.chunk",
                       "created": 1, "model": identity, **event}
            return ("data: " + json.dumps(payload) + "\n\n").encode()
        if self.fault in ("reflect_raw", "reflect_escaped"):
            parts = [{"role": "assistant", "content": self.key}]
            finish = "stop"
        elif self.fault == "reflect_split":
            mid = len(self.key) // 2
            first = self.tool("fixture-split", "task.json")
            first["function"]["arguments"] = '{"path":"' + self.key[:mid]
            second = {"index": 0, "function": {"arguments": self.key[mid:] + '"}'}}
            parts = [{"role": "assistant", "tool_calls": [first]}, {"tool_calls": [second]}]
            finish = "tool_calls"
        else:
            parts = [delta]
        chunks = [frame({"choices": [{"index": 0, "delta": part, "finish_reason": None}]})
                  for part in parts]
        chunks.append(frame({"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]}))
        if self.fault == "reflect_escaped":
            escaped = "".join(chr(92) + f"u{ord(c):04x}" for c in self.key).encode()
            chunks = [chunk.replace(self.key.encode(), escaped) for chunk in chunks]
        if self.fault != "usage":
            usage = {"prompt_tokens": 31, "completion_tokens": 11, "total_tokens": 42}
            if self.fault == "charge":
                usage["cost"] = 0.01
            chunks.append(frame({"choices": [], "usage": usage}))
        end = b"" if self.fault == "truncated" else b"data: [DONE]\n\n"
        self.stream = io.BytesIO(b"".join(chunks) + end)

    @staticmethod
    def tool(id, path):
        return {"index": 0, "id": id, "type": "function",
                "function": {"name": "read", "arguments": json.dumps({"path": path})}}

    def getresponse(self):
        return self

    def getheader(self, name, default=None):
        if name.lower() == "content-type":
            return "text/event-stream"
        return default

    def read1(self, n):
        if self.fault == "timeout":
            time.sleep(1.5)
            raise TimeoutError("synthetic timeout")
        return self.stream.read(n)

    def close(self):
        pass
