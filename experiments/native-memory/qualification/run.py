"""Offline bridge qualification. Supply the two pinned Python sources as arguments."""
import hashlib
import os
import sys
import tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import pilot

here = Path(__file__).resolve().parent
if len(sys.argv) != 3:
    raise SystemExit("usage: run.py nvidia_build_bridge.py inference_mcp.py")
inputs = [
    (Path(sys.argv[1]).resolve(), '684e419f3b334abf885dd014740977f2133e669d475d17b5b575e570e95d4afd'),
    (Path(sys.argv[2]).resolve(), 'd6deabe57da77f886bf8c3cbc28a3e1cb6b4d4d687c04ec9e2496a1e0ff6afc7'),
    (pilot.CLI, pilot.DIGEST),
]
os.umask(0o077)
with tempfile.TemporaryDirectory() as tmp:
    state=Path(tmp)/'state'
    work=Path(tmp)/'work'
    state.mkdir()
    work.mkdir()
    cmd=pilot.box(work,'control',state)
    for (path, digest), name in zip(inputs, ['nvidia_build_bridge.py', 'inference_mcp.py', 'codex'], strict=True):
        with path.open('rb') as stream:
            if hashlib.file_digest(stream,'sha256').hexdigest()!=digest:
                raise SystemExit('digest mismatch')
        if path != pilot.CLI:
            cmd+=['--ro-bind',str(path),'/probe/'+name]
    cmd+=['--ro-bind',str(here/'direct.py'),'/probe/direct.py']
    cmd+=['--ro-bind',str(here/'probe.py'),'/probe/probe.py','python3','-B','/probe/probe.py']
    pilot.execute(cmd,check=True,timeout=45)
