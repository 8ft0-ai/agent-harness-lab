"""Qualification CLI: safe mocked HTTPS transport, no NVIDIA credential or network."""
import argparse
import hashlib
import json
import os
import socket
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from datetime import datetime, timezone
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
NETLESS = ["bwrap", "--unshare-net", "--die-with-parent", "--bind", "/", "/", "--dev", "/dev", "--"]


def load(p):
    return json.loads(p.read_bytes())


def invoke(common, scratch):
    results = {}
    for scenario in ("normal", "quota", "redirect", "identity", "usage", "timeout", "route", "truncated", "charge",
                     "reflect_raw", "reflect_escaped", "reflect_split"):
        p = subprocess.run([*common, "--offline-relay", "--scenario", scenario],
                           text=True, capture_output=True, timeout=150)
        assert p.stdout, (scenario, p.returncode, p.stderr)
        run = scratch / json.loads(p.stdout)["run"]
        x = load(run / "closeout.json")
        totals = x["totals"]
        counts = dict(Counter(r["status"] for r in x["records"]))
        assert x["mode"] == "RELAY_SYNTHETIC" and x["billing_verified"] is False
        assert totals["reserved_output"] == 32768 * totals["admitted"]
        assert not list(run.glob("cell-input-*"))
        assert not list(run.glob("[0-9][0-9]/relay.jsonl"))
        assert (run / "host-relay/01/relay.jsonl").is_file()
        if scenario == "normal":
            assert counts == {"complete": 24} and p.returncode == 0
            assert totals["egress_opened"] == totals["egress_eof"] == totals["admitted"] == totals["settled"] == 51
            assert totals["reported_input"] == 1581 and totals["reported_output"] == 561
            cs = x["report"]["C_delivery"]
            assert cs["delivered"] == 3 and cs["not_delivered"] == 5
            assert {a: r["verified"] for a, r in x["report"]["by_arm"].items()} == {"A": 8, "B": 8, "C": 8}
            assert all(r["task_read_before_final"] for r in x["records"])
            before = (run / "closeout.json").read_bytes()
            dupe = subprocess.run([*common, "--offline-relay"], text=True, capture_output=True, timeout=15)
            assert dupe.returncode == 3 and "already claimed" in dupe.stderr
            assert before == (run / "closeout.json").read_bytes()
        else:
            assert p.returncode == 2 and counts == {"complete": 1, "no_score": 1, "unrun": 22}, (scenario, x["reason"], totals)
            failed = x["records"][1]
            assert failed["answer"] is None and failed["input"] is None and failed["output"] is None
            assert totals["egress_opened"] == (2 if scenario == "route" else 3), (scenario, totals)
            assert totals["settled"] == 2, (scenario, totals)
            if scenario in ("truncated", "charge", "reflect_raw", "reflect_escaped", "reflect_split", "usage", "identity"):
                assert failed["meter"]["egress_eof"] == 0 and failed["meter"]["egress_errors"] == 1
                assert failed["reason"] == "relay_blocked_response"
                receipt = [json.loads(line) for line in (run / "host-relay/02/relay.jsonl").read_bytes().splitlines()]
                assert not any(r["event"] in ("validated", "eof") for r in receipt)
                wire = [json.loads(line) for line in (run / "02/requests.jsonl").read_bytes().splitlines()]
                assert not any(r["event"] in ("usage", "settled", "tool") for r in wire)
                for ledger in (run / "host-relay").rglob("*.jsonl"):
                    assert b"fixture-not-an-nvidia-credential" not in ledger.read_bytes()
            if scenario == "redirect":
                receipt = [json.loads(line) for line in (run / "host-relay/02/relay.jsonl").read_bytes().splitlines()]
                assert [e.get("status") for e in receipt if e["event"] == "http"] == [307]
            assert all(r.get("meter") is None for r in x["records"][2:])
        results[scenario] = {**counts, "admitted": totals["admitted"], "opened": totals["egress_opened"],
                             "settled": totals["settled"], "unsettled": totals["unsettled"], "reason": x["reason"]}
    return results


