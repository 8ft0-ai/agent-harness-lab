"""Offline, independent-of-harness reference and paired scoring for #32."""
import itertools
import json
from math import comb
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


def parse_answer(text):
    if not isinstance(text, str):
        return None
    try:
        return json.loads(text, object_pairs_hook=unique_object)
    except ValueError:
        return None


def correct(text, expected):
    return parse_answer(text) == expected


def anchored_evidence(text, case):
    """Observable record references, not selection correctness or private reasoning."""
    parsed = parse_answer(text)
    if not isinstance(parsed, dict) or set(parsed) != {"decision", "evidence"}:
        return False
    if parsed["decision"] not in ("hold", "proceed", "stop"):
        return False
    evidence = parsed["evidence"]
    if not isinstance(evidence, dict) or set(evidence) != set(case["gates"]):
        return False
    return all(value is None or any(r["id"] == value and r["gate"] == gate for r in case["records"])
               for gate, value in evidence.items())


def binomial_cdf(k, n, p):
    return sum(comb(n, j) * p**j * (1 - p)**(n - j) for j in range(k + 1))


def invert_cdf(k, n, target):
    lo, hi = 0.0, 1.0
    for _ in range(64):
        mid = (lo + hi) / 2
        if binomial_cdf(k, n, mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def discordance_uncertainty(new_only, old_only):
    """Exact sign test and conditional Clopper–Pearson interval; descriptive, no population claim."""
    n = new_only + old_only
    if not n:
        return {"discordant": 0, "exact_two_sided_sign_p": None,
                "conditional_new_win_fraction_95pct": None}
    p = min(1.0, 2 * binomial_cdf(min(new_only, old_only), n, 0.5))
    lo = 0.0 if not new_only else invert_cdf(new_only - 1, n, 0.975)
    hi = 1.0 if not old_only else invert_cdf(new_only, n, 0.025)
    return {"discordant": n, "exact_two_sided_sign_p": p,
            "conditional_new_win_fraction_95pct": [lo, hi]}


def grade(records, order, oracle, fixtures):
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
        read = r.get("task_read_before_final")
        if read is not None and type(read) is not bool:
            raise ValueError("invalid task read evidence")
        if status != "complete" and read is not None:
            raise ValueError("task read before final requires completed final turn")
        delivery = r.get("native_skill_body_delivered")
        if delivery is not None and (type(delivery) is not bool or r["arm"] != "C" or status == "unrun"):
            raise ValueError("invalid native delivery evidence")
        for m in metrics:
            n = r.get(m)
            if n is not None and (type(n) is not int or n < 0):
                raise ValueError("invalid usage")
            if status == "unrun" and n is not None:
                raise ValueError("usage for unrun cell")
        anchors = anchored_evidence(r["answer"], fixtures[r["task"]]) if read is True else None
        rows[r["task"], r["arm"]] = (r, scored, anchors)
    by_arm = {}
    for arm in ARMS:
        rs = [(r, scored) for (_, a), (r, scored, _) in rows.items() if a == arm]
        observations = [
            (r.get("task_read_before_final"), anchors) for (_, a), (r, _, anchors) in rows.items() if a == arm
        ]
        observation_counts = {
            "task_read_confirmed": sum(read is True for read, _ in observations),
            "no_task_read_confirmed": sum(read is False for read, _ in observations),
            "task_read_unknown_or_not_applicable": sum(read is None for read, _ in observations),
            "anchored_evidence": sum(anchors is True for _, anchors in observations),
            "anchored_evidence_failed": sum(anchors is False for _, anchors in observations),
            "anchored_evidence_unknown_or_not_applicable": sum(anchors is None for _, anchors in observations),
        }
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
                       "per_verified_success": efficiency, "process_proxy": observation_counts}
    c_delivery = Counter()
    for task in oracle:
        c, success, _ = rows[task, "C"]
        if c["status"] == "unrun":
            c_delivery["unrun"] += 1
            continue
        receipt = c.get("native_skill_body_delivered")
        category = "delivered" if receipt is True else "not_delivered" if receipt is False else "unknown"
        c_delivery[category] += 1
        if success is True:
            c_delivery["verified_success_" + category] += 1
            if rows[task, "B"][1] is False:
                c_delivery["c_only_win_" + category] += 1
    comparisons = {}
    for new, old in ("BA", "CA", "CB"):
        pairs = Counter()
        outcomes = {}
        lower = upper = 0
        for task in oracle:
            a, b = rows[task, new][1], rows[task, old][1]
            outcomes[task] = [a, b]
            lower += (0 if a is None else int(a)) - (1 if b is None else int(b))
            upper += (1 if a is None else int(a)) - (0 if b is None else int(b))
            pair = ("incomplete" if None in (a, b) else "both" if a and b else
                    "new_only" if a else "old_only" if b else "neither")
            pairs[pair] += 1
        complete = len(oracle) - pairs["incomplete"]
        delta = pairs["new_only"] - pairs["old_only"]
        comparisons[new + "-" + old] = {
            "pairs": dict(pairs), "by_task": outcomes, "paired_complete_delta": delta / complete if complete else None,
            "assignment_yield_delta": (by_arm[new]["verified"] - by_arm[old]["verified"]) / len(oracle),
            "worst_case_assigned_delta": [lower / len(oracle), upper / len(oracle)],
            "discordance_uncertainty": discordance_uncertainty(pairs["new_only"], pairs["old_only"]),
        }
    return {"by_arm": by_arm, "contrasts": comparisons, "C_delivery": dict(c_delivery)}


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
    return order, oracle, {task["id"]: task for task in fixtures}


