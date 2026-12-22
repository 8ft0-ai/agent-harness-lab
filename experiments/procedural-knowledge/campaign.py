"""Source-bound Pi launcher with a separate exact live approval gate."""
import argparse
import hashlib
import json
import os
import shutil
import socket
import stat
import subprocess
from collections import defaultdict
from contextlib import nullcontext
from pathlib import Path
from time import monotonic
from types import ModuleType

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MODE = "OFFLINE_SYNTHETIC"
ORIGINAL_CAMPAIGN = "agent-harness-lab-32-pi-procedural-knowledge-live-v1"
CONTINUATION_CAMPAIGN = "agent-harness-lab-32-pi-procedural-knowledge-live-v2-six-untouched"
PRIOR_CLOSEOUT_SHA = "ea229dec6ea6b55356fb1c03d7732d7614ac4451cf803546df2d3dd1dc16d6f1"
EXCLUDED_TASKS = ("catalog-rollout", "restore-audit")
LOCK = "086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f"
PACKAGE = "d7b94e17527d6231d819e1aa7b0ec6a4663fad62bf092466567477444f4a2cff"
SCENARIOS = ("normal", "quota", "timeout", "usage", "identity", "route", "cap", "length", "outer_hold", "redirect", "truncated", "charge", "reflect_raw", "reflect_escaped", "reflect_split")
SOURCE_PATHS = (
    "README.md", "CAMPAIGN.md", "SKILL.md", "prompt.txt", "fixtures.json", "oracle.json",
    "manifest.json", "grade.py", "qualify.mjs", "qualify.sh", "freeze.sha256", "campaign-freeze.sha256",
    "campaign.py", "campaign-cell.mjs", "campaign-check.py", "NVIDIA.md",
    "nvidia_relay.py", "nvidia_relay_mock.py", "nvidia-check.py", "nvidia-parity-check.py", "NVIDIA-INCIDENT.md", "nvidia-offline-incident.json",
    "continuation.json", "CONTINUATION.md",
)
GOVERNING_PATHS = ("AGENTS.md", "SECURITY.md", "harnesses/pi/npm/package.json", "harnesses/pi/npm/package-lock.json")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return digest(path.read_bytes())


def canonical(obj):
    return (json.dumps(obj, separators=(",", ":"), sort_keys=True) + "\n").encode()


def git_bytes(*args):
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    return subprocess.check_output(["git", "-C", str(REPO), *args], env=env)


def git(*args):
    return git_bytes(*args).decode().strip()


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save(path, obj):
    with path.open("xb") as f:
        f.write(canonical(obj))
        f.flush()
        os.fsync(f.fileno())
    sync_directory(path.parent)


def private_state(path):
    path = path.absolute()
    s = path.lstat()
    if path.resolve() != path or not stat.S_ISDIR(s.st_mode) or s.st_uid != os.getuid() or s.st_mode & 0o077:
        raise ValueError("state must be an owner-only physical directory")
    return path


def live_claim_key(continuation=False):
    campaign = CONTINUATION_CAMPAIGN if continuation else ORIGINAL_CAMPAIGN
    return digest(canonical({"campaign": campaign}))


def claim(state, binding):
    key = (digest(canonical(binding)) if binding["mode"] != "LIVE"
           else live_claim_key(binding.get("continuation") is True))
    run = state / key
    try:
        run.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError("one-shot binding already claimed; no replay") from None
    sync_directory(state)
    save(run / "binding.json", binding)
    return run


def verify_prior_campaign(state, prior_sha=PRIOR_CLOSEOUT_SHA):
    """Check the previous immutable claim by exact digest, never reopen or modify it."""
    old = private_state(state / live_claim_key())
    raw = relay.owner_bytes(old / "closeout.json", 256 * 1024)
    if digest(raw) != prior_sha:
        raise ValueError("original campaign closeout does not match the frozen continuation")
    binding = json.loads(relay.owner_bytes(old / "binding.json", 8192), object_pairs_hook=grade.unique_object)
    if binding.get("mode") != "LIVE" or binding.get("planned_cells") != 24:
        raise ValueError("original campaign binding not verified")