def approval_tests(common, scratch, head):
    paths = ("freeze.sha256", "campaign-freeze.sha256", "manifest.json")
    hashes = {p: hashlib.sha256((HERE / p).read_bytes()).hexdigest() for p in paths}
    mod = ModuleType("static_test_relay")
    exec(compile((HERE / "nvidia_relay.py").read_bytes(), str(HERE / "nvidia_relay.py"), "exec"), mod.__dict__)
    with patch.object(mod.http.client, "HTTPSConnection") as constructor:
        mod.https_factory(12)
        args, kw = constructor.call_args
        assert args == (mod.HOST,) and kw["port"] == 443 and kw["timeout"] == 12
        assert kw["context"].check_hostname and kw["context"].verify_mode == mod.ssl.CERT_REQUIRED
    # Strict complete provider frames: duplicate DONE, extra data following
    # DONE, malformed object and duplicate JSON keys are never forwardable.
    sample = dict(id="fixture-usage", object="chat.completion.chunk", created=1,
                  model=mod.MODEL, choices=[dict(index=0, delta={}, finish_reason="stop")])
    usage = {**sample, "choices": [], "usage": dict(prompt_tokens=1, completion_tokens=1, total_tokens=2)}
    frame = lambda obj: ("data: " + json.dumps(obj) + "\n\n").encode()
    ok = frame(sample) + frame(usage) + b"data: [DONE]\n\n"
    mod.verify_stream(ok, mod.MOCK_KEY, 32768)
    invalid = [ok+b"data: [DONE]\n\n", ok+frame(sample),
               frame({**sample, "unexpected": True})+frame(usage)+b"data: [DONE]\n\n",
               frame(sample).replace(b'"id":', b'"id":"duplicate","id":', 1)+frame(usage)+b"data: [DONE]\n\n"]
    for stream in invalid:
        try:
            mod.verify_stream(stream, mod.MOCK_KEY, 32768)
        except mod.UnsafeResponse:
            pass
        else:
            raise AssertionError("invalid SSE was accepted")
    before = set(scratch.iterdir())
    p = subprocess.run([*common, "--nvidia-live"], text=True, capture_output=True, timeout=15)
    assert p.returncode == 3 and "exact separate live approval required" in p.stderr and set(scratch.iterdir()) == before
    approval = scratch / "synthetic-only.json"
    receipt = dict(kind=mod.PLAN, candidate=head, sources=hashes, mode="LIVE",
                   endpoint="https://" + mod.HOST + mod.PATH, model=mod.MODEL,
                   cells=24, provider_entitlement_verified=True, credential_selector=mod.TAG,
                   expenditure_aud=0, paid_fallback=False,
                   not_before_utc="2026-12-21T01:00:00Z", expires_utc="2026-12-21T03:00:00Z",
                   owner_decision_ref="slack:CEXAMPLE01:9999999999.000001")
    when = datetime(2026, 12, 21, 2, tzinfo=timezone.utc)

    def assert_invalid(obj, now=None):
        approval.write_text(json.dumps(obj))
        try:
            mod.approval_record(approval, head, hashes, now or when)
        except ValueError:
            return
        raise AssertionError("invalid approval was accepted")

    approval.write_text(json.dumps(receipt))
    assert mod.approval_record(approval, head, hashes, when) == hashlib.sha256(approval.read_bytes()).hexdigest()
    assert_invalid({**receipt, "candidate": "0" * 40})
    assert_invalid({**receipt, "mode": "RELAY_SYNTHETIC"})
    assert_invalid({**receipt, "paid_fallback": True})
    assert_invalid({**receipt, "credential_selector": "another-key"})
    assert_invalid({**receipt, "owner_decision_ref": ""})
    assert_invalid({k: v for k, v in receipt.items() if k != "owner_decision_ref"})
    assert_invalid({**receipt, "endpoint": "https://example.invalid/v1/chat/completions"})
    assert_invalid(receipt, datetime(2026, 12, 22, tzinfo=timezone.utc))

    launcher = ModuleType("qualification_launcher")
    launcher.__file__ = str(HERE / "campaign.py")
    exec(compile((HERE / "campaign.py").read_bytes(), launcher.__file__, "exec"), launcher.__dict__)
    fixture_root = scratch / "offline-claim-test-only"
    fixture_root.mkdir(mode=0o700)
    b = {"mode": "LIVE", "candidate": head, "sources": hashes, "approval_sha256": "fixture-1"}
    launcher.claim(fixture_root, b)
    try:
        launcher.claim(fixture_root, {**b, "candidate": "a" * 40, "approval_sha256": "fixture-2",
                                      "sources": {**hashes, "manifest.json": "b" * 64}})
    except ValueError as e:
        assert "already claimed" in str(e)
    else:
        raise AssertionError("live one-shot claim was not sticky across an alternate ticket")


def main():
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise SystemExit("qualification parent requires a kernel loopback-only network namespace")
    p = argparse.ArgumentParser()
    p.add_argument("--runtime", required=True)
    p.add_argument("--expected-head", required=True)
    a = p.parse_args()
    os.umask(0o077)
    with TemporaryDirectory(prefix="pi32-nvidia-check-") as tmp:
        scratch = Path(tmp).resolve()
        common = [*NETLESS, sys.executable, "-B", str(HERE / "campaign.py"), "--runtime", a.runtime,
                  "--state", str(scratch), "--expected-head", a.expected_head]
        approval_tests(common, scratch, a.expected_head)
        result = invoke(common, scratch)
    assert not Path(tmp).exists()
    print(json.dumps({"mode": "RELAY_SYNTHETIC", "trials": result, "separate_approval": True,
                      "live_claim_sticky": True, "scratch_removed": True}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
