"""Host-only NVIDIA relay; no credential or host network in Pi's namespace."""
import hashlib
import http.client
import http.server
import json
import os
import pwd
import re
import socket
import socketserver
import ssl
import stat
import subprocess
import threading
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

HOST = "integrate.api.nvidia.com"
PATH = "/v1/chat/completions"
MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
TAG = "harness-lab-release-1-nvidia"
PLAN = "pi32-live-approval-v1"
OWNER = "jan"
MOCK_KEY = "fixture-not-an-nvidia-credential"


def sha(b):
    return hashlib.sha256(b).hexdigest()


def owner_home():
    record = pwd.getpwnam(OWNER)
    if os.geteuid() != record.pw_uid:
        raise ValueError("use the dedicated Nexus owner account")
    return Path(record.pw_dir)


def owner_bytes(path, max_size):
    path = Path(path).absolute()
    if path.resolve() != path or path.parent.stat().st_uid != os.geteuid() or path.parent.stat().st_mode & 0o077:
        raise ValueError("approval path must be private, owner-local and not symlinked")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    try:
        s = os.fstat(fd)
        if not stat.S_ISREG(s.st_mode) or s.st_uid != os.geteuid() or s.st_mode & 0o077 or s.st_nlink != 1:
            raise ValueError("input must be an owner-only single-link file")
        data = os.read(fd, max_size + 1)
        if len(data) > max_size:
            raise ValueError("input exceeds bound")
        return data
    finally:
        os.close(fd)