def select_continuation(manifest, order, oracle, fixtures):
    """Keep original relative order exactly and grade only the six untouched tasks."""
    follow = grade.load_json(HERE / "continuation.json")
    expected_order = [(task, arm) for task, arm in order if task not in EXCLUDED_TASKS]
    if (follow["kind"] != CONTINUATION_CAMPAIGN or follow["prior_closeout_sha256"] != PRIOR_CLOSEOUT_SHA
            or follow["status"] != "HOLD_NOT_AUTHORISED" or follow["excluded_tasks"] != list(EXCLUDED_TASKS)
            or follow["original_manifest_sha256"] != sha(HERE / "manifest.json")
            or [(task, arm) for task, seq in follow["arm_per_task_order"].items() for arm in seq] != expected_order
            or len(expected_order) != 18):
        raise ValueError("unexpected continuation selection or order")
    policy = dict(manifest["breaker_plan"])
    expected_cap = len(expected_order) * policy["per_session_requests"]
    if (follow["maximum_admitted_requests"] != expected_cap or
            follow["maximum_reserved_output_tokens"] != expected_cap * policy["per_request_output_tokens"]):
        raise ValueError("unexpected continuation budget")
    # Scale only the campaign-wide envelopes; retain the full final-cell
    # window and outer backstop margin.
    timing = {key: follow[key] for key in ("no_new_cell_after_ms", "including_final_cell_backstop_ms",
                                           "supervisor_backstop_ms")}
    if timing != {"no_new_cell_after_ms": 13500000, "including_final_cell_backstop_ms": 15300000,
                  "supervisor_backstop_ms": 16800000}:
        raise ValueError("unexpected continuation timing bound")
    policy.update(maximum_admitted_requests=follow["maximum_admitted_requests"],
                  maximum_reserved_output_tokens=follow["maximum_reserved_output_tokens"], **timing)
    manifest = dict(manifest, breaker_plan=policy)
    return manifest, expected_order, {k: v for k, v in oracle.items() if k not in EXCLUDED_TASKS}, {
        k: v for k, v in fixtures.items() if k not in EXCLUDED_TASKS}


def source_bound(head, continuation=False):
    if len(head) != 40 or git("rev-parse", "HEAD") != head or git("status", "--porcelain"):
        raise ValueError("use a clean checkout of the exact authorised test head")
    # git status alone omits entries tagged assume-unchanged or skip-worktree.
    # Check actual execution/governance bytes against the named immutable commit
    # before consuming a worktree manifest or claiming a launch.
    paths = [HERE / n for n in SOURCE_PATHS] + [REPO / n for n in GOVERNING_PATHS]
    modules = {}
    for p in paths:
        relative = p.relative_to(REPO).as_posix()
        blob = git_bytes("cat-file", "blob", f"{head}:{relative}")
        if p.resolve() != p or not p.is_file() or p.read_bytes() != blob:
            raise ValueError(f"worktree bytes differ from committed blob: {relative}")
        if p.parent == HERE and p.name in ("grade.py", "nvidia_relay.py", "nvidia_relay_mock.py"):
            modules[p.name] = blob
    for name in ("freeze.sha256", "campaign-freeze.sha256"):
        subprocess.run(["sha256sum", "--check", "--status", str(HERE / name)], cwd=REPO, check=True)
    if set(modules) != {"grade.py", "nvidia_relay.py", "nvidia_relay_mock.py"}:
        raise ValueError("missing committed launcher modules")
    bound = ["freeze.sha256", "campaign-freeze.sha256", "manifest.json"]
    if continuation:
        bound.append("continuation.json")
    return {name: sha(HERE / name) for name in bound}, modules


def runtime_path(raw):
    runtime = raw.resolve(strict=True)
    if sha(runtime / "package.json") != PACKAGE or sha(runtime / "package-lock.json") != LOCK:
        raise ValueError("Pi dependency archive manifests differ")
    cli = Path(shutil.which("node")).resolve()
    if subprocess.check_output([cli, "--version"], text=True).strip() != "v24.24.0":
        raise ValueError("unexpected Node runtime")
    if grade.load_json(runtime / "node_modules/@earendil-works/pi-coding-agent/package.json")["version"] != "1.8.0":
        raise ValueError("unexpected Pi runtime")
    return runtime, cli


def receipt_rows(path):
    if not path.exists():
        return [], False
    rows = []
    corrupt = False
    for line in path.read_bytes().splitlines(keepends=True):
        try:
            if not line.endswith(b"\n"):
                raise ValueError("partial journal line")
            row = json.loads(line, object_pairs_hook=grade.unique_object)
            if row["seq"] != len(rows) + 1:
                raise ValueError("journal sequence")
            rows.append(row)
        except (KeyError, ValueError, TypeError):
            corrupt = True
            break  # retain the durable verified prefix, never invent the suffix
    return rows, corrupt


