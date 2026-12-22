"""Focused native Pi settlement controls through the injected synthetic relay."""
import argparse
import io
import json
import os
import socket
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
CASES = {
    "no_cache": (31, 0, 0),
    "cache_read": (26, 5, 0),
    "cache_read_write": (23, 5, 3),
    "all_prompt_cached": (0, 31, 0),
    "cache_over_prompt": None,
    "negative_cache": None,
    "invalid_total": None,
    "conflicting_usage": None,
    "wrong_model": None,
    "safety_stop": None,
}


def factory_for(scenario, relay, mock):
    opens = []

    class Fixture(mock.Upstream):
        def request(self, method, path, body, headers):
            super().request(method, path, body, headers)
            assert self.stream is not None, "fixture response missing"
            if self.request_number == 1:
                return
            frames = [json.loads(p[6:]) for p in self.stream.getvalue().split(b"\n\n")
                      if p.startswith(b"data: ") and p != b"data: [DONE]"]
            if self.request_number == 2:
                # The real stopped cell had two settled native tool responses
                # before the decisive third response.
                frames[0]["choices"][0]["delta"] = {
                    "role": "assistant",
                    "tool_calls": [self.tool("fixture-provider-task-again", "task.json")],
                }
                frames[1]["choices"][0]["finish_reason"] = "tool_calls"
            elif self.request_number == 3:
                frame = next(f for f in frames if f.get("usage") is not None)
                u = frame["usage"]
                cache = CASES[scenario]
                if cache is not None:
                    if cache[1] or cache[2]:
                        u["prompt_tokens_details"] = {"cached_tokens": cache[1], "cache_write_tokens": cache[2]}
                elif scenario == "cache_over_prompt":
                    u["prompt_tokens_details"] = {"cached_tokens": 25, "cache_write_tokens": 7}
                elif scenario == "negative_cache":
                    u["prompt_tokens_details"] = {"cached_tokens": -1}
                elif scenario == "invalid_total":
                    u["total_tokens"] = 43
                elif scenario == "conflicting_usage":
                    frames.append({**frame, "usage": {**u, "prompt_tokens": 32, "total_tokens": 43}})
                elif scenario == "wrong_model":
                    for f in frames:
                        f["model"] = "unexpected-model"
                elif scenario == "safety_stop":
                    frames[0]["choices"][0]["delta"] = {"role": "assistant", "content": ""}
                    frames[1]["choices"][0]["finish_reason"] = "content_filter"
            else:
                raise AssertionError("fixture attempted a fourth request")
            self.stream = io.BytesIO(b"".join(b"data: " + json.dumps(f).encode() + b"\n\n" for f in frames)
                                     + b"data: [DONE]\n\n")

    return lambda _timeout: Fixture(4, "B", "none", relay.MODEL, relay.MOCK_KEY, opens), opens


def verified_launcher(head):
    rel = HERE.relative_to(REPO) / "campaign.py"
    blob = subprocess.check_output(["git", "--no-replace-objects", "-C", str(REPO), "cat-file",
                                   "blob", f"{head}:{rel.as_posix()}"])
    assert blob == (REPO / rel).read_bytes(), "launcher bytes differ from reviewed candidate"
    launcher = ModuleType("nvidia_parity_launcher")
    launcher.__file__ = str(REPO / rel)
    exec(compile(blob, launcher.__file__, "exec"), launcher.__dict__)
    _, source = launcher.source_bound(head)
    launcher.grade = launcher.checked_module("grade.py", source)
    launcher.relay = launcher.checked_module("nvidia_relay.py", source)

    def forbidden(*_args, **_kwargs):
        raise AssertionError("real credential/transport forbidden in parity qualification")

    launcher.relay.load_owner_credential = forbidden
    launcher.relay.https_factory = forbidden
    return launcher, launcher.checked_module("nvidia_relay_mock.py", source)


def main():
    if {name for _, name in socket.if_nameindex()} != {"lo"} \
            or len(Path("/proc/self/net/route").read_text().splitlines()) != 1:
        raise SystemExit("parity qualification requires a kernel loopback-only namespace without routes")
    p = argparse.ArgumentParser()
    p.add_argument("--runtime", required=True, type=Path)
    p.add_argument("--expected-head", required=True)
    a = p.parse_args()
    os.umask(0o077)
    launcher, mock = verified_launcher(a.expected_head)
    manifest = launcher.grade.load_json(HERE / "manifest.json")
    _, oracle, fixtures = launcher.grade.setup()
    runtime, node = launcher.runtime_path(a.runtime)
    checked = {}
    with TemporaryDirectory(prefix="pi32-cache-parity-") as tmp:
        root = Path(tmp)
        for scenario, expected in CASES.items():
            state = root / scenario
            state.mkdir()
            factory, opens = factory_for(scenario, launcher.relay, mock)
            cell, row, _ = launcher.execute_cell(state, 4, fixtures["restore-audit"], "B", "none",
                                                 runtime, node, manifest, 25, "RELAY_SYNTHETIC",
                                                 launcher.relay.MOCK_KEY, factory)
            m = row["meter"]
            assert m["cleanup"] and m["ledger_complete"] and len(opens) == m["egress_opened"] == 3
            wire = [json.loads(line) for line in (cell / "requests.jsonl").read_bytes().splitlines()]
            target = [e for e in wire if (e["event"] == "settled" and e.get("request") == 3)
                      or e["event"] == "stop"]
            result = {"status": row["status"], "reason": row["reason"], "opened": m["egress_opened"],
                      "eof": m["egress_eof"], "reported": m["reported"], "settled": m["settled"]}
            if expected is not None:
                assert row["status"] == "complete" and launcher.grade.correct(row["answer"], oracle["restore-audit"])
                assert m["egress_eof"] == m["settled"] == m["reported"] == 3
                (last,) = [e for e in target if e["event"] == "settled"]
                diag = last["diagnostic"]
                assert (diag["nativeInput"], diag["nativeCacheRead"], diag["nativeCacheWrite"]) == expected
                assert diag["providerCacheRead"] == expected[1] and diag["providerCacheWrite"] == expected[2]
                assert sum(expected) == diag["providerPrompt"] == 31
                assert diag["nativeOutput"] == diag["providerOutput"] == 11 and diag["nativeTotal"] == 42
                result["numeric_parity"] = diag
            else:
                assert row["status"] == "no_score" and row["answer"] is None and m["settled"] == 2
                if scenario == "safety_stop":
                    (last,) = [e for e in target if e["event"] == "stop"]
                    assert last["predicate"] == row["reason"] == "native_safety_stop"
                    assert last["diagnostic"]["nativeStop"] == "error" and m["reported"] == m["egress_eof"] == 3
                    result["numeric_parity"] = last["diagnostic"]
                else:
                    assert row["reason"] == "relay_blocked_response"
                    assert m["egress_eof"] == m["reported"] == 2
                    assert not any(e["event"] in ("usage", "settled") and e.get("request") == 3 for e in wire)
            checked[scenario] = result
    assert not root.exists()
    print(json.dumps({"mode": "RELAY_SYNTHETIC_PARITY", "cases": checked, "scratch_removed": True},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
