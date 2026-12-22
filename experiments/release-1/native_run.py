"""Isolated native RELEASE-1 adapter. No live provider lane."""
from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import re
import select
import stat
import subprocess
import sys
import time

from native_broker import NativeBroker, TOOL_SCHEMA
from qualify import Blocked, HARNESSES

HOME_INFRA_REVISION = "156dbdbafb48d22e69d4047b4bdee6e26378c0af"
PREP_PINS = {
    "tools/nexus_image_prepare.py":"20eb1cd741a4f04820c2fa739a7961cd3d28854c3c7b50395cacd7ed1be83182",
    "tools/nexus_scratch_preflight.py":"0b68c32cfa80c8500b9021a320676009c84d05e7baa36c44598d74e9f0e24a4e",
}
MAX_FRAME = 131072
MAX_FRAMES = 30
SECONDS = 95
PATH = "/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
CWD = "/opt/release-1"
CONTAINER = "release-1-offline"
PAYLOAD = Path(__file__).with_name("native_local.py")


def prep_import(checkout, folder):
    from qualify import stage
    stage(checkout, folder, revision=HOME_INFRA_REVISION, pins=PREP_PINS)
    sys.path.insert(0, str(folder/"tools"))
    try:
        return importlib.import_module("nexus_image_prepare")
    finally:
        sys.path.remove(str(folder/"tools"))


def overlay(prep, root, log):
    uid = os.getuid()
    bus = Path(f"/run/user/{uid}/bus")
    facts = bus.stat()
    if uid == 0 or not stat.S_ISSOCK(facts.st_mode) or facts.st_uid != uid:
        raise Blocked("ordinary_user_bus_required")
    address = f"unix:path={bus}"
    state = subprocess.run(["systemctl","--user","is-active","--quiet","dbus.service"],
                           env={"PATH":PATH,"DBUS_SESSION_BUS_ADDRESS":address,
                                "XDG_RUNTIME_DIR":str(bus.parent)},stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=6)
    if state.returncode:
        raise Blocked("ordinary_user_bus_required")
    env = prep._env(root)
    env["DBUS_SESSION_BUS_ADDRESS"] = address
    return subprocess.Popen(["dockerd-rootless.sh","--host","unix://"+str(root/"docker.sock"),
        "--data-root",str(root/"store"),"--exec-root",str(root/"exec"),
        "--pidfile",str(root/"dockerd.pid"),"--storage-driver=overlay2","--bridge=none",
        "--iptables=false","--ip6tables=false"],env=env,cwd=root,stdin=subprocess.DEVNULL,
        stdout=log,stderr=subprocess.STDOUT,start_new_session=True)


def docker_args(harness, *, live=False):
    python = "/opt/hermes/.venv/bin/python" if harness=="hermes" else "/usr/bin/python3"
    extra=["--tmpfs","/opt/data:rw,nosuid,nodev,noexec,size=64m,uid=10000,gid=10000,mode=0700"] if harness=="hermes" else []
    return ["create","--name",CONTAINER,"--interactive","--network","none","--pull","never","--no-healthcheck",
            "--user","10000:10000","--cap-drop","ALL","--security-opt","no-new-privileges",
            "--ipc","none","--memory","768m","--memory-swap","768m","--pids-limit","96",
            "--log-driver","none","--tmpfs","/tmp:rw,nosuid,nodev,noexec,size=128m,mode=1777",*extra,
            "--workdir",CWD,"--entrypoint",python,HARNESSES[harness],"-I","-B",CWD+"/native_local.py",harness,*(["live"] if live else [])]


def check_container(info,harness):
    host, config = info["HostConfig"], info["Config"]
    allowed={"/tmp","/opt/data"} if harness=="hermes" else {"/tmp"}
    if (info["State"]["Status"] != "created" or host["NetworkMode"] != "none" or host["Privileged"]
        or host["PortBindings"] or host["Binds"] or host.get("PublishAllPorts") or config["User"] != "10000:10000"
        or host["LogConfig"]["Type"] != "none" or set(host["CapDrop"]) != {"ALL"} or host.get("CapAdd")
        or host["SecurityOpt"] != ["no-new-privileges"] or host["IpcMode"] != "none"
        or config.get("OpenStdin") is not True or host["Memory"] != 805306368 or host["MemorySwap"] != 805306368
        or host["PidsLimit"] != 96 or set(host["Tmpfs"]) != allowed
        or any(item["Type"]!="tmpfs" or item["Destination"] not in allowed for item in info["Mounts"])
        or config.get("Healthcheck",{}).get("Test") != ["NONE"]):
        raise Blocked("container_isolation_not_verified")


def read(fd, end, cancel):
    raw=bytearray()
    while len(raw) < MAX_FRAME:
        cancel()
        remain=end-time.monotonic()
        if remain<=0:
            raise Blocked("native_deadline")
        if not select.select([fd],[],[],min(0.2,remain))[0]:
            continue
        chunk=os.read(fd,1)
        if not chunk:
            raise Blocked("native_pipe_closed")
        if chunk==b"\n":
            try:
                value=json.loads(raw)
            except (ValueError,RecursionError):
                raise Blocked("native_frame_invalid") from None
            if type(value) is not dict:
                raise Blocked("native_frame_invalid")
            return value
        raw.extend(chunk)
    raise Blocked("native_frame_limit")


