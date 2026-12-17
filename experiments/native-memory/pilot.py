"""Issue 16. Trusted controller. No live action by default."""
import argparse
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import resource
import socketserver
import subprocess
import sys
import tempfile
import time

from fixtures import PROMPT, materialize
from relay import Host, serve

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("PILOT_ROOT", "/data/repos/worktrees/.lab16-state")).resolve()
VENDOR = Path.home()/".local/lib/node_modules/@openai/codex/node_modules/@openai/codex-linux-x64/vendor/x86_64-unknown-linux-musl"
CLI = VENDOR/"bin/codex"
DIGEST = "09896056e5ecc23fa753f5bc300cdde6bf0226f5d09aa2fe9f3e7271bfc72d5e"


def config(arm):
    return (HERE/"config.toml").read_text().replace("ARM", str(arm == "B").lower())


def box(work, project, state=None):
    args = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session",
            "--clearenv", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--dir", "/home/lab", "--dir", "/run", "--ro-bind", "/usr/bin", "/bin",
            "--ro-bind", "/usr/lib", "/lib", "--ro-bind", "/usr/lib64", "/lib64"]
    for path in ["/usr/bin", "/usr/lib", "/usr/lib64", "/usr/share",
                 "/etc/ssl/certs/ca-certificates.crt"]:
        args += ["--ro-bind", path, path]
    for k,v in dict(PATH="/opt:/usr/bin", HOME="/home/lab", CODEX_HOME="/state",
                    LANG="C.UTF-8", TERM="xterm-256color", SHELL="/bin/bash",
                    USER="lab", PYTHONDONTWRITEBYTECODE="1").items():
        args += ["--setenv", k, v]
    mount = "/work/"+project
    args += ["--bind", str(work), mount, "--chdir", mount]
    if state:
        args += ["--bind", str(state), "/state", "--ro-bind", str(CLI), "/opt/codex",
                 "--ro-bind", str(VENDOR/"codex-path/rg"), "/opt/rg",
                 "--ro-bind", str(VENDOR/"codex-resources/bwrap"), "/opt/codex-resources/bwrap"]
    return args


def execute(cmd, **kwargs):
    return subprocess.run(cmd, env={"PATH":"/usr/bin:/bin"}, **kwargs)


def inspect_arm(arm, state, work):
    base = box(work, "probe", state)
    marker = state/"private-probe"
    marker.touch(exist_ok=False)
    try:
        execute(base+["sh","-ec", "test -f /state/private-probe && test ! -e /data && "
                      "test ! -e /home/nexus && test ! -e /relay.sock && "
                      "test ! -e /state/other-arm && test ! -e /work/probe/acceptance.py"],
                check=True)
        out = execute(base+["codex","features","list"],
                      stdout=subprocess.PIPE, text=True, check=True).stdout
        flags = {x.split()[0]:x.split()[-1] for x in out.splitlines() if x.strip()}
        if flags["memories"] != str(arm=="B").lower():
            raise SystemExit("wrong effective flag")
        execute(base+["codex","sandbox","--","sh","-ec",
                      "test ! -r /state/private-probe && test -w . && echo sandbox-ok > probe"],
                check=True)
        if (work/"probe").read_text().strip() != "sandbox-ok":
            raise SystemExit("workspace probe failed")
        print(arm, "memories", flags["memories"], "sandbox OK")
    finally:
        marker.unlink()


def prepare():
    for arm in "AB":
        d = ROOT/arm
        d.mkdir(exist_ok=True)
        state = d/"state"
        if not state.exists():
            state.mkdir()
            (state/"config.toml").write_text(config(arm))
        if (state/"config.toml").read_text() != config(arm):
            raise SystemExit("config drift")
        with tempfile.TemporaryDirectory(dir=d) as tmp:
            inspect_arm(arm, state, Path(tmp))


def score(work, n):
    # Separate disposable namespace, no Codex, credentials or network.
    with tempfile.TemporaryDirectory() as tmp:
        clean = Path(tmp)/"case"
        project = materialize(n, clean)
        if {p.name for p in work.iterdir() if p.name != "__pycache__"} != {p.name for p in clean.iterdir()}:
            return False
        for f in clean.iterdir():
            candidate = work/f.name
            if candidate.is_symlink() or not candidate.is_file() or candidate.stat().st_size > 65536:
                return False
            if f.name == "task.py":
                f.write_bytes(candidate.read_bytes())
            elif f.read_bytes() != candidate.read_bytes():
                return False
        cmd = box(clean,project)+["--ro-bind",str(HERE/"acceptance.py"),"/oracle.py",
                                 "sh","-ec",f"python3 -B smoke.py && PYTHONPATH=. python3 -B /oracle.py {n}"]
        return execute(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=10).returncode == 0


def usage(state):
    files = [f for f in state.rglob("*") if f.is_file() and not f.is_symlink()]
    memory = [f for f in files if f.relative_to(state).parts[0].startswith("memories")]
    return {"state_bytes":sum(f.stat().st_size for f in files),
            "memory_bytes":sum(f.stat().st_size for f in memory),
            "v2_files":sum(f.is_relative_to(state/"memories_v2") for f in memory)}


def counters(state):
    # Only new experimental rollouts, never operational histories or raw output.
    totals = {}
    for path in (state/"sessions").rglob("rollout-*.jsonl"):
        if path.is_symlink():
            continue
        calls = 0
        tokens = None
        with path.open() as stream:
            for line in stream:
                try:
                    data = json.loads(line)
                except ValueError:
                    continue
                event = data.get("payload") or {}
                if data.get("type") == "response_item" and event.get("type") in (
                        "function_call", "custom_tool_call", "web_search_call"):
                    calls += 1
                if event.get("type") == "token_count":
                    counts = (event.get("info") or {}).get("total_token_usage") or {}
                    if type(counts.get("total_tokens")) is int:
                        tokens = counts["total_tokens"]
        totals[path] = (calls, tokens)
    return totals


