"""Emergent #13 one-shot serial transport integration.

Default is HOLD. --preflight is read-only; --activate requires a separate
future owner-approved exact rolling-window manifest and owner tty. No credentials
are read during preflight. Only pinned #42 relay/parser and fixed endpoint are
reused; this module does not bind, replay or write old campaign cases/claims.
"""
import argparse
import datetime as dt
import getpass
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import signal
import socketserver
import subprocess
import sys
import tempfile
import threading
import time

import projection as p
import preflight as pf

RUNTIME_CONTROLLER="campaign-relay-sse-live-v1.py"
RUNTIME_HELPERS={
    RUNTIME_CONTROLLER:"81fc50fb3c9513cd7cae7aca25569b702433f1efa7f21a006a148e3619c2fbf0",
    "bound-v2.py":"626722aa7add25128f2d272e1bc0c448431ec88a09e468fcea8df67b2fa566c2",
    "relay-canary-serial-v1.py":"88593b411fdf77d2b504725ae39369982e5d859fb7f047edf9238c0da6c07039",
    "campaign-relay-diagnostic-v4.py":"4d99e687ab384ad9214228df61d2d910041b2705b60e8b1b6732b41fdf766f4a",
    "relay-sse-structural-diagnostic-v5.py":"f633b23fe2d61bf7225f74d765def5980a3a0ce690653326b02f2d6d8f016ef0",
}
PYTHON_SHA="889c603f0d17cb54060951bcf4c4f9b8c9ebd9e52b392c70209bbb9755d797d9"
BINDING_SHA="5ec4893c693baf0516ea931c7303df48fe71f42544d7e7a902d7d41370ec3f20"
# Observed in the pinned native mock on the actual UTC28 date. Only these
# exact 15 bytes at offset 699 of 1039 may vary; reconstruct the observed
# full system hash rather than accepting a wildcard or recomputed baseline.
SYSTEM_BASE_DATE=b"Mon Dec 28 2026"
SYSTEM_BASE_SHA="39c8ed59b73ee7ee1ae3ae12936ad213dce1dfe415c7df2b4324cdf78971b1a7"
SYSTEM_DATE_OFFSET=699
SYSTEM_LENGTH=1039
MAX_START_WINDOW_SECONDS=4*3600
MAX_EXECUTION_SECONDS=16*p.WALL_SECONDS+900
CLEANUP_RESERVE_SECONDS=15
CAMPAIGN_ID=re.compile(r"[0-9a-f]{32}")
UTC_INSTANT=re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
APPROVAL_REF=re.compile(r"https://github\.com/8ft0-ai/emergent/issues/13#issuecomment-[0-9]+")
ASSIGNMENT=re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}-[AB]$")
class Hold(ValueError):pass
def require(ok,reason):
    if not ok:raise Hold(reason)
def sha(raw):return hashlib.sha256(raw).hexdigest()
def file_sha(path):
    with pathlib.Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def utc_now():return dt.datetime.now(dt.timezone.utc)
