"""Synthetic state transport fixture. Not a native harness session."""
import hashlib
import json
import sys
from pathlib import Path

EXPECTED = {"schema": 1, "session_id": "synthetic-session", "completed_steps": ["prepare"], "next_step": "resume"}

def main():
    mode, directory = sys.argv[1:]
    root = Path(directory)
    if mode == "write":
        root.mkdir(parents=True, exist_ok=True)
        data = (json.dumps(EXPECTED, sort_keys=True) + "\n").encode()
        (root / "state.json").write_bytes(data)
        (root / "sha256.txt").write_text(hashlib.sha256(data).hexdigest() + "\n")
        print("Synthetic checkpoint written")
    elif mode == "verify":
        if {p.name for p in root.iterdir()} != {"state.json", "sha256.txt"}:
            raise ValueError("Unexpected checkpoint files")
        data = (root / "state.json").read_bytes()
        if hashlib.sha256(data).hexdigest() != (root / "sha256.txt").read_text().strip():
            raise ValueError("Checkpoint integrity mismatch")
        if json.loads(data) != EXPECTED:
            raise ValueError("Checkpoint content mismatch")
        print("Synthetic checkpoint restored and verified; native harness not tested")
    else:
        raise ValueError("Unknown mode")

if __name__ == "__main__":
    main()