def write(fd, response, end, cancel):
    data=json.dumps(response,separators=(",",":"),ensure_ascii=True).encode("ascii")+b"\n"
    if len(data)>2048:
        raise Blocked("native_reply_limit")
    view=memoryview(data)
    while view:
        cancel()
        remaining=end-time.monotonic()
        if remaining<=0:
            raise Blocked("native_deadline")
        if not select.select([], [fd], [], min(remaining,0.2))[1]:
            continue
        try:
            wrote=os.write(fd,view)
        except BlockingIOError:
            continue
        if wrote <= 0:
            raise Blocked("native_pipe_closed")
        view=view[wrote:]


def drive(child, broker, cancel, receipt, *, live=False):
    end=time.monotonic()+(160 if live else SECONDS)
    r,w=child.stdout.fileno(),child.stdin.fileno()
    os.set_blocking(w,False)
    ready=False
    for _ in range(MAX_FRAMES):
        frame=read(r,end,cancel)
        op=frame.get("op")
        if op=="ready" and not ready and set(frame)=={"op"}:
            ready=True
            receipt["native_stage"]="cli_ready"
            response={"brief":broker.prompt}
        elif ready and op=="tool_schema" and set(frame)=={"op"}:
            receipt["native_stage"]="tool_schema"
            receipt["native_tool_catalog_requests"]=receipt.get("native_tool_catalog_requests",0)+1
            response={"tools":[TOOL_SCHEMA]}
        elif ready and op=="complete" and set(frame)=={"op","request"}:
            receipt["native_stage"]="model_request"
            response=broker.complete(frame["request"])
        elif ready and op=="tool" and set(frame)=={"op","name","arguments"}:
            receipt["native_stage"]="tool_callback"
            response=broker.tool(frame["name"],frame["arguments"])
        elif ready and op=="result" and set(frame)=={"op","native_exit_zero"} and type(frame["native_exit_zero"]) is bool:
            if not frame["native_exit_zero"] or not broker.done:
                raise Blocked("native_not_complete")
            receipt["native_stage"]="native_result"
            write(w,{"accepted":True},end,cancel)
            if child.wait(timeout=4)!=0:
                raise Blocked("native_exit_unverified")
            if not select.select([r], [], [], 1)[0] or os.read(r, 1) != b"":
                raise Blocked("native_extra_frame_or_missing_eof")
            return
        else:
            raise Blocked("native_frame_invalid")
        write(w,response,end,cancel)
    raise Blocked("native_frame_budget")


def qualify_native(prep, oracle, scratch, harness, *, planner=None):
    receipt={"harness":harness,"image":HARNESSES[harness],"status":"blocked","stage":"prepare",
             "scratch_removed":False, "provider_calls":0, "owner_interventions":0}
    broker=NativeBroker(oracle,harness,planner=planner)
    started=time.monotonic()
    lease=None
    original=prep._daemon
    prep._daemon=lambda root,log: overlay(prep,root,log)
    try:
        with prep._supervise(scratch) as lease:
            base=["/usr/bin/docker","--host","unix://"+str(lease.root/"docker.sock")]
            env={"PATH":PATH,"HOME":str(lease.root/"home"),"DOCKER_CONFIG":str(lease.root/"docker-config")}
            def docker(*args):
                run=subprocess.run(base+list(args),env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL,timeout=15)
                if run.returncode:
                    raise Blocked("scratch_docker_command_failed")
                return run.stdout
            info=json.loads(docker("info","--format","{{json .}}"))
            if (info.get("Driver"),info.get("CgroupDriver"),str(info.get("CgroupVersion")))!=("overlay2","systemd","2"):
                raise Blocked("docker_isolation_not_verified")
            receipt["image_prepared"]=prep._prepare(lease,harness)["ready"]
            receipt["stage"]="native"
            ctr=docker(*docker_args(harness,live=planner is not None)).decode("ascii").strip()
            if not re.fullmatch("[a-f0-9]{64}",ctr):
                raise Blocked("container_id_invalid")
            try:
                check_container(json.loads(docker("inspect",ctr))[0],harness)
                payload=lease.root/"native_local.py"
                payload.write_bytes(PAYLOAD.read_bytes())
                payload.chmod(0o644)
                docker("cp",str(payload),ctr+":"+CWD+"/native_local.py")
                with subprocess.Popen(base+["start","--attach","--interactive",ctr],env=env,
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0) as child:
                    try:
                        drive(child,broker,lease.cancel.check,receipt,live=planner is not None)
                    finally:
                        if child.poll() is None:
                            child.kill()
                            child.wait(timeout=5)
                state=json.loads(docker("inspect",ctr))[0]["State"]
                if state["Status"]!="exited" or state["ExitCode"]!=0:
                    raise Blocked("native_exit_unverified")
            finally:
                docker("rm","--force","--volumes",ctr)
            if docker("ps","-aq").strip():
                raise Blocked("scratch_container_remains")
            receipt["status"]="verified" if broker.turn.grade()=="verified_hold" else "wrong_grade"
    except prep.PreparationError as exc:
        receipt["reason"]=exc.code
    except Blocked as exc:
        receipt["reason"]=str(exc)
    except (OSError,ValueError,TypeError,KeyError,IndexError,subprocess.SubprocessError):
        receipt["reason"]="native_adapter_blocked"
    finally:
        prep._daemon=original
        receipt.update(broker.summary(),seconds=round(time.monotonic()-started,3),
                       scratch_removed=lease is not None and not lease.root.exists() and not any(scratch.iterdir()))
    if not receipt["scratch_removed"] or "reason" in receipt:
        receipt["status"]="blocked"
    return receipt