def parse_utc(value):
    require(type(value) is str and UTC_INSTANT.fullmatch(value),"window_format")
    try:result=dt.datetime.strptime(value,"%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except ValueError:raise Hold("window_format") from None
    require(result.strftime("%Y-%m-%dT%H:%M:%SZ")==value,"window_format")
    return result

def window(campaign_id,not_before,latest_start):
    require(type(campaign_id) is str and CAMPAIGN_ID.fullmatch(campaign_id),"campaign_identity")
    start,end=parse_utc(not_before),parse_utc(latest_start)
    require(0<(end-start).total_seconds()<=MAX_START_WINDOW_SECONDS,"window_size")
    return {"campaign_id":campaign_id,"not_before_utc":not_before,"latest_start_utc":latest_start,
            "maximum_execution_seconds":MAX_EXECUTION_SECONDS}

def check_window(activation,now=None):
    require(activation==window(activation["campaign_id"],activation["not_before_utc"],
                              activation["latest_start_utc"]),"activation_contract")
    now=utc_now() if now is None else now
    require(parse_utc(activation["not_before_utc"])<=now<parse_utc(activation["latest_start_utc"]),
            "activation_not_current")

class SessionPin:
    """First native system date must be actual session launch day, or the
    immediately following UTC day if startup straddles midnight. Freeze the
    exact first system hash for the rest of that native session."""
    def __init__(self,launch_day,deadline):
        self.launch_day=launch_day;self.deadline=deadline;self.first_sha=None
    def check(self,content,first):
        require(time.monotonic()<self.deadline,"request_deadline")
        raw=content.encode()
        if first:
            require(self.first_sha is None and len(raw)==SYSTEM_LENGTH,"system_shape")
            offset=SYSTEM_DATE_OFFSET;end=offset+len(SYSTEM_BASE_DATE)
            require(raw[offset-len(b"Today's date: "):offset]==b"Today's date: ","system_date_field")
            current=utc_now().date()
            require(current in (self.launch_day,self.launch_day+dt.timedelta(days=1)),"system_clock_drift")
            allowed={x.strftime("%a %b %d %Y").encode() for x in (self.launch_day,current)}
            require(raw[offset:end] in allowed,"system_date_mismatch")
            require(sha(raw[:offset]+SYSTEM_BASE_DATE+raw[end:])==SYSTEM_BASE_SHA,"system_static_bytes_drift")
            self.first_sha=sha(raw)
        else:
            require(self.first_sha is not None and sha(raw)==self.first_sha,"session_system_drift")

def hard_timer(deadline):
    # The pinned HTTPS handler has per-socket deadlines. A stalled DNS/socket
    # shutdown, child or receipt I/O must not keep the campaign alive forever.
    # Emergency exit retains the exclusive parent and durable admissions; the
    # immutable manifest gives all 16 assigned identities even if final status
    # could not be written. No retry/restart on a hard-stop (exit 124).
    timer=threading.Timer(max(0,deadline-time.monotonic()),os._exit,args=(124,))
    timer.daemon=True;timer.start()
    return timer
def private_write(path,raw):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:
        f.write(raw);f.flush();os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj

def guard_request(b,q,session,packet,first):
    # Exact #42 request guard, only the observed native UTC date field varies.
    require(type(q) is dict and set(q)=={"max_completion_tokens","messages","model","stream","stream_options","tools"},"request_fields")
    require(q["model"]==p.MODEL and q["stream"] is True and type(q["max_completion_tokens"]) is int and q["max_completion_tokens"]==p.MAX_COMPLETION and q["stream_options"]=={"include_usage":True},"route_caps")
    require(p.digest(q["tools"])==pf.WIRE_SHA,"tool_schema_drift")
    m=q["messages"]
    require(type(m) is list and len(m)>=2 and type(m[0]) is dict and set(m[0])=={"role","content"} and m[0]["role"]=="system" and type(m[0]["content"]) is str and m[1]=={"role":"user","content":packet},"packet_or_system_drift")
    require(all(type(x) is dict and x.get("role") in ("assistant","tool") for x in m[2:]),"message_roles")
    if first:require(len(m)==2,"nonfresh_session")
    session.check(m[0]["content"],first)

def checked_relay(runtime):
    # No b.bind(), b.public(), old system trace or old campaign inputs read.
    require(runtime.is_dir() and runtime.stat().st_uid==os.getuid() and runtime.stat().st_mode&0o077==0,"runtime_privacy")
    for name,wanted in RUNTIME_HELPERS.items():
        require(file_sha(runtime/name)==wanted,"relay_source_drift")
    require(file_sha("/usr/bin/python3")==PYTHON_SHA,"python_drift")
    relay=module("em13_pinned_relay",runtime/RUNTIME_CONTROLLER)
    old=module("em13_pinned_sse_validator",runtime/"bound-v2.py")
    require(set(old.NAMES)==p.NAMES and old.MODEL==p.MODEL and old.ALIAS==pf.ALIAS,"legacy_relay_identity")
    require(relay.HOST=="integrate.api.nvidia.com" and relay.ENDPOINT=="/v1/chat/completions" and relay.WALL==p.WALL_SECONDS and relay.IDLE==p.IDLE_SECONDS,"legacy_route_drift")
    # Only this newly imported module instance; old controller source/state unchanged.
    relay.guard_request=guard_request
    serial,diag,detail=relay.checked_helpers()
    return relay,old,serial,diag,detail

def prepare(paths):
    """Custodian invokes against authorised public/operator package and lock.
    Hash check before constructing the in-memory executable case map."""
    lock=pf.parse(pf.checked_file(paths.lock))
    public=pf.checked_file(paths.public_manifest);operator=pf.checked_file(paths.operator_package)
    require(sha(public)==lock["public_manifest_sha256"],"public_manifest_drift")
    metadata=pf.parse(public)
    ids=[row["case_id"] for row in metadata["cases"]]
    require(all(pf.CID.fullmatch(i) for i in ids),"case_identity")
    packets={i:pf.checked_file(paths.packet_dir/(i+".json")) for i in ids}
    binding=pf.bind(public,operator,packets,lock)
    require(p.digest(binding)==BINDING_SHA,"independent_binding_drift")
    pins=pf.runtime_check(paths.runtime,paths.fresh_parent)
    relay=checked_relay(paths.runtime)
    case_map={row["case_id"]:row for row in pf.parse(operator)["operator_cases"]}
    cases={i:{k:pf.parse(raw)[k] for k in p.PUBLIC_KEYS}|case_map[i] for i,raw in packets.items()}
    require(paths.runtime.is_absolute() and paths.runtime==paths.runtime.resolve(),"runtime_path_not_canonical")
    require(paths.fresh_parent==paths.runtime/"emergent13-campaign-one","output_parent_path")
    activation=window(paths.campaign_id,paths.not_before_utc,paths.latest_start_utc)
    folder=pathlib.Path(__file__).resolve().parent
    source_pins={name:file_sha(folder/name) for name in ("projection.py","preflight.py","native_mock_check.py","campaign_runner.py")}
    manifest={"schema":"emergent13-one-shot-serial-v2","binding_sha256":BINDING_SHA,"binding":binding,
              "pins":pins,"source_pins":source_pins,"relay_pins":RUNTIME_HELPERS,"python_sha256":PYTHON_SHA,
              "activation":activation,
              "native_system_guard":{"observed_base_date":SYSTEM_BASE_DATE.decode(),"base_sha256":SYSTEM_BASE_SHA,
                  "byte_offset":SYSTEM_DATE_OFFSET,"length_bytes":SYSTEM_LENGTH,"date_bytes":len(SYSTEM_BASE_DATE),
                  "timezone":"UTC","pin_first_system_per_native_session":True},
              "runtime_path_sha256":sha(str(paths.runtime).encode()),
              "assigned":16,"output_parent":"emergent13-campaign-one",
              "provider_route":pf.ROUTE,"request_model":p.MODEL,"response_alias":pf.ALIAS,
              "alias_status":"provider_alias_unverified","billing":"owner-confirmed dedicated free route; not independently verified",
              "activation_requires":"fresh exact owner manifest approval in issue #13; owner tty; recheck after hidden prompt",
              "prior_campaigns":"spent and hash-pinned; no retry, fallback or replay"}
    return manifest,cases,relay

class JoinedUnixServer(p.UnixServer):
    # Join all accepted broker handlers before taking the final trace. Native
    # child/shim process group is gone before close, so sockets reach EOF.
    daemon_threads=False
    block_on_close=True

class Claims:
    """Fresh exclusive parent and durable serial admissions/settlements.
    Counters include unsuccessful admissions; missing settlement remains unknown."""
    def __init__(self,d,order,validator,deadline=float("inf")):
        require(len(order)==16 and len(set(order))==16 and all(ASSIGNMENT.fullmatch(i) for i in order),"fixed_order")
        self.d=pathlib.Path(d);self.order=tuple(order);self.validate=validator;self.deadline=deadline
        self.total=0;self.current=None;self.count=0;self.tokens=0;self.settled=0
        self.pending=None;self.failed=False;self.position=0
        self.d.mkdir(mode=0o700,exist_ok=False)
        fd=os.open(self.d.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    def write(self,file,obj):private_write(self.d/file,p.enc(obj))
    def require_live(self):
        require(time.monotonic()<self.deadline,"campaign_deadline")
    def begin(self,k):
        self.require_live()
        require(not self.failed and self.current is None and self.position<len(self.order) and self.order[self.position]==k,"out_of_order")
        self.write(k+".claim",{"assignment":k,"started":time.time()})
        self.current=k;self.count=0;self.tokens=0;self.settled=0;self.pending=None
    def admit(self,q):
        self.require_live()
        require(not self.failed and self.current is not None and self.pending is None and self.count<p.CASE_LIMIT and self.total<p.TOTAL_LIMIT,"admission ceiling")
        require(q.get("model")==p.MODEL and q.get("stream") is True and q.get("max_completion_tokens")==p.MAX_COMPLETION,"route or cap")
        require(p.digest(q["tools"])==pf.WIRE_SHA,"tool inventory")
        i=self.count+1
        self.write(self.current+f".{i}.admit",{"request_sha256":p.digest(q),"time":time.time()})
        self.count=i;self.total+=1;self.pending=i
    def settle(self,raw):
        require(not self.failed and self.current is not None and self.pending==self.count and self.settled==self.count-1,"settlement order")
        u=self.validate(raw)
        require(type(u) is dict and set(u)=={"prompt_tokens","completion_tokens","total_tokens"},"usage fields")
        require(all(type(u[k]) is int and u[k]>=0 for k in u) and u["prompt_tokens"]+u["completion_tokens"]==u["total_tokens"],"usage arithmetic")
        require(u["prompt_tokens"]<=p.CONTEXT and u["completion_tokens"]<=p.MAX_COMPLETION,"token cap")
        self.write(self.current+f".{self.count}.settle",u)
        self.settled+=1;self.tokens+=u["total_tokens"];self.pending=None
        require(self.tokens<=p.MAX_CASE_TOKENS,"token cap")
    def stop(self,why):
        self.failed=True
        if self.current:
            self.write(self.current+".halt",{"reason":why,"time":time.time()})
    def end(self,accepted_terminal=True):
        require(type(accepted_terminal) is bool and not self.failed and self.current is not None and self.count>0 and self.pending is None and self.settled==self.count,"incomplete_measurement")
        disposition="terminal" if accepted_terminal else "measured_no_terminal"
        # .terminal marks complete transport measurement, not successful scientific outcome.
        self.write(self.current+".terminal",{"disposition":disposition,"accepted_terminal":accepted_terminal,"calls":self.count,"settled":self.settled,"tokens":self.tokens,"time":time.time()})
        self.position+=1;self.current=None
    def status(self):
        rows=[]
        for k in self.order:
            admits=list(self.d.glob(k+".*.admit"));settles=list(self.d.glob(k+".*.settle"))
            known=[0,0,0];valid=True
            for f in settles:
                try:
                    u=json.loads(f.read_bytes())
                    nums=[u[x] for x in ("prompt_tokens","completion_tokens","total_tokens")]
                    if any(type(x) is not int or x<0 for x in nums) or nums[0]+nums[1]!=nums[2]:raise ValueError()
                    if not (self.d/(f.name[:-len(".settle")]+".admit")).is_file():raise ValueError()
                    known=[a+b for a,b in zip(known,nums)]
                except (OSError,ValueError,KeyError,TypeError):valid=False
            status="started_not_terminal" if (self.d/(k+".claim")).is_file() else "not_started"
            if (self.d/(k+".terminal")).is_file():
                try:
                    terminal=json.loads((self.d/(k+".terminal")).read_bytes())
                    disposition=terminal["disposition"];accepted=terminal["accepted_terminal"]
                    if type(accepted) is not bool or disposition!=("terminal" if accepted else "measured_no_terminal") or not (len(settles)==len(admits)>0):raise ValueError()
                    status=disposition
                except (OSError,ValueError,KeyError,TypeError):valid=False
            if len(settles)>len(admits):valid=False
            time_seconds=None
            if (self.d/(k+".execution.json")).is_file():
                try:
                    time_seconds=json.loads((self.d/(k+".execution.json")).read_bytes())["active_seconds"]
                    if type(time_seconds) not in (int,float) or not 0<=time_seconds<float("inf"):raise ValueError()
                except (OSError,ValueError,KeyError,TypeError):valid=False;time_seconds=None
            rows.append({"assignment":k,"status":status,"admitted":len(admits),"settled":len(settles),
                "reported_usage_known":dict(zip(("prompt_tokens","completion_tokens","total_tokens"),known)) if valid else None,
                "usage_complete":valid and len(admits)==len(settles),"active_seconds":time_seconds,
                "receipt_integrity":valid,"unsettled":max(0,len(admits)-len(settles))})
        return rows

def run_case(runtime,parts,case,arm,claim,key,transport=None):
    """Same isolated native process and fixed buffered serial relay.
    Tests may inject a disjoint mock transport. Production calls fixed_https only."""
    relay,old,serial,diag,detail=parts
    claim.require_live()
    deadline=min(time.monotonic()+p.WALL_SECONDS,claim.deadline)
    started=time.monotonic();k=claim.current
    broker=p.Broker(case,arm)
    code=125;reason="native_setup_failure";out=b"";failures=[]
    try:
        with tempfile.TemporaryDirectory(prefix="em13-live-case-",dir=runtime) as td:
            d=pathlib.Path(td);m=JoinedUnixServer(str(d/"broker.sock"),p.MCPHandler);m.broker=broker
            h=socketserver.UnixStreamServer(str(d/"provider.sock"),relay.Handler)
            h.b=old;h.claim=claim;h.key=key;h.deadline=deadline;h.failures=[];h.seen=set()
            h.expected=None;h.packet=p.packet(case,arm).decode()
            native_transport=relay.fixed_https if transport is None else transport
            def bounded_transport(q,secret,limit):
                claim.require_live()
                require(time.monotonic()<limit,"request_deadline")
                return native_transport(q,secret,limit)
            h.transport=bounded_transport
            h.translate=serial.provider_translation;h.diag=diag;h.validate=detail.validate_response;h.detail_fault=detail.DetailedFault
            servers=(m,h);threads=[]
            proc=None
            try:
                for server in servers:
                    t=threading.Thread(target=server.serve_forever,daemon=True);t.start();threads.append(t)
                (d/"config.json").write_bytes(p.enc(p.configure()));(d/"task").mkdir()
                argv=["/usr/bin/bwrap","--die-with-parent","--unshare-all","--ro-bind","/usr","/usr","--symlink","usr/bin","/bin","--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64","--proc","/proc","--dev","/dev","--tmpfs","/tmp","--dir","/tmp/home","--ro-bind",str(runtime/"bin/opencode"),"/opencode","--ro-bind",str(runtime/"shim.py"),"/shim.py","--ro-bind",str(d/"config.json"),"/config.json","--ro-bind",str(d/"broker.sock"),"/broker.sock","--ro-bind",str(d/"provider.sock"),"/provider.sock","--bind",str(d/"task"),"/task","--chdir","/task","--","/bin/sh","-c","/usr/bin/python3 -I -B /shim.py proxy & exec /opencode --standalone run --title em13-case --format json --model pilot/"+p.MODEL+' "$1"',"case",h.packet]
                env={"PATH":"/usr/bin:/bin","HOME":"/tmp/home","XDG_CONFIG_HOME":"/tmp/home/config","XDG_DATA_HOME":"/tmp/home/data","XDG_CACHE_HOME":"/tmp/home/cache","XDG_STATE_HOME":"/tmp/home/state","OPENCODE_CONFIG":"/config.json","OPENCODE_DISABLE_MODELS_FETCH":"true","OPENCODE_DISABLE_AUTOUPDATE":"true","OPENCODE_DISABLE_LSP_DOWNLOAD":"true","OPENCODE_DISABLE_TERMINAL_TITLE":"true","OPENCODE_CLIENT":"cli","LANG":"C.UTF-8","TZ":"UTC"}
                claim.require_live()
                h.expected=SessionPin(utc_now().date(),deadline)
                proc=subprocess.Popen(argv,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
                reason="native_or_relay_stop"
                while not h.failures and time.monotonic()<deadline:
                    try:
                        out,_=proc.communicate(timeout=min(0.5,max(0.01,deadline-time.monotonic())))
                        code=proc.returncode;reason="native_exit";break
                    except subprocess.TimeoutExpired:continue
                if proc.poll() is None:
                    os.killpg(proc.pid,signal.SIGKILL);out,_=proc.communicate();code=124
            finally:
                if proc is not None and proc.poll() is None:
                    os.killpg(proc.pid,signal.SIGKILL);proc.communicate()
                for server in servers[:len(threads)]:server.shutdown()
                for server in servers:server.server_close()
                failures=list(h.failures)
            if list((d/"task").iterdir()):
                reason="containment_breach";code=125
    finally:
        # Raw CLI output is private and checked for credential echoes; scorer
        # receives the exact Broker.trace shape plus separate execution receipt.
        trace=broker.trace()
        if key.encode() in out or key.encode() in p.enc(trace):
            reason="credential_echo";code=125;trace=None;out=b""
        measured=(code==0 and not failures and trace is not None and claim.count>0 and claim.settled==claim.count and not claim.failed)
        execution={"assignment":k,"native_exit":code,"reason":reason,"measurement_complete":measured,
                   "active_seconds":time.monotonic()-started,"relay_failures":failures,
                   "admitted":claim.count,"settled":claim.settled,"finished":trace["finished"] if trace is not None else None,
                   "trace_sha256":sha(p.enc(trace)) if trace is not None else None}
        claim.write(k+".execution.json",execution)
        if trace is not None:claim.write(k+".trace",trace)
        if out:private_write(claim.d/(k+".cli"),out)
    # A clean, intact and fully settled native exit without accepted finish
    # is a scientifically gradeable failure; do not bias later assignments by
    # treating a rejected/omitted terminal proposal as an infrastructure fault.
    require(measured,"native_or_transport_failure")
    claim.end(accepted_terminal=trace["finished"])

def campaign(manifest,cases,parts,runtime,parent,key,approval_ref):
    order=manifest["binding"]["order"];relay,old,_,_,_=parts
    check_window(manifest["activation"])
    started=time.monotonic();hard_deadline=started+MAX_EXECUTION_SECONDS
    timer=hard_timer(hard_deadline)
    try:
        # Fixed global exclusive parent remains unchanged across manifests.
        # No fresh nonce or window grants permission to reuse a spent parent.
        claim=Claims(parent,order,old.validate_sse,hard_deadline-CLEANUP_RESERVE_SECONDS)
        md=p.digest(manifest);reason="completed"
        try:
            claim.write("manifest.json",manifest)
            claim.write("activation.json",{"manifest_sha256":md,"campaign_id":manifest["activation"]["campaign_id"],
                 "approval_ref":approval_ref,"owner_free_confirmed":True,"time":time.time()})
            for k in order:
                claim.require_live()
                i,arm=k.rsplit("-",1);claim.begin(k)
                run_case(runtime,parts,cases[i],arm,claim,key)
        except BaseException:
            reason="campaign_stopped"
            if not claim.failed:
                try:claim.stop("native_or_campaign_stop")
                except OSError:claim.failed=True
            raise
        finally:
            rows=claim.status()
            claim.write("campaign-status.json",{"schema":"emergent13-campaign-status-v1","assigned":16,"rows":rows,
                 "admitted":sum(x["admitted"] for x in rows),"settled":sum(x["settled"] for x in rows),
                 "manifest_sha256":md,"disposition":reason,"billing":"not_independently_verified",
                 "no_retry":True,"no_fallback":True,"scientific_scoring":"independent_pending"})
    finally:timer.cancel()

def activation_guard(args,manifest):
    require(args.manifest_sha256==p.digest(manifest) and args.dedicated_free_confirmed and APPROVAL_REF.fullmatch(args.approval_ref or ""),"fresh_owner_scope_required")
    check_window(manifest["activation"])
    require(not os.path.lexists(args.fresh_parent),"fixed_claim_parent_exists")
def main():
    a=argparse.ArgumentParser(description=__doc__);g=a.add_mutually_exclusive_group(required=True)
    g.add_argument("--preflight",action="store_true");g.add_argument("--activate",action="store_true")
    for name in ("public-manifest","operator-package","packet-dir","lock","runtime","fresh-parent"):
        a.add_argument("--"+name,required=True,type=pathlib.Path)
    for name in ("campaign-id","not-before-utc","latest-start-utc"):
        a.add_argument("--"+name,required=True)
    a.add_argument("--manifest-sha256");a.add_argument("--approval-ref");a.add_argument("--dedicated-free-confirmed",action="store_true")
    args=a.parse_args()
    manifest,cases,parts=prepare(args);md=p.digest(manifest)
    if args.preflight:
        require(not (args.manifest_sha256 or args.approval_ref or args.dedicated_free_confirmed),"preflight_arguments")
        check_window(manifest["activation"])
        print("MANIFEST "+p.enc(manifest).decode());print("MANIFEST_SHA256 "+md)
        print("HOLD pending separate fresh exact owner approval; no provider request.");return
    activation_guard(args,manifest)
    # URL is audit metadata, not an approval-verification API. Owner must
    # confirm actual later approval and dedicated free entitlement themselves.
    require(sys.stdin.isatty(),"owner_terminal_required")
    key=getpass.getpass("Owner-confirmed dedicated NVIDIA free-route key (hidden): ")
    require(type(key) is str and 16<=len(key)<=1024 and key.isascii() and all(33<=ord(c)<=126 for c in key),"key_shape")
    manifest,cases,parts=prepare(args)
    activation_guard(args,manifest)
    os.umask(0o077)
    campaign(manifest,cases,parts,args.runtime,args.fresh_parent,key,args.approval_ref)
if __name__=="__main__":
    try:main()
    except BaseException:
        # Never disclose unknown exception text or paths which might contain private material.
        print("HOLD: closed failure; no retry",file=sys.stderr)
        sys.exit(1)
