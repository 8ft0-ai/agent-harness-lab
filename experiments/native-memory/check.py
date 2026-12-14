"""Offline qualification. No auth, live inference or external connection."""
import os
import tempfile
from pathlib import Path
import pilot

FIXES = [
    "int((Decimal(value)*100).quantize(Decimal(1),rounding=ROUND_HALF_UP))",
    "[unquote(x) for x in value.split('/')]",
    "list({k:next(p for i,p in value if i==k) for k,_ in value}.values())",
    "sum(int((Decimal(x)*100).quantize(Decimal(1),rounding=ROUND_HALF_UP)) for x in value)",
    "[[unquote(x) for x in p.split('=',1)] for p in value.split('&')]",
    "list({(t,i):next(x for b in value for a,k,x in b if (a,k)==(t,i)) for b in value for t,i,p in b}.values())",
    "int((Decimal(value)*100).quantize(Decimal(1),rounding=ROUND_HALF_EVEN))",
    "sorted({x for x in value if x>0})",
]

os.umask(0o077)
with tempfile.TemporaryDirectory() as tmp:
    pilot.ROOT = Path(tmp)
    pilot.prepare()
    for n,expr in enumerate(FIXES,1):
        work = Path(tmp)/str(n)
        project = pilot.materialize(n,work)
        assert not pilot.score(work,n), n
        f = work/"task.py"
        f.write_text(f.read_text().split("    return ")[0]+"    return "+expr+"\n")
        assert pilot.score(work,n), n
    print("8 broken rejected, 8 reference repairs accepted")
    state = pilot.ROOT/"B/state"
    base = pilot.box(work,project,state)
    assert not pilot.authenticated(base)
    with pilot.connected(base) as cmd:
        pilot.execute(cmd+["python3","-c",
            "import socket; s=socket.create_connection(('127.0.0.1',8899)); "
            "s.sendall(b'CONNECT forbidden.invalid:443 HTTP/1.1\\r\\n\\r\\n'); "
            "assert b'403' in s.recv(1024)"],check=True,timeout=10)
    print("offline CONNECT rejection OK")
    sessions = state/"sessions"
    sessions.mkdir(exist_ok=True)
    f = sessions/"rollout-synthetic.jsonl"
    f.write_text('{"type":"response_item","payload":{"type":"function_call"}}\n'
                 '{"payload":{"type":"token_count","info":{"total_token_usage":{"total_tokens":10}}}}\n'
                 '{"payload":{"type":"token_count","info":{"total_token_usage":{"total_tokens":17}}}}\n')
    assert pilot.counters(state)[f] == (1,17)
    assert pilot.usage(state)["state_bytes"] > 0
    print("synthetic cumulative usage OK")
    # Exercise scheduling and measurement with an offline stand-in only.
    import argparse
    import contextlib
    import json
    from unittest.mock import patch
    args = argparse.Namespace(arm="A",action="task",case=1,authorized=True,reviewed=False)
    with patch.object(pilot.sys.stdin,"isatty",return_value=True), \
         patch.object(pilot.sys.stdout,"isatty",return_value=True), \
         patch.object(pilot,"authenticated",return_value=True), \
         patch.object(pilot,"connected",lambda base:contextlib.nullcontext(base+["true"])):
        pilot.live(args)
        report = json.loads((pilot.ROOT/"A/1.json").read_text())
        assert report["exit"] == 0 and not report["passed"] and report["observed_tokens"] is None
        assert report["wall_s"] > 0 and report["cpu_s"] >= 0
        for action,n in [("task",1),("task",4),("settle",None)]:
            args.action,args.case = action,n
            try:
                pilot.live(args)
            except SystemExit:
                continue
            raise AssertionError("unexpected repeat or out-of-order launch")
    print("offline timing, missing usage and ordering guards OK")
