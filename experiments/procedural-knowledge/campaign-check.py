"""Full-campaign qualification of the executable launcher; entirely synthetic."""
import argparse
import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def load(p):
    return json.loads(p.read_text())


def exercise(runtime, head, scratch):
    common = [sys.executable, "-B", str(HERE / "campaign.py"), "--runtime", str(runtime),
              "--state", str(scratch), "--expected-head", head]
    claims = {}
    for scenario in ("normal", "quota", "timeout", "identity", "usage", "route", "cap", "length"):
        args = [*common, "--offline", "--scenario", scenario]
        proc = subprocess.run(args, capture_output=True, text=True, timeout=180)
        try:
            launch = json.loads(proc.stdout)
        except ValueError:
            raise AssertionError((scenario, proc.returncode, proc.stderr)) from None
        run = scratch / launch["run"]
        payload = load(run / "closeout.json")
        records = payload["records"]
        counts = dict(Counter(r["status"] for r in records))
        assert payload["binding"]["candidate"] == head and payload["binding"]["scenario"] == scenario
        assert payload["mode"] == "OFFLINE_SYNTHETIC" and payload["billing_verified"] is False
        assert not list(run.glob("cell-input-*")), "per-cell input staging survived"
        assert len(records) == len({(r["task"], r["arm"]) for r in records}) == 24
        assert len(set(r["session"] for r in records if r.get("session"))) == 24 - counts.get("unrun", 0)
        assert all(r.get("meter", {}).get("cleanup") is True for r in records if r["status"] != "unrun")
        totals = payload["totals"]
        assert totals["reserved_output"] == totals["admitted"] * 32768
        assert totals["reported_input"] == 31 * totals["reported"]
        assert totals["settled_input"] == 31 * totals["settled"]
        assert totals["mock_received"] == totals["admitted"]
        assert payload["all_started_ledgers_reconciled"] is True
        assert payload["reported_usage_complete"] is (scenario in ("normal", "route", "cap", "length"))
        if scenario == "normal":
            assert proc.returncode == 0 and payload["state"] == "closed" and counts == {"complete": 24}
            assert payload["report"]["by_arm"]["A"]["verified"] == 8
            assert payload["report"]["by_arm"]["B"]["verified"] == 8
            assert payload["report"]["by_arm"]["C"]["verified"] == 8
            assert payload["report"]["C_delivery"] == {
                "delivered": 3, "not_delivered": 5, "verified_success_delivered": 3,
                "verified_success_not_delivered": 5,
            }
            assert totals["admitted"] == totals["settled"] == 51
            assert totals["reported_output"] == totals["settled_output"] == 561
            assert all(r["task_read_before_final"] for r in records)
            assert all(r["native_skill_catalogued"] is True for r in records if r["arm"] == "C")
            assert all(r["native_skill_catalogued"] is None for r in records if r["arm"] != "C")
            before = {p.relative_to(run): p.read_bytes() for p in run.rglob("*") if p.is_file()}
            again = subprocess.run(args, capture_output=True, text=True, timeout=15)
            assert again.returncode == 3 and "already claimed" in again.stderr
            assert before == {p.relative_to(run): p.read_bytes() for p in run.rglob("*") if p.is_file()}
        elif scenario in ("cap", "length"):
            reason = "request_ceiling" if scenario == "cap" else "output_length"
            assert counts == {"complete": 23, "limited": 1} and proc.returncode == 0
            assert records[1]["reason"] == reason and records[1]["answer"] is None
            assert records[1]["meter"]["admitted"] == records[1]["meter"]["settled"] == 1
            assert records[1]["meter"]["reported_output"] == (11 if scenario == "cap" else 32768)
        else:
            reason = {"quota": "provider_http_429", "timeout": "request_timeout",
                      "identity": "provider_identity", "usage": "request_unsettled",
                      "route": "effective_route"}[scenario]
            assert proc.returncode == 2 and payload["state"] == "stopped" and payload["reason"] == reason, payload
            assert counts == {"complete": 1, "no_score": 1, "unrun": 22}
            assert records[1]["input"] is None and records[1]["output"] is None
            assert all(r.get("meter") is None for r in records[2:])
            assert totals["admitted"] == (2 if scenario == "route" else 3)
            assert totals["unsettled"] == (0 if scenario == "route" else 1)
            assert totals["unknown_usage"] == (0 if scenario == "route" else 1)
            assert sorted(p.name for p in run.iterdir() if p.is_dir()) == ["01", "02"]
        claims[scenario] = {**counts, "admitted": totals["admitted"], "settled": totals["settled"],
                            "reported_input": totals["reported_input"], "reported_output": totals["reported_output"],
                            "reserved_output": totals["reserved_output"], "unsettled": totals["unsettled"],
                            "reason": payload["reason"]}
    prior = set(scratch.iterdir())
    p = subprocess.run([*common, "--live"], capture_output=True, text=True, timeout=15)
    assert p.returncode != 0 and set(scratch.iterdir()) == prior
    bad_head = list(common)
    bad_head[-1] = "0" * 40
    p = subprocess.run([*bad_head, "--offline"], capture_output=True, text=True, timeout=15)
    assert p.returncode == 3 and set(scratch.iterdir()) == prior
    return {"mode": "OFFLINE_SYNTHETIC", "trials": claims, "duplicate_replay_rejected": True,
            "live_mode_absent": True, "wrong_head_rejected": True}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--runtime", type=Path, required=True)
    p.add_argument("--expected-head", required=True)
    a = p.parse_args()
    os.umask(0o077)
    with TemporaryDirectory(prefix="pi32-campaign-qualification.") as tmp:
        result = exercise(a.runtime, a.expected_head, Path(tmp).resolve())
    assert not Path(tmp).exists(), "qualification scratch state not cleaned"
    print(json.dumps({**result, "cleanup": True}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