def self_test(order, oracle, fixtures):
    records = [dict(task=k, arm=a, status="complete", answer=json.dumps(oracle[k]),
                    input=100, output=30, active_ms=90, tools=1, task_read_before_final=True)
               for k, a in order]
    report = grade(records, order, oracle, fixtures)
    c_b = report["contrasts"]["C-B"]
    assert c_b["pairs"] == {"both": 8}
    assert c_b["worst_case_assigned_delta"] == [0, 0]
    assert c_b["discordance_uncertainty"]["exact_two_sided_sign_p"] is None
    assert c_b["discordance_uncertainty"]["conditional_new_win_fraction_95pct"] is None
    assert discordance_uncertainty(2, 0)["exact_two_sided_sign_p"] == 0.5
    low, high = discordance_uncertainty(2, 0)["conditional_new_win_fraction_95pct"]
    assert abs(low - 0.025**0.5) < 1e-13 and high == 1
    low, high = discordance_uncertainty(0, 2)["conditional_new_win_fraction_95pct"]
    assert low == 0 and abs(high - (1 - 0.025**0.5)) < 1e-13
    assert discordance_uncertainty(2, 2)["exact_two_sided_sign_p"] == 1
    sample = records[0]
    case = fixtures[sample["task"]]
    changed = parse_answer(sample["answer"])
    gate = next(iter(changed["evidence"]))
    changed["evidence"][gate] = next(r["id"] for r in case["records"]
                                     if r["gate"] == gate and r["id"] != changed["evidence"][gate])
    assert anchored_evidence(json.dumps(changed), case) and changed != oracle[case["id"]]
    changed["evidence"][gate] = "not-a-record"
    assert not anchored_evidence(json.dumps(changed), case)
    assert report["by_arm"]["C"]["per_verified_success"] == {"tokens": 130, "active_ms": 90}
    assert not correct('{"decision":"hold","decision":"proceed"}', oracle[order[0][0]])
    for i, (status, reason) in enumerate([("limited", "timeout"), ("no_score", "unknown usage"),
                                           ("unrun", "previous fault"), ("complete", None)]):
        row = records[i]
        if status == "complete":
            row["answer"] = '{}'
        else:
            row.update(status=status, reason=reason, answer=None, task_read_before_final=None)
            if status == "unrun":
                row.update(input=None, output=None, active_ms=None, tools=None)
    records[4]["task_read_before_final"] = False
    records[4]["native_skill_body_delivered"] = False
    for row in records[5:]:
        if row["arm"] == "C":
            row["native_skill_body_delivered"] = True
    report = grade(records, order, oracle, fixtures)
    assert report["contrasts"]["C-B"]["worst_case_assigned_delta"] == [0, 0.25]
    assert report["C_delivery"]["c_only_win_not_delivered"] == 1
    assert report["C_delivery"]["verified_success_delivered"] == 6
    assert report["C_delivery"]["unrun"] == 1
    proxies = [by_arm["process_proxy"] for by_arm in report["by_arm"].values()]
    assert sum(x["anchored_evidence"] for x in proxies) == 19
    assert sum(x["anchored_evidence_failed"] for x in proxies) == 1
    assert sum(x["no_task_read_confirmed"] for x in proxies) == 1
    assert sum(x["task_read_unknown_or_not_applicable"] for x in proxies) == 3
    assert sum(x["gradeable"] for x in report["by_arm"].values()) == 21
    assert sum(x["verified"] for x in report["by_arm"].values()) == 20
    assert report["by_arm"][records[2]["arm"]]["per_verified_success"] is None
    try:
        grade(records[1:] + records[:1], order, oracle, fixtures)
    except ValueError:
        pass
    else:
        raise AssertionError("order control failed")
    print("PASS: 8 reference outcomes, 24 balanced cells, resource, terminal, uncertainty, and process-proxy controls")


if __name__ == "__main__":
    run_order, answers, frozen_tasks = setup()
    if sys.argv[1:] == ["--self-test"]:
        self_test(run_order, answers, frozen_tasks)
    elif len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        print(json.dumps(grade(load_json(Path(sys.argv[1])), run_order, answers, frozen_tasks), indent=2))
    else:
        sys.exit("usage: python3 grade.py --self-test | PRIVATE_RECEIPTS.json")
