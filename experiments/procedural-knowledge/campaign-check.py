"""Full-campaign qualification of the executable launcher; entirely synthetic."""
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
from time import monotonic, sleep

HERE = Path(__file__).resolve().parent
NETLESS = ["bwrap", "--unshare-net", "--die-with-parent", "--bind", "/", "/", "--dev", "/dev", "--"]


def load(p):
    return json.loads(p.read_text())


def exercise(runtime, head, scratch, continuation=False):
    cells = 18 if continuation else 24
    arms = cells // 3
    normal_requests = cells * 2 + 3
    common = [*NETLESS, sys.executable, "-B", str(HERE / "campaign.py"), "--runtime", str(runtime),
              "--state", str(scratch), "--expected-head", head]
    if continuation:
        common.append("--continuation")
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
        assert len(records) == len({(r["task"], r["arm"]) for r in records}) == cells
        if continuation:
            follow = load(HERE / "continuation.json")
            order = [(t, a) for t, seq in follow["arm_per_task_order"].items() for a in seq]
            assert [(r["task"], r["arm"]) for r in records] == order
            assert all(x["assigned"] == arms for x in payload["report"]["by_arm"].values())
        assert len(set(r["session"] for r in records if r.get("session"))) == cells - counts.get("unrun", 0)
        assert all(r.get("meter", {}).get("cleanup") is True for r in records if r["status"] != "unrun")
        totals = payload["totals"]
        assert totals["reserved_output"] == totals["admitted"] * 32768
        assert totals["reported_input"] == 31 * totals["reported"]
        assert totals["settled_input"] == 31 * totals["settled"]
        assert totals["mock_received"] == totals["admitted"]
        assert payload["all_started_ledgers_reconciled"] is True
        assert payload["reported_usage_complete"] is (scenario in ("normal", "route", "cap", "length"))
        if scenario == "normal":
            assert proc.returncode == 0 and payload["state"] == "closed" and counts == {"complete": cells}
            assert payload["report"]["by_arm"]["A"]["verified"] == arms
            assert payload["report"]["by_arm"]["B"]["verified"] == arms
            assert payload["report"]["by_arm"]["C"]["verified"] == arms
            assert payload["report"]["C_delivery"] == {
                "delivered": 3, "not_delivered": arms - 3, "verified_success_delivered": 3,
                "verified_success_not_delivered": arms - 3,
            }
            assert totals["admitted"] == totals["settled"] == normal_requests
            assert totals["reported_output"] == totals["settled_output"] == normal_requests * 11
            assert all(r["task_read_before_final"] for r in records)
            assert all(r["native_skill_catalogued"] is True for r in records if r["arm"] == "C")
            assert all(r["native_skill_catalogued"] is None for r in records if r["arm"] != "C")
            before = {p.relative_to(run): p.read_bytes() for p in run.rglob("*") if p.is_file()}
            again = subprocess.run(args, capture_output=True, text=True, timeout=15)
            assert again.returncode == 3 and "already claimed" in again.stderr
            assert before == {p.relative_to(run): p.read_bytes() for p in run.rglob("*") if p.is_file()}
        elif scenario in ("cap", "length"):
            reason = "request_ceiling" if scenario == "cap" else "output_length"
            assert counts == {"complete": cells - 1, "limited": 1} and proc.returncode == 0
            assert records[1]["reason"] == reason and records[1]["answer"] is None
            assert records[1]["meter"]["admitted"] == records[1]["meter"]["settled"] == 1
            assert records[1]["meter"]["reported_output"] == (11 if scenario == "cap" else 32768)
        else:
            reason = {"quota": "provider_http_429", "timeout": "request_timeout",
                      "identity": "provider_identity", "usage": "request_unsettled",
                      "route": "effective_route"}[scenario]
            assert proc.returncode == 2 and payload["state"] == "stopped" and payload["reason"] == reason, payload
            assert counts == {"complete": 1, "no_score": 1, "unrun": cells - 2}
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
    bad_head[bad_head.index("--expected-head") + 1] = "0" * 40
    p = subprocess.run([*bad_head, "--offline"], capture_output=True, text=True, timeout=15)
    assert p.returncode == 3 and set(scratch.iterdir()) == prior
    return {"mode": "OFFLINE_SYNTHETIC", "trials": claims, "duplicate_replay_rejected": True,
            "live_mode_absent": True, "wrong_head_rejected": True}


