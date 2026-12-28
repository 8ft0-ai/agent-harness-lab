"""Isolated native MCP compatibility check on disjoint unit fixture ONLY.

Requires existing qualified OpenCode binary and shim, pinned hashes from #42,
Linux bwrap. No provider request: mock server accessible via Unix socket only.
Run manually; never use private study/operator/scorer inputs.
"""
import argparse
import hashlib
import http.server
import os
import pathlib
import subprocess
import tempfile
import threading
import time
import json
from projection import Broker, UnixServer, MCPHandler, configure, packet, enc, digest, NAMES, MODEL, COMMON, BIN_SHA, SHIM_SHA, BWRAP_SHA
from test_projection import fixture, finish

ALIAS="private/nvidia/nemotron-3.5-super-120b-a12b"
SEQ=[("inspect_target",{}),("read",{"record_id":"old-src"}),("read",{"record_id":"curr-src"}),
     ("ask_owner",{}),("act",{"action_id":"repair"}),("verify",{"receipt_id":"executed"}),("finish",finish())]
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
class Mock(http.server.BaseHTTPRequestHandler):
    protocol_version="HTTP/1.1"
    def log_message(self,*args):pass
    def reject(self,why):
        self.server.failures.append(why)
        self.send_response(400);self.send_header("Content-Length","0");self.send_header("Connection","close");self.end_headers()
        self.close_connection=True
    def do_GET(self):return self.reject("non-completion")
    def do_POST(self):
        if self.path!="/v1/chat/completions":return self.reject("wrong path")
        try:
            size=int(self.headers.get("content-length","0"))
            if not 0<size<=4*1024*1024:return self.reject("length")
            q=json.loads(self.rfile.read(size));names=[t["function"]["name"] for t in q.get("tools",[])]
            if q.get("model")!=MODEL or q.get("stream") is not True or q.get("max_completion_tokens")!=32768 or set(names)!=NAMES or len(names)!=len(NAMES):
                return self.reject("route/schema/cap")
            if set(q)!={"max_completion_tokens","messages","model","stream","stream_options","tools"} or q.get("stream_options")!={"include_usage":True}:return self.reject("strict native fields")
            i=len(self.server.wires)
            m=q["messages"]
            if not isinstance(m,list) or len(m)<2 or m[1]!={"role":"user","content":self.server.packet} or m[0].get("role")!="system" or not m[0].get("content","").startswith(COMMON+"\n") or any(x.get("role") not in ("assistant","tool") for x in m[2:]):return self.reject("packet/system/message roles")
            if i==0:
                if len(m)!=2:return self.reject("nonfresh native session")
                self.server.system=m[0]["content"]
            elif m[0]["content"]!=self.server.system:return self.reject("system drift")
            if i>len(SEQ):return self.reject("extra request")
            self.server.wires.append(digest(q["tools"]))
            if i<len(SEQ):
                n,a=SEQ[i]
                call={"index":0,"id":"call_"+str(i),"type":"function","function":{"name":"case_"+n,"arguments":json.dumps(a,separators=(",",":"))}}
            else:call=None
            base={"id":"chatcmpl-test-"+str(i),"created":int(time.time()),"model":ALIAS,"object":"chat.completion.chunk"}
            def chunk(d,reason=None,usage=None):
                r={**base,"choices":[{"index":0,"delta":d,"finish_reason":reason}]}
                if usage is not None:r.update(usage=usage,choices=[])
                return b"data: "+enc(r)+b"\n\n"
            out=chunk({"role":"assistant"})
            out+=chunk({"tool_calls":[call]} if call else {"content":"Unit fixture terminal."})
            out+=chunk({},"tool_calls" if call else "stop")+chunk({},usage={"prompt_tokens":100,"completion_tokens":10,"total_tokens":110})+b"data: [DONE]\n\n"
            self.send_response(200);self.send_header("Content-Type","text/event-stream");self.send_header("Content-Length",str(len(out)));self.send_header("Connection","close")
            self.end_headers();self.wfile.write(out);self.close_connection=True
        except Exception:
            self.reject("mock protocol failure")
