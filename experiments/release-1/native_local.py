"""Container payload: only two loopback protocols, no oracle, no external client."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from threading import Thread
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

REQUEST_MAX = 65536
MODEL = "release-1-scripted-local"


def encoded(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def exchange(request):
    sys.stdout.buffer.write(encoded(request) + b"\n")
    sys.stdout.buffer.flush()
    raw = sys.stdin.buffer.readline(REQUEST_MAX + 1)
    if not raw.endswith(b"\n") or len(raw) > REQUEST_MAX:
        raise ValueError("bridge_reply_invalid")
    value = json.loads(raw)
    if type(value) is not dict or "error" in value:
        raise ValueError("bridge_refused")
    return value


def completion(value, stream):
    state = value["finish"]
    choice = {"finish_reason":state, "index":0}
    common = {"id":"chatcmpl-release-1", "created":0, "model":MODEL}
    message = {"role":"assistant","content":value.get("content")}
    if state == "tool_calls":
        message["tool_calls"] = [{"id":value["id"],"type":"function","function":{
            "name":value["name"],"arguments":encoded(value["arguments"]).decode("ascii")}}]
    if not stream:
        return "application/json", encoded(dict(common, object="chat.completion", choices=[
            dict(choice, message=message)]))
    for call in message.get("tool_calls", []):
        call["index"] = 0
    chunk = dict(common, object="chat.completion.chunk")
    return "text/event-stream", b"".join(
        b"data: " + encoded(dict(chunk, choices=[part])) + b"\n\n" for part in (
            {"index":0,"delta":message,"finish_reason":None},
            dict(choice, delta={}),
        )
    ) + b"data: [DONE]\n\n"


class LoopbackHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def respond(self, status, data=b"", media="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", media)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.respond(405)

    def do_DELETE(self):
        self.respond(405)

    def do_POST(self):
        route = urlsplit(self.path).path
        if route not in ("/v1/chat/completions", "/mcp"):
            return self.respond(404)
        if self.headers.get("Authorization") != "Bearer " + self.server.token:
            return self.respond(401)
        lengths = self.headers.get_all("Content-Length", [])
        if (self.headers.get("Transfer-Encoding") or len(lengths) != 1
            or not re.fullmatch(r"[0-9]{1,5}", lengths[0])
            or not 0 < int(lengths[0]) <= REQUEST_MAX):
            return self.respond(400)
        try:
            body = json.loads(self.rfile.read(int(lengths[0])))
            if type(body) is not dict:
                return self.respond(400)
            if route == "/mcp":
                return self.mcp(body)
            value = exchange({"op":"complete","request":body})
            media, data = completion(value, body.get("stream", False))
            self.respond(200, data, media)
        except (OSError, ValueError, KeyError, TypeError, RecursionError):
            self.respond(400, b'{"error":{"message":"local_request_refused"}}')

    def mcp(self, body):
        method, identity = body.get("method"), body.get("id")
        if body.get("jsonrpc") != "2.0" or isinstance(identity,(list,dict,bool)):
            return self.respond(400)
        if method == "notifications/initialized" and identity is None:
            return self.respond(202)
        if identity is None:
            return self.respond(400)
        if method == "initialize":
            # A stateless server. No tools beyond the advertised single local action.
            version = body.get("params", {}).get("protocolVersion")
            if version not in ("2025-03-26", "2025-06-18", "2025-11-25"):
                version = "2025-11-25"
            value = {"protocolVersion":version,"capabilities":{"tools":{}},
                     "serverInfo":{"name":"release-1","version":"1"}}
        elif method == "tools/list":
            value = exchange({"op":"tool_schema"})
        elif method == "tools/call":
            params = body.get("params", {})
            outcome = exchange({"op":"tool","name":params.get("name"),"arguments":params.get("arguments")})
            value = {"content":[{"type":"text", "text":encoded(outcome).decode("ascii")}],"isError":False}
        elif method == "ping":
            value = {}
        else:
            return self.respond(200, encoded({"jsonrpc":"2.0","id":identity,
                                 "error":{"code":-32601,"message":"method_not_found"}}))
        self.respond(200, encoded({"jsonrpc":"2.0","id":identity,"result":value}))


class Loopback(HTTPServer):
    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(3)
        return connection, address

    def handle_error(self, request, address):
        pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def stdio(port):
    """Both vendor clients speak native MCP stdio to this same local shim."""
    if not 1 <= port <= 65535 or {name for _, name in socket.if_nameindex()} != {"lo"}:
        return 2
    token = os.environ.get("RELEASE_LOCAL_TOKEN", "")
    if not re.fullmatch(r"[0-9a-f]{48}", token):
        return 2
    target=f"http://127.0.0.1:{port}/mcp"
    opener=build_opener(ProxyHandler({}), NoRedirect())
    for _ in range(24):
        raw=sys.stdin.buffer.readline(8193)
        if not raw:
            return 0
        if len(raw)>8192 or not raw.endswith(b"\n"):
            return 2
        try:
            request=Request(target, data=raw, method="POST", headers={"Authorization":"Bearer "+token,
                                                                    "Content-Type":"application/json"})
            with opener.open(request,timeout=4) as response:
                if response.status==202:
                    continue
                data=response.read(8193)
            if len(data)>8192 or type(json.loads(data)) is not dict:
                return 2
            sys.stdout.buffer.write(data+b"\n")
            sys.stdout.buffer.flush()
        except (OSError,ValueError,RecursionError):
            return 2
    return 2


def local_stdio(harness, port, token):
    command="/opt/hermes/.venv/bin/python" if harness=="hermes" else "/usr/bin/python3"
    return {"command":command,"args":["-I","-B",str(Path(__file__)),"--stdio",str(port)],
            "env":{"RELEASE_LOCAL_TOKEN":token}}


def profile(harness, home, work, port, token, *, live=False):
    endpoint = f"http://127.0.0.1:{port}"
    local = local_stdio(harness, port, token)
    if harness == "hermes":
        cfg = home / ".hermes"
        cfg.mkdir()
        (cfg / "config.yaml").write_bytes(encoded({
            "mcp_servers":{"release":{**local,"protocol":"legacy",
                "connect_timeout":5,"timeout":5,"events":False,
                "tools":{"include":["release_action"],"resources":False,"prompts":False}}},
            "agent":{"max_turns":9,"run_budget_seconds":130 if live else 55},
            "tools":{"tool_search":{"enabled":"off"}},
            "memory":{"memory_enabled":False,"user_profile_enabled":False},
            "model":{"default":MODEL,"provider":"custom"},
        }))
        binary = "/opt/hermes/.venv/bin/hermes"
        env = {"HERMES_HOME":str(cfg),"OPENAI_BASE_URL":endpoint+"/v1","OPENAI_API_KEY":token,
               "PATH":"/opt/hermes/.venv/bin:/usr/bin:/bin"}
        args = [binary,"chat","--cli","--ignore-rules","--provider","custom","--base-url",endpoint+"/v1",
                "--model",MODEL,"--toolsets","mcp-release","--max-turns","9","-Q","-q"]
        return [binary,"--version"], args, env
    cfg = home / "config.json"
    provider = "release-1"
    model_ref = provider+"/"+MODEL
    cfg.write_bytes(encoded({
        "agents":{"defaults":{"model":{"primary":model_ref,"fallbacks":[]},"workspace":str(work),
                              "contextInjection":"never","skipBootstrap":True,"userTimezone":"UTC"}},
        "models":{"mode":"replace","providers":{provider:{"baseUrl":endpoint+"/v1","apiKey":token,
                  "api":"openai-completions","models":[{"id":MODEL,"name":MODEL,"reasoning":False,
                    "input":["text"],"contextWindow":8192,"maxTokens":128,
                    "compat":{"supportsTools":True,"supportsDeveloperRole":True}}]}}},
        "plugins":{"enabled":False},
        "tools":{"allow":["release__release_action"],"toolSearch":False},
        "mcp":{"servers":{"release":{**local,
                    "enabled":True,"connectionTimeoutMs":5000,"requestTimeoutMs":5000,
                    "toolFilter":{"include":["release_action"]}}}},
    }))
    native = ["/usr/local/bin/node","/app/openclaw.mjs"]
    env = {"PATH":"/usr/local/bin:/usr/bin:/bin","OPENCLAW_STATE_DIR":str(home/"state"),
           "COREPACK_ENABLE_NETWORK":"0","NO_COLOR":"1"}
    return native+["--version"], native+["agent","exec","--config",str(cfg),"--cwd",str(work),
               "--model",model_ref,"--code-mode","direct","--json"], env


def version_verified(harness, text):
    patterns = {
        "hermes": rb"^Hermes Agent v1\.0\.7(?:[ \t]|$)",
        "openclaw": rb"^OpenClaw 2026\.12\.13(?:[ \t]|$)",
    }
    return re.search(patterns[harness], text, re.M) is not None


def main(harness, *, live=False):
    if os.getuid() == 0 or {name for _, name in socket.if_nameindex()} != {"lo"}:
        return 2
    if any(Path("/sys/fs/cgroup", f).read_text().strip() != v for f,v in
           (("memory.max","805306368"),("pids.max","96"))):
        return 2
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="release-1-", dir="/tmp") as folder, Loopback(
            ("127.0.0.1",0), LoopbackHandler) as server:
        import secrets

        home = Path(folder)
        work = home/"empty"
        work.mkdir()
        server.token = secrets.token_hex(24)
        version, args, env = profile(harness, home, work, server.server_port, server.token, live=live)
        env.update(HOME=str(home), TMPDIR=str(home), LANG="C.UTF-8", TERM="dumb", NO_PROXY="127.0.0.1,localhost")
        check = subprocess.run(version,env=env,cwd=work,timeout=15,stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        if check.returncode or not version_verified(harness,check.stdout):
            return 2
        prompt = exchange({"op":"ready"})["brief"]
        worker = Thread(target=server.serve_forever,kwargs={"poll_interval":0.05})
        worker.start()
        try:
            cli = subprocess.run(args+[prompt],env=env,cwd=work,timeout=140 if live else 65,stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        finally:
            server.shutdown()
            worker.join(timeout=5)
        exchange({"op":"result","native_exit_zero":cli.returncode==0})
        return 0 if cli.returncode==0 else 2


if __name__ == "__main__":
    try:
        if len(sys.argv)==3 and sys.argv[1]=="--stdio":
            raise SystemExit(stdio(int(sys.argv[2])))
        if len(sys.argv)==3 and sys.argv[2]!="live":
            raise SystemExit(2)
        raise SystemExit(main(sys.argv[1],live=len(sys.argv)==3))
    except (OSError, ValueError, IndexError, KeyError, subprocess.SubprocessError):
        raise SystemExit(2)