@contextlib.contextmanager
def connected(base):
    # Only used after manual authorization. No listening host TCP port.
    with tempfile.TemporaryDirectory() as tmp:
        endpoint = tmp+"/connect"
        with serve(socketserver.ThreadingUnixStreamServer(endpoint, Host)):
            yield base+["--ro-bind",endpoint,"/relay.sock",
                        "--ro-bind",str(HERE/"relay.py"),"/relay.py",
                        "--setenv","HTTPS_PROXY","http://127.0.0.1:8899",
                        "python3","-B","/relay.py"]


def authenticated(base):
    p = execute(base+["codex","login","status"], capture_output=True)
    return p.returncode == 0 and b"logged in using chatgpt" in (p.stdout+p.stderr).lower()


def live(args):
    arm = args.arm
    d = ROOT/arm
    state = d/"state"
    if not args.authorized or not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("requires trusted interactive operator and --authorized")
    if (state/"config.toml").read_text() != config(arm):
        raise SystemExit("profile drift, inspect locally before continuing")
    control = d/"control"
    control.mkdir(exist_ok=True)
    base = box(control,"control",state)
    if args.action == "login":
        if authenticated(base):
            raise SystemExit("already authenticated")
        with connected(base) as cmd:
            execute(cmd+["codex","login","--device-auth"],check=True,timeout=600)
        if not authenticated(base):
            raise SystemExit("ChatGPT login unconfirmed")
        return
    if not authenticated(base):
        raise SystemExit("requires own ChatGPT login")
    n = args.case
    background = args.action == "settle"
    if background:
        n = 0
    required = 3 if background else n-1
    for i in range(1,required+1):
        if not (d/f"{i}.json").exists():
            raise SystemExit("missing preceding result")
        if json.loads((d/f"{i}.json").read_text())["exit"] != 0:
            raise SystemExit("prior execution failed")
    if (d/f"{n}.json").exists():
        raise SystemExit("already recorded")
    if background:
        if time.time() - (d/"3.json").stat().st_mtime < 3660:
            raise SystemExit("allow at least 61 minutes of idle time")
    elif n > 3:
        if not args.reviewed or any(
                not (ROOT/a/"0.json").exists() or
                json.loads((ROOT/a/"0.json").read_text())["exit"] != 0 for a in "AB"):
            raise SystemExit("settle and review both arms before follow-up")
        if bool(usage(state)["v2_files"]) != (arm == "B"):
            raise SystemExit("unexpected memory state")
    work = d/f"case-{n}"
    cli = ["codex","--no-daemon","--no-alt-screen","--strict-config"]
    if background or n > 3:
        cli += ["-c","memories.generate_memories=false"]
    if not background:
        project = materialize(n,work)
        base = box(work,project,state)
        cli += [PROMPT]
    # One controller invocation per session, including the unscored startup.
    prior = counters(state)
    report = {"arm":arm,"case":n,"phase":"startup" if background else "task",
              "before":usage(state),"started":time.time()}
    with connected(base) as cmd:
        start = time.monotonic()
        before = resource.getrusage(resource.RUSAGE_CHILDREN)
        try:
            rc = execute(cmd+cli, timeout=600).returncode
        except subprocess.TimeoutExpired:
            rc = 124
        after = resource.getrusage(resource.RUSAGE_CHILDREN)
        report.update(exit=rc,wall_s=time.monotonic()-start,
                      cpu_s=after.ru_utime+after.ru_stime-before.ru_utime-before.ru_stime,
                      children_peak_kib=after.ru_maxrss)
    changed = [v for k,v in counters(state).items() if prior.get(k)!=v]
    report.update(after=usage(state),rollouts=len(changed),
                  calls=sum(c for c,t in changed) if changed else None,
                  observed_tokens=sum(t for c,t in changed) if changed and
                  all(t is not None for c,t in changed) else None)
    if n:
        try:
            report["passed"] = score(work,n) if rc == 0 else False
        except subprocess.TimeoutExpired:
            report["passed"] = False
            report["test_timeout"] = True
    print(json.dumps(report))
    with (d/f"{n}.json").open("x") as out:
        json.dump(report,out,indent=2)
    if rc:
        raise SystemExit("execution failed, stop for review")


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["prepare","login","task","settle"])
    parser.add_argument("arm", nargs="?", choices=list("AB"))
    parser.add_argument("case", nargs="?", type=int, choices=range(1,9))
    parser.add_argument("--authorized", action="store_true")
    parser.add_argument("--reviewed", action="store_true")
    args = parser.parse_args()
    if (args.action == "task") != bool(args.case) or (args.action == "prepare") == bool(args.arm):
        parser.error("prepare takes no arm, task requires arm and case, login/settle require arm")
    if ROOT.is_relative_to(Path.home()/".codex") or ROOT.is_relative_to(HERE):
        raise SystemExit("use a private, non-operational directory outside the experiment")
    with CLI.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest() != DIGEST:
            raise SystemExit("unqualified Codex binary")
    execute(["sha256sum","--check","freeze.sha256"],cwd=HERE,check=True)
    ROOT.mkdir(mode=0o700, exist_ok=True)
    if ROOT.stat().st_mode & 0o077 or ROOT.stat().st_uid != os.getuid():
        raise SystemExit("require private state root")
    with (ROOT/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.action == "prepare":
            prepare()
        else:
            live(args)


if __name__ == "__main__":
    main()
