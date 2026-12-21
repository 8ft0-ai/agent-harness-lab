"""Owner-operated, one matched NVIDIA free-route pair; no dry-run bypass."""
from __future__ import annotations

import argparse
import importlib
import json
import os
import pwd
import re
import stat
from pathlib import Path
import subprocess
import sys
import tempfile

AUTHORITY = "7906421418"
APPROVAL_URL = "https://github.com/8ft0-ai/agent-harness-lab/issues/27#issuecomment-7906421418"
APPROVAL_OWNER = "jan"  # Same Nexus principal as the original one-use approval.
APPROVAL_STORE = ".harness-lab-release-1"
HEX_REVISION = re.compile(r"[0-9a-f]{40}")
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
SCHEMA = "harness-lab-release-1-matched-live-v2"
CREDENTIAL_ID = "harness-lab-release-1-nvidia"
MAX_CREDENTIAL_BYTES = 512
MAX_ENCRYPTED_BYTES = 16384
STOP_PAIR = {
    "provider_rate_limited", "provider_http_rejected", "provider_transport_rejected",
    "provider_model_mismatch", "reflected_credential", "provider_deadline_unavailable",
}


class GateBlocked(Exception):
    pass


def checked_revision(source, head, tree):
    """Compare the selected independently reviewed pair against this exact source."""
    def git(*argv):
        try:
            return subprocess.run(
                ("/usr/bin/git","--no-optional-locks","-C",str(source),*argv),
                check=True,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=8,
                env={"PATH":"/usr/bin:/bin","GIT_CONFIG_NOSYSTEM":"1",
                     "GIT_CONFIG_GLOBAL":"/dev/null","GIT_TERMINAL_PROMPT":"0"},
            ).stdout
        except (OSError,subprocess.SubprocessError):
            raise GateBlocked("reviewed_source_unavailable") from None

    if not HEX_REVISION.fullmatch(head) or not HEX_REVISION.fullmatch(tree):
        raise GateBlocked("reviewed_source_identity_invalid")
    if (git("rev-parse","--verify","HEAD").strip()!=head.encode()
        or git("rev-parse","--verify","HEAD^{tree}").strip()!=tree.encode()):
        raise GateBlocked("reviewed_source_identity_mismatch")
    if git("-c","core.fsmonitor=false","status","--porcelain=v1","--untracked-files=all",
           "--ignore-submodules=none"):
        raise GateBlocked("reviewed_source_dirty")
    # Also cover skip-worktree/assume-unchanged flags, ignored shadow modules, and symlinks.
    expected_files = {name.decode() for name in git("ls-tree","--full-tree","--name-only","-z",
                       "HEAD:experiments/release-1").split(b"\0") if name}
    if {p.name for p in source.iterdir()} != expected_files:
        raise GateBlocked("reviewed_source_dirty")
    for name in expected_files:
        path=source/name
        if not stat.S_ISREG(path.lstat().st_mode) or path.read_bytes()!=git(
            "cat-file","blob",f"HEAD:experiments/release-1/{name}"
        ):
            raise GateBlocked("reviewed_source_dirty")
    return {"approval":APPROVAL_URL,"head":head,"tree":tree}