def reconcile(rows, breaker):
    """Reconcile trusted durable admissions, provider-reported and settled usage."""
    by_kind = defaultdict(dict)
    bad = False
    for row in rows:
        event = row["event"]
        if event not in ("admitted", "mock_received", "relay_received", "http", "usage", "settled"):
            if event not in ("start", "stop", "tool", "cleanup"):
                bad = True
            continue
        n = row.get("request")
        if type(n) is not int or n < 1 or n in by_kind[event]:
            bad = True
            continue
        if event != "admitted" and n not in by_kind["admitted"]:
            bad = True
        by_kind[event][n] = row
    admissions = by_kind["admitted"]
    physical = by_kind["mock_received"] | by_kind["relay_received"]
    usage = by_kind["usage"]
    settled = by_kind["settled"]
    reservation = breaker["per_request_output_tokens"]
    bad |= list(admissions) != list(range(1, len(admissions) + 1))
    bad |= len(admissions) > breaker["per_session_requests"]
    bad |= any(r["reserved"] != reservation or not 0 < r["bytes"] <= breaker["per_request_body_bytes"]
               for r in admissions.values())
    ids = {r["responseId"] for r in usage.values()}
    bad |= len(ids) != len(usage)
    bad |= any(n not in physical or by_kind["http"].get(n, {}).get("status") != 200
               or not 0 <= r["input"] or not 0 <= r["output"] <= reservation for n, r in usage.items())
    bad |= any(n not in usage or r["responseId"] != usage[n]["responseId"] for n, r in settled.items())
    tools = sum(x["event"] == "tool" for x in rows)
    cleanup = len(rows) > 0 and rows[-1]["event"] == "cleanup" and rows[-1].get("ok") is True
    return ({
        "admitted": len(admissions), "mock_received": len(by_kind["mock_received"]),
        "local_received": len(physical), "reported": len(usage),
        "settled": len(settled), "unsettled": len(admissions) - len(settled),
        "unknown_usage": len(admissions) - len(usage),
        "reserved_output": sum(x["reserved"] for x in admissions.values()),
        "reported_input": sum(x["input"] for x in usage.values()),
        "reported_output": sum(x["output"] for x in usage.values()),
        "settled_input": sum(usage[n]["input"] for n in settled if n in usage),
        "settled_output": sum(usage[n]["output"] for n in settled if n in usage),
        "tools": tools, "cleanup": cleanup, "inconsistent": bool(bad),
    }, ids)