def proc_identity(pid):
    try:
        tail = (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
    except (OSError, IndexError):
        return None
    return (tail[0], tail[19])


def descendants(pid):
    found = set()
    pending = [pid]
    while pending:
        item = pending.pop()
        if item in found:
            continue
        found.add(item)
        try:
            children = (Path("/proc") / str(item) / "task" / str(item) / "children").read_text()
            pending.extend(int(child) for child in children.split())
        except OSError:
            pass
    return found


def qualify_outer_watchdog(runtime, head, scratch, continuation=False):
    state = scratch / "watchdog"
    state.mkdir(mode=0o700)
    args = ["timeout", "--signal=INT", "--kill-after=2s", "8s", *NETLESS, sys.executable, "-B",
            str(HERE / "campaign.py"), "--runtime", str(runtime), "--state", str(state),
            "--expected-head", head, "--offline", "--scenario", "outer_hold"]
    if continuation:
        args.append("--continuation")
    with subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        deadline = monotonic() + 10
        witnessed = {}
        held = None
        while proc.poll() is None and monotonic() < deadline:
            for pid in descendants(proc.pid):
                if identity := proc_identity(pid):
                    witnessed[pid] = identity[1]
            for path in state.glob("*/02/requests.jsonl"):
                if b'"event":"http"' in path.read_bytes():
                    held = path
            sleep(0.05)
        proc.communicate(timeout=3)
        assert proc.returncode == 124, proc.returncode
    assert held is not None, "outer timeout must interrupt an actual held stream"
    data = held.read_bytes()
    assert b'"status":200' in data and b'"event":"settled"' not in data
    assert (held.parents[1] / "01/terminal.json").exists()
    assert (held.parents[1] / "binding.json").exists()
    assert not (held.parents[1] / "closeout.json").exists()
    assert len(witnessed) >= 4, "outer runner, worker and sandbox descendants required"
    # The watchdog has returned, but nested namespace teardown can be
    # scheduled just after it. Require all witnessed processes to be gone (or
    # dead/reaping) within a further tightly bounded observation window.
    reaping_deadline = monotonic() + 2
    while True:
        active = []
        for pid, start_time in witnessed.items():
            current = proc_identity(pid)
            if current is not None and current[0] != "Z" and current[1] == start_time:
                active.append(pid)
        if not active or monotonic() >= reaping_deadline:
            break
        sleep(0.05)
    assert not active, f"watchdog descendants still active after bounded cleanup: {active}"
    assert not list(held.parents[1].glob("cell-input-*")), "interrupted input staging survived"


def qualify_hidden_edit(runtime, head, scratch, continuation=False):
    checkout = scratch / "hidden-edits"
    state = scratch / "hidden-state"
    state.mkdir(mode=0o700)
    subprocess.run(["git", "clone", "--quiet", "--no-local", str(HERE.parents[1]), str(checkout)], check=True)
    subprocess.run(["git", "-C", str(checkout), "-c", "advice.detachedHead=false", "checkout", "--detach", head],
                   check=True, capture_output=True)
    parent = Path("experiments/procedural-knowledge")
    p, sums = (parent / "continuation.json", parent / "campaign-freeze.sha256") if continuation else (
        parent / "manifest.json", parent / "freeze.sha256")
    flag = ["--continuation"] if continuation else []
    subprocess.run(["git", "-C", str(checkout), "update-index", "--assume-unchanged", str(p)], check=True)
    subprocess.run(["git", "-C", str(checkout), "update-index", "--skip-worktree", str(sums)], check=True)
    payload = load(checkout / p)
    if continuation:
        payload["maximum_admitted_requests"] = 539
    else:
        payload["provider"]["free_entitlement"] = "unreviewed replacement hidden by the index"
    (checkout / p).write_text(json.dumps(payload) + "\n")
    digest = hashlib.sha256((checkout / p).read_bytes()).hexdigest()
    lines = (checkout / sums).read_text().splitlines()
    (checkout / sums).write_text("\n".join(f"{digest}  {p}" if line.endswith(f"  {p}") else line
                                            for line in lines) + "\n")
    assert not subprocess.check_output(["git", "-C", str(checkout), "status", "--porcelain"])
    subprocess.run(["sha256sum", "-c", "--status", str(sums)], cwd=checkout, check=True)
    proc = subprocess.run([*NETLESS, sys.executable, "-B", str(checkout / parent / "campaign.py"),
                           "--runtime", str(runtime), "--state", str(state), "--expected-head", head,
                           "--offline", *flag], capture_output=True, text=True, timeout=15)
    assert proc.returncode == 3 and "committed blob" in proc.stderr and not list(state.iterdir())

    for item in (p, sums):
        source = subprocess.check_output(["git", "-C", str(checkout), "cat-file", "blob", f"{head}:{item}"])
        (checkout / item).write_bytes(source)
    grader = parent / "grade.py"
    subprocess.run(["git", "-C", str(checkout), "update-index", "--assume-unchanged", str(grader)], check=True)
    (checkout / grader).write_text('raise SystemExit("hidden grader must not execute")\n')
    assert not subprocess.check_output(["git", "-C", str(checkout), "status", "--porcelain"])
    proc = subprocess.run([*NETLESS, sys.executable, "-B", str(checkout / parent / "campaign.py"),
                           "--runtime", str(runtime), "--state", str(state), "--expected-head", head,
                           "--offline", *flag], capture_output=True, text=True, timeout=15)
    assert proc.returncode == 3 and "committed blob" in proc.stderr and "grade.py" in proc.stderr
    assert "hidden grader must not execute" not in proc.stderr and not list(state.iterdir())

    source = subprocess.check_output(["git", "-C", str(checkout), "cat-file", "blob", f"{head}:{grader}"])
    (checkout / grader).write_bytes(source)
    argv = ["git", "-C", str(checkout)]
    original = subprocess.check_output([*argv, "rev-parse", f"{head}:{grader}"], text=True).strip()
    impostor = subprocess.check_output([*argv, "hash-object", "-w", "--stdin"],
                                      input=b'raise SystemExit("Git replacement must not execute")').decode().strip()
    subprocess.run([*argv, "replace", original, impostor], check=True)
    assert subprocess.check_output([*argv, "cat-file", "blob", f"{head}:{grader}"]) != source
    missing_state = scratch / "no-claim-missing-state"
    proc = subprocess.run([*NETLESS, sys.executable, "-B", str(checkout / parent / "campaign.py"),
                           "--runtime", str(runtime), "--state", str(missing_state), "--expected-head", head,
                           "--offline", *flag], capture_output=True, text=True, timeout=15)
    assert proc.returncode == 3 and "no-claim-missing-state" in proc.stderr and "committed blob" not in proc.stderr
    assert "Git replacement must not execute" not in proc.stderr and not missing_state.exists()


def main():
    if {name for _, name in socket.if_nameindex()} != {"lo"}:
        raise SystemExit("qualification parent requires a kernel loopback-only network namespace")
    p = argparse.ArgumentParser()
    p.add_argument("--continuation", action="store_true")
    p.add_argument("--runtime", type=Path, required=True)
    p.add_argument("--expected-head", required=True)
    a = p.parse_args()
    os.umask(0o077)
    with TemporaryDirectory(prefix="pi32-campaign-qualification.") as tmp:
        scratch = Path(tmp).resolve()
        result = exercise(a.runtime, a.expected_head, scratch, a.continuation)
        qualify_outer_watchdog(a.runtime, a.expected_head, scratch, a.continuation)
        qualify_hidden_edit(a.runtime, a.expected_head, scratch, a.continuation)
    assert not Path(tmp).exists(), "qualification scratch state not cleaned"
    print(json.dumps({**result, "cleanup": True, "outer_watchdog_held_stream": True,
                      "hidden_source_edit_rejected": True, "git_replacement_ignored": True}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