def consume_approval(home, binding, *, uid):
    """No destructive release path: a create consumes this comment once across revisions."""
    home_fd = store_fd = marker_fd = None
    try:
        if uid==0 or not home.is_absolute() or home.resolve(strict=True)!=home:
            raise GateBlocked("approval_store_unsafe")
        home_fd=os.open(home,DIRECTORY_FLAGS)
        home_info=os.fstat(home_fd)
        if home_info.st_uid!=uid or home_info.st_mode & 0o022:
            raise GateBlocked("approval_store_unsafe")
        try:
            os.mkdir(APPROVAL_STORE,0o700,dir_fd=home_fd)
        except FileExistsError:
            pass
        store_fd=os.open(APPROVAL_STORE,DIRECTORY_FLAGS,dir_fd=home_fd)
        store_info=os.fstat(store_fd)
        if store_info.st_uid!=uid or stat.S_IMODE(store_info.st_mode)!=0o700:
            raise GateBlocked("approval_store_unsafe")
        os.fsync(home_fd)
        try:
            marker_fd=os.open(AUTHORITY+".consumed",
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                0o600,dir_fd=store_fd)
        except FileExistsError:
            raise GateBlocked("approval_already_consumed") from None
        os.fsync(store_fd)
        with os.fdopen(marker_fd,"w",encoding="ascii") as marker:
            marker_fd=None
            marker.write(json.dumps(binding,sort_keys=True)+"\n")
            marker.flush()
            os.fsync(marker.fileno())
    except OSError:
        raise GateBlocked("approval_store_unavailable") from None
    finally:
        for fd in (marker_fd,store_fd,home_fd):
            if fd is not None:
                os.close(fd)


def open_credential(home,uid):
    """Pin the app-specific ciphertext in the owner's existing host-local store."""
    fd=None
    try:
        directory=home/".config"/"credstore.encrypted"
        if directory.resolve(strict=True)!=directory:
            raise GateBlocked("dedicated_credential_unsafe")
        for parent in (home,home/".config",directory):
            info=parent.lstat()
            if not stat.S_ISDIR(info.st_mode) or info.st_uid!=uid or info.st_mode & 0o022:
                raise GateBlocked("dedicated_credential_unsafe")
        fd=os.open(directory/(CREDENTIAL_ID+".cred"),
                   os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        info=os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid!=uid or info.st_nlink!=1
            or stat.S_IMODE(info.st_mode) not in (0o400,0o600)
            or not 1<=info.st_size<=MAX_ENCRYPTED_BYTES):
            raise GateBlocked("dedicated_credential_unsafe")
        return os.fdopen(fd,"rb",closefd=True)
    except OSError:
        if fd is not None:
            os.close(fd)
        raise GateBlocked("dedicated_credential_unavailable") from None
    except GateBlocked:
        if fd is not None:
            os.close(fd)
        raise


def read_credential(handle):
    try:
        ciphertext=handle.read(MAX_ENCRYPTED_BYTES+1)
        if not 1<=len(ciphertext)<=MAX_ENCRYPTED_BYTES:
            raise GateBlocked("dedicated_credential_unsafe")
        result=subprocess.run(
            ("/usr/bin/systemd-creds","decrypt","--user",f"--name={CREDENTIAL_ID}","-","-"),
            input=ciphertext,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            check=True,timeout=5,env={"PATH":"/usr/bin:/bin"},
        )
        value=result.stdout
        if len(value)<=MAX_CREDENTIAL_BYTES and re.fullmatch(rb"nvapi-[A-Za-z0-9_-]{8,255}\n?",value):
            return value.rstrip(b"\n").decode("ascii")
    except (OSError,subprocess.SubprocessError):
        raise GateBlocked("dedicated_credential_unavailable") from None
    raise GateBlocked("dedicated_credential_invalid")