def unique(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError("duplicate approval or wire key")
        d[k] = v
    return d


def approval_record(path, head, sources, now=None):
    """The owner writes this locally only after separate exact live approval."""
    raw = owner_bytes(path, 8192)
    p = json.loads(raw, object_pairs_hook=unique)
    fields = dict(kind=PLAN, candidate=head, sources=sources, mode="LIVE",
                  endpoint="https://" + HOST + PATH, model=MODEL, cells=24,
                  provider_entitlement_verified=True, credential_selector=TAG,
                  expenditure_aud=0, paid_fallback=False)
    if set(p) != {*fields, "not_before_utc", "expires_utc"} or any(
            type(p[k]) is not type(v) or p[k] != v for k, v in fields.items()):
        raise ValueError("live approval does not bind the exact candidate, free route and one-shot scope")
    begin, end = (datetime.strptime(p[n], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                  for n in ("not_before_utc", "expires_utc"))
    current = now or datetime.now(timezone.utc)
    if not (begin <= current < end) or (end - begin).total_seconds() > 8 * 3600:
        raise ValueError("live approval not current or outside maximum window")
    return sha(raw)


def load_owner_credential():
    """Call only after exact approval and durable claim; never used by qualification."""
    home = owner_home()
    encrypted = home / ".config" / "credstore.encrypted" / (TAG + ".cred")
    data = owner_bytes(encrypted, 8192)
    env = {"HOME": str(home), "XDG_RUNTIME_DIR": "/run/user/" + str(os.getuid())}
    run = subprocess.run(["/usr/bin/systemd-creds", "decrypt", "--user", "--name=" + TAG, "-", "-"],
                         input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         env=env, timeout=12, check=False)
    try:
        key = run.stdout.strip().decode("ascii")
    except UnicodeDecodeError:
        raise ValueError("dedicated credential unavailable") from None
    if run.returncode or not re.fullmatch(r"[A-Za-z0-9_.\u002d]{12,512}", key):
        raise ValueError("dedicated credential unavailable")
    return key


def https_factory(timeout):
    # No redirect handler, proxy, environment-derived destination or fallback.
    return http.client.HTTPSConnection(HOST, port=443, timeout=timeout, context=ssl.create_default_context(cafile="/etc/ssl/certs/ca-certificates.crt"))


class Relay:
    """Exactly one sequential scoped HTTP stream per admitted request."""
    def __init__(self, cell, breaker, key, factory=https_factory):
        self.cell = cell
        self.breaker = breaker
        self.key = key
        self.factory = factory
        self.counter = 0
        self.connection = None
        self.active_socket = None
        self.stopping = threading.Event()
        self.dir = TemporaryDirectory(prefix="pi32r-")
        self.socket_path = Path(self.dir.name) / "provider.sock"
        self.rows = cell / "relay.jsonl"
        self.server = None
        self.worker = None

    def record(self, row):
        with self.rows.open("ab") as file:
            file.write((json.dumps(row, separators=(",", ":")) + "\n").encode())
            file.flush()
            os.fsync(file.fileno())
        d = os.open(self.cell, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(d)
        finally:
            os.close(d)

    def admitted(self, ordinal, digest, size):
        # This pre-existing native ledger entry was fsynced before local POST.
        with (self.cell / "requests.jsonl").open() as f:
            entries = [json.loads(line, object_pairs_hook=unique) for line in f if line]
        hits = [x for x in entries if x["event"] == "admitted" and x["request"] == ordinal]
        return len(hits) == 1 and (hits[0]["requestSha256"], hits[0]["bytes"], hits[0]["reserved"]) == (
            digest, size, self.breaker["per_request_output_tokens"])

    def handle(self, request):
        request.close_connection = True
        sent_headers = False
        opened = False
        ordinal = self.counter + 1
        try:
            length_text = request.headers.get("Content-Length", "")
            if not length_text.isascii() or not length_text.isdecimal() or len(length_text) > 7:
                raise ValueError("bad_length")
            length = int(length_text)
            if not 0 < length <= self.breaker["per_request_body_bytes"] or request.path != PATH \
                    or request.headers.get("Authorization") != "Bearer synthetic-only" \
                    or request.headers.get("X-Pi32-Ordinal") != str(ordinal) \
                    or ordinal > self.breaker["per_session_requests"] or self.stopping.is_set():
                raise ValueError("bad_admission")
            payload = request.rfile.read(length)
            if len(payload) != length or not self.admitted(ordinal, sha(payload), length):
                raise ValueError("missing_native_admission")
            p = json.loads(payload, object_pairs_hook=unique)
            if p["model"] != MODEL or p["stream"] is not True or p["stream_options"]["include_usage"] is not True \
                    or p["max_tokens"] != self.breaker["per_request_output_tokens"] or p["temperature"] != 1:
                raise ValueError("bad_wire_identity")
            self.counter = ordinal
            self.record(dict(event="opened", request=ordinal, body_sha256=sha(payload)))
            opened = True
            limit = self.breaker["per_request_timeout_ms"] / 1000
            self.connection = self.factory(limit)
            watchdog = threading.Timer(limit, self.abort_connection)
            watchdog.daemon = True
            watchdog.start()
            try:
                self.connection.request("POST", PATH, body=payload, headers={
                    "Authorization": "Bearer " + self.key, "Content-Type": "application/json",
                    "Accept": "text/event-stream", "Connection": "close",
                })
                self.active_socket = self.connection.sock
                response = self.connection.getresponse()
                self.record(dict(event="http", request=ordinal, status=response.status))
                if response.status != 200:
                    # Do not expose provider response body or Location, and do not follow it.
                    request.send_response(response.status)
                    request.send_header("Connection", "close")
                    request.send_header("Content-Length", "0")
                    request.end_headers()
                    return
                content_type = response.getheader("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type != "text/event-stream":
                    raise ValueError("invalid_content_type")
                request.send_response(200)
                request.send_header("Content-Type", "text/event-stream")
                request.send_header("Connection", "close")
                request.send_header("Transfer-Encoding", "chunked")
                request.end_headers()
                sent_headers = True
                total = 0
                tail = b""
                while not self.stopping.is_set():
                    chunk = response.read1(8192)
                    if not chunk:
                        if not tail.rstrip().endswith(b"data: [DONE]"):
                            raise ValueError("missing_stream_terminal")
                        self.record(dict(event="eof", request=ordinal, bytes=total))
                        # Closing the downstream without this frame is a transport
                        # error, not a clean EOF Pi could accept as a tool turn.
                        request.wfile.write(b"0\r\n\r\n")
                        request.wfile.flush()
                        return
                    total += len(chunk)
                    tail = (tail + chunk)[-64:]
                    if total > 16 * 1024 * 1024:  # independent malformed-body guard
                        raise ValueError("response_bytes")
                    request.wfile.write(format(len(chunk), "x").encode() + b"\r\n" + chunk + b"\r\n")
                    request.wfile.flush()
            finally:
                watchdog.cancel()
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as err:
            reason = "timeout" if isinstance(err, TimeoutError) else "transport_or_protocol"
            self.stopping.set()
            self.record(dict(event="relay_error", request=ordinal, opened=opened, reason=reason))
            if not sent_headers:
                try:
                    request.send_response(502)
                    request.send_header("Connection", "close")
                    request.send_header("Content-Length", "0")
                    request.end_headers()
                except OSError:
                    pass
        finally:
            if self.connection is not None:
                self.connection.close()
                self.connection = None
                self.active_socket = None

    def abort_connection(self):
        conn = self.connection
        active = self.active_socket or (conn.sock if conn is not None else None)
        if active is not None:
            try:
                active.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def __enter__(self):
        relay = self
        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self):
                self.request.settimeout(8)
                super().setup()

            def log_message(self, *_):
                pass

            def do_POST(self):
                relay.handle(self)

        self.server = socketserver.UnixStreamServer(str(self.socket_path), Handler)
        os.chmod(self.socket_path, 0o600)
        self.worker = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.worker.start()
        return self

    def __exit__(self, *_):
        self.stopping.set()
        self.abort_connection()
        self.server.shutdown()
        self.server.server_close()
        self.worker.join()
        self.dir.cleanup()
        self.key = None