def execute_cell(run, idx, task, arm, fault, rt, node, manifest, outer_timeout, mode, relay_key, factory):
    cell = run / f"{idx:02d}"
    cell.mkdir(mode=0o700)
    sync_directory(run)
    policy = manifest["breaker_plan"]
    task_bytes = canonical(task)
    parent_relay = nullcontext(None)
    if mode == MODE and (relay_key is not None or factory is not None):
        raise ValueError("offline direct transport cannot open a host relay")
    if mode == "RELAY_SYNTHETIC" and (relay_key != relay.MOCK_KEY or not callable(factory)
                                          or factory is relay.https_factory):
        raise ValueError("relay qualification requires explicitly injected synthetic transport")
    if mode == "LIVE" and (not relay_key or relay_key == relay.MOCK_KEY or factory is not relay.https_factory):
        raise ValueError("live transport must be explicitly authorised and pinned")
    host_cell = run / "host-relay" / f"{idx:02d}"
    if relay_key is not None:
        host_cell.parent.mkdir(mode=0o700, exist_ok=True)
        host_cell.mkdir(mode=0o700)
        sync_directory(run)
        sync_directory(host_cell.parent)
        relay_policy = dict(policy)
        if fault == "timeout":
            relay_policy["per_request_timeout_ms"] = 1200
        parent_relay = relay.Relay(cell, host_cell, relay_policy, relay_key, factory=factory)
    with parent_relay as transport:
        prompt = (HERE / "prompt.txt").read_bytes()
        skill = (HERE / "SKILL.md").read_bytes()
        first, _, body = skill.split(b"---\n", 2)
        if first or not body:
            raise ValueError("unexpected skill format")
        rendered = prompt + b"\n" + body if arm == "B" else prompt
        packet = canonical({
            "config": {"arm": arm, "index": idx, "task": task["id"], "fault": fault,
                       "relay": transport is not None, "breaker": policy,
                       "task_sha256": digest(task_bytes), "prompt_sha256": digest(rendered),
                       "skill_sha256": digest(skill) if arm == "C" else None},
            "task": task_bytes.decode(), "prompt": rendered.decode(),
            "skill": skill.decode() if arm == "C" else None,
        })
        if len(packet) > 256 * 1024:
            raise ValueError("sandbox input packet exceeds its public-fixture bound")
        cmd = [
            "bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
            "--setenv", "HOME", "/tmp/home", "--setenv", "XDG_CONFIG_HOME", "/tmp/home/.config",
            "--setenv", "PI_CODING_AGENT_DIR", "/tmp/home/.pi/agent",
            "--ro-bind", "/usr/lib", "/usr/lib", "--symlink", "usr/lib", "/lib",
            "--ro-bind", "/usr/lib64", "/usr/lib64", "--symlink", "usr/lib64", "/lib64",
            "--ro-bind", str(node), "/node", "--dev", "/dev", "--proc", "/proc",
            "--tmpfs", "/tmp", "--dir", "/tmp/home",
            "--ro-bind", str(rt / "node_modules"), "/probe/node_modules",
            "--ro-bind", str(HERE / "campaign-cell.mjs"), "/probe/campaign-cell.mjs",
            "--bind", str(cell), "/evidence",
            *(["--ro-bind", str(transport.socket_path.parent), "/relay"] if transport else []),
            "--chdir", "/tmp", "/node", "/probe/campaign-cell.mjs", "--offline-cell",
        ]
        process_fault = None
        try:
            proc = subprocess.run(cmd, input=packet, capture_output=True, timeout=outer_timeout, check=True)
            result = json.loads(proc.stdout, object_pairs_hook=grade.unique_object)
        except subprocess.TimeoutExpired:
            process_fault, result = "supervisor_timeout", {}
        except (subprocess.CalledProcessError, ValueError):
            process_fault, result = "sandbox_or_protocol", {}
    journal, corrupt = receipt_rows(cell / "requests.jsonl")
    meter, ids = reconcile(journal, policy)
    meter["ledger_complete"] = not corrupt and not meter["inconsistent"] and meter["cleanup"]
    if relay_key is not None:
        ledger_path = host_cell / "relay.jsonl"
        try:
            egress = [json.loads(line, object_pairs_hook=grade.unique_object)
                      for line in ledger_path.read_bytes().splitlines()] if ledger_path.exists() else []
            admitted = {r["request"]: r["requestSha256"] for r in journal if r["event"] == "admitted"}
            opened = {r["request"]: r["body_sha256"] for r in egress if r["event"] == "opened"}
            egress_bad = (len(opened) != sum(r["event"] == "opened" for r in egress)
                          or any(admitted.get(n) != h for n, h in opened.items())
                          or any(r["request"] not in opened for r in egress if r["event"] in ("http", "eof")))
            settled = {r["request"] for r in journal if r["event"] == "settled"}
            returned = {r["request"] for r in egress if r["event"] == "eof"}
            egress_bad |= not settled <= returned
            meter["egress_opened"] = len(opened)
            meter["egress_eof"] = len(returned)
            meter["egress_errors"] = sum(r["event"] == "relay_error" for r in egress)
            meter["egress_timeouts"] = sum(r.get("reason") == "timeout" for r in egress)
            meter["egress_blocked"] = sum(r.get("reason") == "blocked_response" for r in egress)
            meter["ledger_complete"] &= not egress_bad
            meter["inconsistent"] |= egress_bad
        except (OSError, KeyError, ValueError, TypeError):
            meter["ledger_complete"] = False
            meter["inconsistent"] = True
    starts = [r for r in journal if r["event"] == "start"]
    valid_start = len(starts) == 1 and starts[0]["arm"] == arm and starts[0]["task"] == task["id"] \
        and starts[0]["index"] == idx and starts[0]["session"] == result.get("session") \
        and starts[0]["taskSha256"] == digest(task_bytes) and starts[0]["promptSha256"] == digest(rendered) \
        and starts[0]["skillSha256"] == (digest(skill) if arm == "C" else None)
    status = result.get("status")
    if status == "no_score" and meter.get("egress_timeouts"):
        result["reason"] = "relay_timeout"
    if status == "no_score" and meter.get("egress_blocked"):
        result["reason"] = "relay_blocked_response"
    if process_fault:
        status, result = "no_score", {"reason": process_fault}
    elif corrupt or meter["inconsistent"] or not meter["cleanup"] or not valid_start \
            or status not in ("complete", "limited", "no_score") \
            or (status != "no_score" and (meter["unsettled"] or meter["admitted"] != meter["local_received"]
                                          or (relay_key is not None and meter["settled"] != meter["egress_eof"]))):
        status, result = "no_score", {"reason": "inconsistent_or_incomplete_journal"}
    known = status != "no_score" and not meter["unsettled"]
    out = {
        "task": task["id"], "arm": arm, "status": status, "reason": result.get("reason"),
        "answer": result.get("answer"), "input": meter["reported_input"] if known else None,
        "output": meter["reported_output"] if known else None,
        "active_ms": result.get("active_ms"), "tools": meter["tools"] if journal else None,
        "task_read_before_final": result.get("task_read_before_final"),
        "native_skill_body_delivered": result.get("native_skill_body_delivered"),
        "native_skill_catalogued": result.get("native_skill_catalogued"),
        "native_skill_invocations": result.get("native_skill_invocations"),
        "session": result.get("session"), "meter": meter,
    }
    return cell, out, ids


