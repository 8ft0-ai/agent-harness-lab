#!/usr/bin/env bash
# Operator convenience only: never launches live inference or reads live state.
set -euo pipefail
usage() {
  echo "usage: bash operator-qualify.sh EXACT_CHECKOUT FULL_HEAD_SHA [--continuation]" >&2
  exit 2
}
[[ $# == 2 || $# == 3 ]] || usage
[[ $2 =~ ^[0-9a-f]{40}$ ]] || usage
[[ $# == 2 || $3 == --continuation ]] || usage
repo=$(realpath -e -- "$1")
head=$2
mode=${3:-}
# The trusted wrapper and exact reviewed checkout are operator-selected.
# All preparation and all checkers are in the same kernel no-egress parent.
# No credentials, live-state path, approval, or arbitrary command arguments.
exec /usr/bin/bwrap --unshare-net --die-with-parent --bind / / --dev /dev \
  --clearenv --setenv PATH /usr/local/bin:/usr/bin:/bin \
  --setenv HOME "$HOME" --setenv LANG C.UTF-8 -- /bin/bash -s -- "$repo" "$head" "$mode" <<'OFFLINE'
set -euo pipefail
umask 077
repo=$1; head=$2; mode=$3
cd "$repo"
d=experiments/procedural-knowledge
python3 -B - "$repo" "$head" "$mode" <<'PY'
from pathlib import Path
from types import ModuleType
import socket, subprocess, sys
repo, head, mode = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
assert {n for _,n in socket.if_nameindex()} == {"lo"}, "kernel loopback-only parent required"
assert len(Path("/proc/self/net/route").read_text().splitlines()) == 1, "unexpected IPv4 route"
git = lambda *a: subprocess.check_output(["git", "--no-replace-objects", "-C", str(repo), *a])
assert git("rev-parse", "HEAD").decode().strip() == head and not git("status", "--porcelain"), "exact clean checkout required"
p=repo/"experiments/procedural-knowledge/campaign.py"
blob=git("cat-file","blob",f"{head}:experiments/procedural-knowledge/campaign.py")
assert p.resolve() == p and p.read_bytes() == blob, "launcher bytes differ from exact source"
launcher=ModuleType("operator_verified_campaign")
launcher.__file__=str(p)
exec(compile(blob, str(p), "exec"), launcher.__dict__)
if mode:
    if not (p.parent/"continuation.json").is_file():
        raise ValueError("reviewed checkout has no continuation")
    launcher.source_bound(head, continuation=True)
else:
    launcher.source_bound(head)
PY
[[ $(node --version) == v24.24.0 ]] || { echo "pinned Node runtime required" >&2; exit 3; }
scratch=$(mktemp -d)
cleanup() { rm -rf -- "$scratch"; }
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
mkdir "$scratch/runtime"
cp harnesses/pi/npm/{package.json,package-lock.json} "$scratch/runtime/"
(
  cd "$scratch/runtime"
  sha256sum -c --status /dev/stdin <<'LOCK'
d7b94e17527d6231d819e1aa7b0ec6a4663fad62bf092466567477444f4a2cff  package.json
086f3e24ab779ce15f29486cfe832d925dfa2bd263fedf141b3be5f371c9322f  package-lock.json
LOCK
  : >"$scratch/npm-user.conf"
  : >"$scratch/npm-global.conf"
  if npm ci --offline --ignore-scripts --no-audit --no-fund \
    --userconfig="$scratch/npm-user.conf" --globalconfig="$scratch/npm-global.conf" --cache="$HOME/.npm" \
    >"$scratch/install.stdout" 2>"$scratch/install.stderr"; then
    :
  else
    rc=$?
    echo "Pinned dependencies unavailable in local offline npm cache (exit $rc)" >&2
    exit "$rc"
  fi
)
for check in campaign-check nvidia-check nvidia-parity-check; do
  args=(--runtime "$scratch/runtime" --expected-head "$head")
  if [[ -n $mode && $check != nvidia-parity-check ]]; then args+=(--continuation); fi
  printf 'Checking %s (synthetic only)\n' "$check" >&2
  if python3 -B "$d/$check.py" "${args[@]}" >"$scratch/$check.json" 2>"$scratch/$check.stderr"; then
    :
  else
    rc=$?
    printf 'FAIL %s (exit %d); use its documented standalone offline check for diagnosis\n' "$check" "$rc" >&2
    exit "$rc"
  fi
done
# Only aggregate, public synthetic results and exact stdout hashes; never
# read or print a live receipt or raw request/action. Checker details remain
# reproducible through their existing standalone entrypoints.
summary=$(python3 -B - "$scratch" "$head" "$mode" <<'PY'
from pathlib import Path
import hashlib, json, sys
root, head, mode = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
checks={}
for name in ("campaign-check","nvidia-check","nvidia-parity-check"):
    raw=(root/(name+".json")).read_bytes()
    result=json.loads(raw)
    entry={"sha256":hashlib.sha256(raw).hexdigest()}
    if name=="nvidia-parity-check":
        assert result["mode"]=="RELAY_SYNTHETIC_PARITY" and result["scratch_removed"] is True
        entry["parity_controls"]=len(result["cases"])
    else:
        assert result["mode"]==("OFFLINE_SYNTHETIC" if name=="campaign-check" else "RELAY_SYNTHETIC")
        normal=result["trials"]["normal"]
        assert normal["complete"]==(18 if mode else 24)
        assert normal["settled"]==normal["admitted"] and normal["unsettled"]==0
        entry.update(synthetic_cells=normal["complete"],settled_requests=normal["settled"],scenarios=len(result["trials"]))
    checks[name]=entry
assert checks["campaign-check"]["settled_requests"]==checks["nvidia-check"]["settled_requests"]
print(json.dumps({"scope":"OFFLINE_SYNTHETIC_ONLY","candidate":head,"configuration":"continuation" if mode else "original",
                  "checks":checks,"qualification":"PASS","scratch_removed":True},sort_keys=True))
PY
)
cleanup
trap - EXIT
[[ ! -e $scratch ]] || exit 3
printf '%s\n' "$summary"
OFFLINE
