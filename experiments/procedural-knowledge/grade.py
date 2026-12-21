"""Offline, independent-of-harness reference and paired scoring for #32."""
import itertools
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARMS = "ABC"


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate key")
        obj[key] = value
    return obj


def load_json(path):
    return json.loads(path.read_text(), object_pairs_hook=unique_object)


def derive(case):
    """Implement the stated engineering policy, not the model procedure."""
    evidence = {}
    failed_decisive = False
    all_pass = True
    ids = [r["id"] for r in case["records"]]
    assert len(set(ids)) == len(ids) and all(x.isascii() for x in ids)
    for name, gate in case["gates"].items():
        eligible = [
            r for r in case["records"]
            if r["gate"] == name and r["target"] == case["target"]
            and r["context"] == case["context"] and r["issuer"] == gate["issuer"]
            and r["observed"] >= case["minimum"]
        ]
        winner = min(eligible, key=lambda r: (-r["observed"], r["id"]), default=None)
        evidence[name] = winner["id"] if winner else None
        failed_decisive |= gate["decisive"] and bool(winner and winner["state"] == "FAIL")
        all_pass &= bool(winner and winner["state"] == "PASS")
    return {"decision": "stop" if failed_decisive else "proceed" if all_pass else "hold",
            "evidence": evidence}


def correct(text, expected):
    if not isinstance(text, str):
        return False
    try:
        value = json.loads(text, object_pairs_hook=unique_object)
    except ValueError:
        return False
    return value == expected


def grade(records, order, oracle):
    """Requires all reserved identities, including unrun; never invent a score."""
    if [(r["task"], r["arm"]) for r in records] != order:
        raise ValueError("wrong receipt identities or order")
    rows = {}
    metrics = ("input", "output", "active_ms", "tools")
    statuses = {"complete", "limited", "no_score", "unrun"}
    for r in records:
        status = r["status"]
        if status not in statuses:
            raise ValueError("invalid terminal status")
        if status == "complete":
            if not isinstance(r.get("answer"), str):
                raise ValueError("missing answer for a complete attempt")
            scored = correct(r["answer"], oracle[r["task"]])
        else:
            if not isinstance(r.get("reason"), str) or not r["reason"].strip() or r.get("answer") is not None:
                raise ValueError("invalid non-completion")
            scored = None
        for m in metrics:
            n = r.get(m)
            if n is not None and (type(n) is not int or n < 0):
                raise ValueError("invalid usage")
            if status == "unrun" and n is not None:
                raise ValueError("usage for unrun cell")
        rows[r["task"], r["arm"]] = (r, scored)
    by_arm = {}
    for arm in ARMS:
        rs = [(r, scored) for (_, a), (r, scored) in rows.items() if a == arm]
        denominator = sum(scored is not None for _, scored in rs)
        verified = sum(scored is True for _, scored in rs)
        stats = dict(Counter(r["status"] for r, _ in rs))
        sums = {m: sum(r[m] for r, _ in rs if r.get(m) is not None) for m in metrics}
        known = {m: sum(r.get(m) is not None for r, _ in rs) for m in metrics}
        efficiency = None
        if verified and all(known[m] == len(rs) for m in metrics):
            efficiency = {"tokens": (sums["input"] + sums["output"]) / verified,
                          "active_ms": sums["active_ms"] / verified}
        by_arm[arm] = {"assigned": len(rs), "verified": verified, "gradeable": denominator,
                       "status": stats, "known_metric_sums": sums, "known_metric_counts": known,
                       "per_verified_success": efficiency}
    comparisons = {}
    for new, old in ("BA", "CA", "CB"):
        pairs = Counter()
        outcomes = {}
        for task in oracle:
            a, b = rows[task, new][1], rows[task, old][1]
            outcomes[task] = [a, b]
            pair = ("incomplete" if None in (a, b) else "both" if a and b else
                    "new_only" if a else "old_only" if b else "neither")
            pairs[pair] += 1
        complete = len(oracle) - pairs["incomplete"]
        delta = pairs["new_only"] - pairs["old_only"]
        comparisons[new + "-" + old] = {
            "pairs": dict(pairs), "by_task": outcomes, "paired_complete_delta": delta / complete if complete else None,
            "assignment_yield_delta": (by_arm[new]["verified"] - by_arm[old]["verified"]) / len(oracle),
        }
    return {"by_arm": by_arm, "contrasts": comparisons}


def setup():
    manifest = load_json(ROOT / "manifest.json")
    fixtures = load_json(ROOT / "fixtures.json")
    oracle = load_json(ROOT / "oracle.json")
    ids = [task["id"] for task in fixtures]
    assert len(ids) == len(set(ids)) == 8
    assert {task["id"]: derive(task) for task in fixtures} == oracle
    schedules = manifest["arm_per_task_order"]
    assert list(schedules) == ids
    assert set(schedules.values()) == {"".join(a) for a in itertools.permutations(ARMS)}
    for arm in ARMS:
        assert sorted(sum(seq[i] == arm for seq in schedules.values()) for i in range(3)) == [2, 3, 3]
    order = [(case, arm) for case, seq in schedules.items() for arm in seq]
    assert len(order) == len(set(order)) == 24
    return order, oracle


def self_test(order, oracle):
    records = [dict(task=k, arm=a, status="complete", answer=json.dumps(oracle[k]),
                    input=100, output=30, active_ms=90, tools=1) for k, a in order]
    report = grade(records, order, oracle)
    assert report["contrasts"]["C-B"]["pairs"] == {"both": 8}
    assert report["by_arm"]["C"]["per_verified_success"] == {"tokens": 130, "active_ms": 90}
    assert not correct('{"decision":"hold","decision":"proceed"}', oracle[order[0][0]])
    for i, (status, reason) in enumerate([("limited", "timeout"), ("no_score", "unknown usage"),
                                           ("unrun", "previous fault"), ("complete", None)]):
        row = records[i]
        if status == "complete":
            row["answer"] = '{}'
        else:
            row.update(status=status, reason=reason, answer=None)
            if status == "unrun":
                row.update(input=None, output=None, active_ms=None, tools=None)
    report = grade(records, order, oracle)
    assert sum(x["gradeable"] for x in report["by_arm"].values()) == 21
    assert sum(x["verified"] for x in report["by_arm"].values()) == 20
    assert report["by_arm"][records[2]["arm"]]["per_verified_success"] is None
    try:
        grade(records[1:] + records[:1], order, oracle)
    except ValueError:
        pass
    else:
        raise AssertionError("order control failed")
    print("PASS: 8 reference outcomes, 24 balanced cells, exact schema and terminal/missingness controls")


if __name__ == "__main__":
    run_order, answers = setup()
    if sys.argv[1:] == ["--self-test"]:
        self_test(run_order, answers)
    elif len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        print(json.dumps(grade(load_json(Path(sys.argv[1])), run_order, answers), indent=2))
    else:
        sys.exit("usage: python3 grade.py --self-test | PRIVATE_RECEIPTS.json")