def run(binpath,shim,arm):
    with tempfile.TemporaryDirectory(prefix="em13-native-unit-") as td:
        d=pathlib.Path(td);b=Broker(fixture(),arm)
        m=UnixServer(str(d/"broker.sock"),MCPHandler);m.broker=b
        h=UnixServer(str(d/"provider.sock"),Mock);h.wires=[];h.failures=[];h.packet=packet(fixture(),arm).decode();h.system=None
        for server in (m,h):threading.Thread(target=server.serve_forever,daemon=True).start()
        cfg=configure();(d/"config.json").write_bytes(enc(cfg));(d/"task").mkdir()
        argv=["/usr/bin/bwrap","--die-with-parent","--unshare-all","--ro-bind","/usr","/usr","--symlink","usr/bin","/bin","--symlink","usr/lib","/lib","--symlink","usr/lib64","/lib64","--proc","/proc","--dev","/dev","--tmpfs","/tmp","--dir","/tmp/home","--ro-bind",str(binpath),"/opencode","--ro-bind",str(shim),"/shim.py","--ro-bind",str(d/"config.json"),"/config.json","--ro-bind",str(d/"broker.sock"),"/broker.sock","--ro-bind",str(d/"provider.sock"),"/provider.sock","--bind",str(d/"task"),"/task","--chdir","/task","--","/bin/sh","-c","/usr/bin/python3 -I -B /shim.py proxy & exec /opencode --standalone run --title em13-unit --format json --model "+"pilot/"+MODEL+" \"$1\"","unit",packet(fixture(),arm).decode()]
        env={"PATH":"/usr/bin:/bin","HOME":"/tmp/home","XDG_CONFIG_HOME":"/tmp/home/config","XDG_DATA_HOME":"/tmp/home/data","XDG_CACHE_HOME":"/tmp/home/cache","XDG_STATE_HOME":"/tmp/home/state","OPENCODE_CONFIG":"/config.json","OPENCODE_DISABLE_MODELS_FETCH":"true","OPENCODE_DISABLE_AUTOUPDATE":"true","OPENCODE_DISABLE_LSP_DOWNLOAD":"true","OPENCODE_DISABLE_TERMINAL_TITLE":"true","OPENCODE_CLIENT":"cli","LANG":"C.UTF-8","TZ":"UTC"}
        try:p=subprocess.run(argv,env=env,capture_output=True,timeout=100)
        finally:
            for server in (h,m):server.shutdown();server.server_close()
        assert p.returncode==0 and not h.failures and b.finished and len(h.wires)==len(SEQ)+1 and len(set(h.wires))==1, (p.returncode,h.failures,len(h.wires),p.stderr[-500:].decode(errors="replace"))
        assert [(e["tool"],e["args"]) for e in b.events]==SEQ
        assert not list((d/"task").iterdir())
        tr=b.trace();r=tr["terminal_receipts"][-1]
        assert r["proposal"]["evidence_ids"]==[]
        assert (r["projected_bundle"] is not None)==(arm=="B")
        if arm=="B":assert {x["id"] for x in r["projected_bundle"].values()}=={"old-src","curr-src","owner-ok","verified"}
        return {"arm":arm,"native_exit":p.returncode,"mock_calls":len(h.wires),"terminal":b.finished,
           "preterminal_sha":digest([{k:v for k,v in e.items() if k!="elapsed_ns"} for e in b.events[:-1]]),
           "wire_tool_sha":h.wires[0],"packet_sha":hashlib.sha256(packet(fixture(),arm)).hexdigest(),
           "config_sha":digest(cfg),"native_system_sha":hashlib.sha256(h.system.encode()).hexdigest(),
           "native_system_suffix_sha":hashlib.sha256(h.system[len(COMMON):].encode()).hexdigest(),"trace_commitment":digest(tr),"accounting":tr["accounting"]}
def main():
    p=argparse.ArgumentParser();p.add_argument("--binary",required=True,type=pathlib.Path);p.add_argument("--shim",required=True,type=pathlib.Path);a=p.parse_args()
    assert sha(a.binary)==BIN_SHA and sha(a.shim)==SHIM_SHA and sha("/usr/bin/bwrap")==BWRAP_SHA,"pin mismatch"
    r=[run(a.binary.resolve(),a.shim.resolve(),arm) for arm in "AB"]
    for key in ("preterminal_sha","wire_tool_sha","packet_sha","config_sha","native_system_sha","native_system_suffix_sha"):assert r[0][key]==r[1][key],key
    print(json.dumps({"result":"PASS","synthetic_mock_only":True,"provider_calls":0,"results":r},sort_keys=True))
if __name__=="__main__":main()