def run(args,receipt,credential):
    from live_provider import (
        ENDPOINT, MODEL, MAX_LANE_REQUESTS, MAX_OUTPUT_TOKENS, MAX_PAIR_REQUESTS, MatchedProvider
    )
    from native_run import HOME_INFRA_REVISION, PREP_PINS, prep_import, qualify_native
    from qualify import Blocked, HARNESSES, PINS, REVISION, stage
    receipt.update(model=MODEL,endpoint=ENDPOINT,max_provider_calls_per_lane=MAX_LANE_REQUESTS,
                   max_provider_calls_per_pair=MAX_PAIR_REQUESTS,max_output_tokens_per_call=MAX_OUTPUT_TOKENS,
                   agent_eval_head=REVISION,source_sha256=PINS,
                   image_prep_source={"revision":HOME_INFRA_REVISION,"source_sha256":PREP_PINS})
    provider=None
    with tempfile.TemporaryDirectory(prefix="harness-release-1-live-source-") as folder:
        root=Path(folder)
        try:
            stage(args.agent_eval.resolve(strict=True),root)
            sys.path.insert(0,str(root))
            try:
                if any(name=="phase3" or name.startswith("phase3.") for name in sys.modules):
                    raise Blocked("source_module_already_loaded")
                oracle=importlib.import_module("phase3.release_decision")
                receipt["canonical_controls"]=len(oracle.qualify()["controls"])
            finally:
                sys.path.remove(str(root))
            prep=prep_import(args.home_infra.resolve(strict=True),root)
            scratch=args.scratch.absolute()
            if any(scratch.iterdir()):
                raise Blocked("scratch_parent_not_empty")
            with credential:
                provider=MatchedProvider(read_credential(credential),route_verified=args.confirm_dedicated_free_route)
            receipt["dedicated_runtime_credential_used"]=True
            for harness in HARNESSES:
                result=qualify_native(prep,oracle,scratch,harness,planner=provider.lane(harness))
                if (result.get("status")=="verified"
                    and result.get("confirmed_action_sequence_sha256")!=result.get("action_sequence_sha256")):
                    result.update(status="blocked",reason="native_confirmed_action_digest_mismatch")
                receipt["native"].append(result)
                if not result.get("scratch_removed") or result.get("reason") in STOP_PAIR:
                    break
        finally:
            receipt["provider_calls"]=provider.requests if provider else 0
    receipt["source_stage_removed"]=not root.exists()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-eval",type=Path,required=True)
    parser.add_argument("--home-infra",type=Path,required=True)
    parser.add_argument("--scratch",type=Path,required=True)
    parser.add_argument("--allow-public-image-pull",action="store_true",required=True)
    parser.add_argument("--authorise",choices=(AUTHORITY,),required=True)
    parser.add_argument("--reviewed-head",required=True)
    parser.add_argument("--reviewed-tree",required=True)
    parser.add_argument("--confirm-dedicated-free-route",action="store_true",required=True)
    args=parser.parse_args(argv)
    receipt={"schema":SCHEMA,"fallback":False,"billing":"not_independently_verified",
             "provider_calls":0,"dedicated_runtime_credential_used":False,"source_stage_removed":False,
             "native":[],"approval":APPROVAL_URL,"approval_consumed":False}
    try:
        binding=checked_revision(Path(__file__).resolve().parent,args.reviewed_head,args.reviewed_tree)
        receipt["reviewed_source"]=binding
        uid=os.getuid()
        if os.geteuid()!=uid or uid==0 or pwd.getpwnam(APPROVAL_OWNER).pw_uid!=uid:
            raise GateBlocked("approval_store_unsafe")
        home=Path(pwd.getpwuid(uid).pw_dir)
        with open_credential(home,uid) as credential:
            consume_approval(home,binding,uid=uid)
            receipt["approval_consumed"]=True
            # Only load application code after binding its reviewed bytes.
            source=str(Path(__file__).resolve().parent)
            sys.path.insert(0,source)
            try:
                from qualify import Blocked
                try:
                    run(args,receipt,credential)
                except Blocked as exc:
                    receipt["reason"]=str(exc)
            finally:
                sys.path.remove(source)
    except GateBlocked as exc:
        receipt["reason"]=str(exc)
    except (OSError,ValueError,TypeError,ImportError,KeyError,IndexError,subprocess.SubprocessError):
        receipt["reason"]="paired_launcher_blocked"
    except KeyboardInterrupt:
        receipt["reason"]="owner_cancelled"
    finally:
        verified=(receipt["source_stage_removed"] and "reason" not in receipt
                  and len(receipt["native"])==2
                  and all(lane["status"]=="verified" and lane["provider_calls"]>=1 for lane in receipt["native"]))
        receipt["status"]="verified" if verified else "blocked"
        print(json.dumps(receipt,sort_keys=True))
    return 0 if verified else 2


if __name__=="__main__":
    raise SystemExit(main())
