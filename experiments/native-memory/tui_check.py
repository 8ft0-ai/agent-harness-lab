"""Offline PTY smoke test. Discard all screen data. Never submit a prompt."""
import os
import pty
import select
import subprocess
import tempfile
import time
from pathlib import Path
import pilot

with tempfile.TemporaryDirectory() as tmp:
    os.umask(0o077)
    state = Path(tmp)/"state"
    state.mkdir()
    (state/"config.toml").write_text(pilot.config("B"))
    work = Path(tmp)/"work"
    project = pilot.materialize(1,work)
    master, slave = pty.openpty()
    os.set_blocking(master,False)
    import termios
    termios.tcsetwinsize(slave,(40,120))
    cmd = pilot.box(work,project,state)+["codex","--no-daemon","--no-alt-screen","--strict-config"]
    screen = b""
    with subprocess.Popen(cmd,stdin=slave,stdout=slave,stderr=slave,env={"PATH":"/usr/bin:/bin"}) as p:
        try:
            until = time.monotonic()+8
            while p.poll() is None and time.monotonic()<until:
                if select.select([master],[],[],0.1)[0]:
                    data = os.read(master,65536)
                    screen += data
                    if b"\x1b[6n" in data:
                        os.write(master,b"\x1b[1;1R")
                    if b"ChatGPT" in screen:
                        print("Offline interactive login screen OK")
                        break
            else:
                raise SystemExit("No login screen")
        finally:
            p.terminate()
            os.close(master)
            os.close(slave)