def checked_module(name, sources):
    m = ModuleType("campaign_" + name)
    m.__file__ = str(HERE / name)
    exec(compile(sources[name], m.__file__, "exec"), m.__dict__)
    return m


def execute(args):
    global grade, relay
    bind_hashes, sources = source_bound(args.expected_head, args.continuation)
    grade = checked_module("grade.py", sources)
    relay = checked_module("nvidia_relay.py", sources)
    mode = "LIVE" if args.nvidia_live else "RELAY_SYNTHETIC" if args.offline_relay else MODE
    if mode == "LIVE" and (args.approval is None or args.scenario != "normal"):
        raise ValueError("exact separate live approval required; no alternate scenarios")
    if mode == "LIVE" and not args.continuation:
        raise ValueError("original live campaign permanently retired; continuation only")
    if mode != "LIVE" and args.approval is not None:
        raise ValueError("live approval cannot be supplied to an offline mode")
    if mode == MODE and args.scenario in ("redirect", "truncated", "charge", "reflect_raw", "reflect_escaped", "reflect_split"):
        raise ValueError("fault is supported by offline-relay only")
    if mode == "RELAY_SYNTHETIC" and args.scenario in ("outer_hold", "length", "cap"):
        raise ValueError("fault is supported by the original offline mock only")
    runtime, node = runtime_path(args.runtime)
    manifest = grade.load_json(HERE / "manifest.json")
    if manifest["status"] != "HOLD_NOT_AUTHORISED" or manifest["provider"]["expenditure_aud"] != 0 \
            or manifest["provider"]["paid_fallback"] or manifest["provider"]["route"] \
            != "https://integrate.api.nvidia.com/v1/chat/completions" \
            or manifest["provider"]["model"] != "nvidia/nemotron-3.5-lightning-30b-a3b":
        raise ValueError("unexpected prospective experiment identity")
    state = private_state(args.state)
    order, oracle, fixtures = grade.setup()
    if args.continuation:
        manifest, order, oracle, fixtures = select_continuation(manifest, order, oracle, fixtures)
    binding = dict(mode=mode, candidate=args.expected_head, sources=bind_hashes,
                   scenario=args.scenario, dependency_lock=LOCK, planned_cells=len(order))
    if args.continuation:
        binding.update(continuation=True, prior_closeout_sha256=PRIOR_CLOSEOUT_SHA)
    credential = None
    synthetic_factory = None
    if mode == "LIVE":
        if socket.gethostname() != "nexus" or {name for _, name in socket.if_nameindex()} == {"lo"}:
            raise ValueError("live launch requires the exact Nexus host outside offline qualification")
        home = relay.owner_home()
        if state != home / ".local" / "state" / "agent-harness-lab" / "pi32-live" \
                or args.approval.absolute() != state / "approval-continuation.json":
            raise ValueError("live uses the fixed private owner state and approval path")
        verify_prior_campaign(state)
        binding["approval_sha256"] = relay.approval_record(
            args.approval, args.expected_head, bind_hashes, continuation=True)
    elif mode == "RELAY_SYNTHETIC":
        credential = relay.MOCK_KEY
        fake = checked_module("nvidia_relay_mock.py", sources)
        def synthetic_factory(idx, arm, fault):
            events = []
            return lambda _timeout: fake.Upstream(idx, arm, fault, relay.MODEL, relay.MOCK_KEY, events)
    run = claim(state, binding)
    if mode == "LIVE":
        try:
            credential = relay.load_owner_credential()
        except (ValueError, OSError, subprocess.SubprocessError):
            credential = None
    records = []
    totals = defaultdict(int)
    limiter = manifest["breaker_plan"]
    t0 = monotonic()
    stop = "dedicated_credential_unavailable" if mode == "LIVE" and credential is None else None
    session_ids = set()
    response_ids = set()
    for idx, (task, arm) in enumerate(order, start=1):
        elapsed = (monotonic() - t0) * 1000
        if not stop and (elapsed >= limiter["no_new_cell_after_ms"]
                         or totals["admitted"] + limiter["per_session_requests"] > limiter["maximum_admitted_requests"]
                         or totals["reserved_output"] + limiter["per_session_requests"]
                         * limiter["per_request_output_tokens"] > limiter["maximum_reserved_output_tokens"]):
            stop = "campaign_admission_limit"
        if stop:
            records.append(dict(task=task, arm=arm, status="unrun", reason=stop, answer=None,
                                input=None, output=None, active_ms=None, tools=None))
            continue
        try:
            scenario = args.scenario if idx == 2 and args.scenario != "normal" else "none"
            remaining = limiter["including_final_cell_backstop_ms"] - elapsed
            factory = (relay.https_factory if mode == "LIVE" else
                       synthetic_factory(idx, arm, scenario) if mode == "RELAY_SYNTHETIC" else None)
            cell, row, ids = execute_cell(run, idx, fixtures[task], arm, scenario, runtime, node, manifest,
                                         min(remaining, limiter["per_session_timeout_ms"] + 1000) / 1000,
                                         mode, credential, factory)
            if ids & response_ids or row["session"] is not None and row["session"] in session_ids:
                row.update(status="no_score", reason="duplicate_campaign_identity", answer=None,
                           input=None, output=None, task_read_before_final=None)
            save(cell / "terminal.json", row)
        except (KeyError, TypeError, ValueError, OSError):
            # Invalid terminal resources cannot be imputed as zero. Retain raw
            # journal in the private one-shot claim for manual reconciliation.
            row = dict(task=task, arm=arm, status="no_score", reason="unreconciled_cell",
                       answer=None, input=None, output=None, active_ms=None, tools=None, session=None,
                       meter={"inconsistent": True, "cleanup": False})
            ids = set()
        if row["session"] is not None:
            session_ids.add(row["session"])
        response_ids.update(ids)
        for metric, value in row["meter"].items():
            if type(value) is int:
                totals[metric] += value
        records.append(row)
        if row["status"] == "no_score":
            stop = row["reason"]
    if len(records) != len(order) or len({(x["task"], x["arm"]) for x in records}) != len(order):
        raise ValueError("incomplete terminal accounting")
    if totals["admitted"] > limiter["maximum_admitted_requests"] \
            or totals["reserved_output"] > limiter["maximum_reserved_output_tokens"]:
        stop = "campaign_budget_overrun"
    report = grade.grade(records, order, oracle, fixtures)
    all_started_ledgers_reconciled = all(row.get("meter", {}).get("ledger_complete") is True
                                         for row in records if row["status"] != "unrun")
    meta = dict(mode=mode, binding=binding, records=records, totals=totals, report=report,
                all_started_ledgers_reconciled=all_started_ledgers_reconciled,
                reported_usage_complete=all_started_ledgers_reconciled and not totals["unknown_usage"],
                state="stopped" if stop else "closed", reason=stop,
                billing_verified=False, raw_provider_text_retained=False)
    save(run / "closeout.json", meta)
    print(json.dumps(dict(run=run.name, state=meta["state"], reason=stop)))
    return 2 if stop else 0


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--offline-relay", action="store_true")
    mode.add_argument("--nvidia-live", action="store_true")
    parser.add_argument("--continuation", action="store_true",
                        help="six untouched tasks only; original live campaign remains retired")
    parser.add_argument("--approval", type=Path)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--expected-head", required=True)
    parser.add_argument("--scenario", choices=SCENARIOS, default="normal")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if (args.offline or args.offline_relay) and {name for _, name in socket.if_nameindex()} != {"lo"}:
            raise ValueError("offline modes require an OS network namespace with loopback only")
        return execute(args)
    except (ValueError, OSError, subprocess.CalledProcessError) as e:
        parser.exit(3, f"not launched: {e}\n")


if __name__ == "__main__":
    raise SystemExit(main())
