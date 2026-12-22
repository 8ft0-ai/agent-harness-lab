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
CONTINUATION_PLAN = "pi32-live-approval-v2-six-untouched"
CONTINUATION_PRIOR = "ea229dec6ea6b55356fb1c03d7732d7614ac4451cf803546df2d3dd1dc16d6f1"
CONTINUATION_PLAN_DECISION = (1797912498, 450739)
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


def approval_record(path, head, sources, now=None, *, continuation=False):
    """The owner writes this locally only after separate exact live approval."""
    raw = owner_bytes(path, 8192)
    p = json.loads(raw, object_pairs_hook=unique)
    fields = dict(kind=CONTINUATION_PLAN if continuation else PLAN, candidate=head, sources=sources, mode="LIVE",
                  endpoint="https://" + HOST + PATH, model=MODEL, cells=18 if continuation else 24,
                  provider_entitlement_verified=True, credential_selector=TAG,
                  expenditure_aud=0, paid_fallback=False)
    if continuation:
        fields["prior_closeout_sha256"] = CONTINUATION_PRIOR
    if set(p) != {*fields, "not_before_utc", "expires_utc", "owner_decision_ref"} or any(
            type(p[k]) is not type(v) or p[k] != v for k, v in fields.items()):
        raise ValueError("live approval does not bind the exact candidate, free route and one-shot scope")
    if not isinstance(p["owner_decision_ref"], str) or not re.fullmatch(
            r"slack:[A-Z0-9]{6,32}:[0-9]{10}\.[0-9]{6}", p["owner_decision_ref"]):
        raise ValueError("fresh independently recorded owner decision reference required")
    if continuation:
        decision = tuple(map(int, p["owner_decision_ref"].rsplit(":", 1)[-1].split(".")))
        if not p["owner_decision_ref"].startswith("slack:C0CU7A94VK8:") or decision <= CONTINUATION_PLAN_DECISION:
            raise ValueError("a separate live decision after the continuation plan is required")
    begin, end = (datetime.strptime(p[n], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
                  for n in ("not_before_utc", "expires_utc"))
    current = now or datetime.now(timezone.utc)
    if continuation and decision[0] + decision[1] / 1_000_000 > current.timestamp():
        raise ValueError("live approval reference cannot be in the future")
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


class UnsafeResponse(ValueError):
    """Controlled relay failure. Never include upstream fields in the message."""


def reject(_=None):
    raise UnsafeResponse()


def check_strings(obj, key, depth=0):
    if depth > 24:
        reject()
    if isinstance(obj, str):
        text = obj
        for _ in range(4):
            if key in text:
                reject()
            decoded = re.sub(r"\\+u00([0-7][0-9a-fA-F])", lambda m: chr(int(m[1], 16)), text)
            if decoded == text:
                return
            text = decoded
        if key in text:
            reject()
    elif isinstance(obj, dict):
        for k, v in obj.items():
            check_strings(k, key, depth + 1)
            check_strings(v, key, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            check_strings(v, key, depth + 1)


def verify_stream(raw, key, output_cap):
    """Validate whole bounded stream before giving Pi any bytes."""
    try:
        if not raw or key.encode() in raw:
            reject()
        text = raw.decode("utf8").replace("\r\n", "\n")
        if "\r" in text or not text.endswith("\n\n"):
            reject()
        records = text[:-2].split("\n\n")
        if not 3 <= len(records) <= 131072 or records[-1] not in ("data: [DONE]", "data:[DONE]"):
            reject()
        streams = {}
        semantics = []
        finished = None
        usage = False
        delivered_id = None

        def add(labels, fragment):
            if fragment is None:
                return
            if not isinstance(fragment, str):
                reject()
            semantics.append(fragment)
            streams.setdefault(labels, []).append(fragment)

        for record in records[:-1]:
            if not record.startswith("data:") or "\n" in record or len(record) > 1024 * 1024:
                reject()
            # Reject other [DONE] records, multi-line data, duplicate keys,
            # non-JSON constants, unexpected event objects and metadata.
            p = json.loads(record[5:].strip(), object_pairs_hook=unique, parse_constant=reject)
            if not isinstance(p, dict) or set(p) - {"id", "model", "object", "created", "choices", "usage",
                                                     "system_fingerprint", "service_tier"}:
                reject()
            check_strings(p, key)
            ident = p.get("id")
            if not isinstance(ident, str) or not 0 < len(ident) <= 128 or ident != (delivered_id or ident) \
                    or p.get("object") != "chat.completion.chunk" or p.get("model") != MODEL \
                    or type(p.get("created")) is not int or p["created"] < 0 or usage:
                reject()
            delivered_id = ident
            if any(p.get(n) is not None and not isinstance(p[n], str)
                   for n in ("system_fingerprint", "service_tier")):
                reject()
            choices = p.get("choices")
            if not isinstance(choices, list) or len(choices) > 1 or (not choices and p.get("usage") is None):
                reject()
            for one in choices:
                if not isinstance(one, dict) or set(one) - {"index", "delta", "finish_reason", "logprobs"} \
                        or type(one.get("index")) is not int or one["index"] != 0 or finished is not None \
                        or one.get("logprobs") is not None:
                    reject()
                delta = one.get("delta")
                if not isinstance(delta, dict) or set(delta) - {
                        "role", "content", "reasoning", "reasoning_content", "refusal", "tool_calls"
                } or delta.get("role") not in (None, "assistant"):
                    reject()
                for part in ("content", "reasoning", "reasoning_content", "refusal"):
                    add((part,), delta.get(part))
                calls = delta.get("tool_calls")
                if calls is not None:
                    if not isinstance(calls, list) or len(calls) > 32:
                        reject()
                    for call in calls:
                        if not isinstance(call, dict) or set(call) - {"index", "id", "type", "function"} \
                                or type(call.get("index")) is not int or not 0 <= call["index"] < 32 \
                                or call.get("type") not in (None, "function"):
                            reject()
                        n = call["index"]
                        add(("tool", n, "id"), call.get("id"))
                        fn = call.get("function")
                        if fn is not None:
                            if not isinstance(fn, dict) or set(fn) - {"name", "arguments"}:
                                reject()
                            for attr in ("name", "arguments"):
                                add(("tool", n, attr), fn.get(attr))
                terminal = one.get("finish_reason")
                if terminal is not None:
                    if terminal not in ("stop", "tool_calls", "length", "content_filter"):
                        reject()
                    finished = terminal
            u = p.get("usage")
            if u is not None:
                permitted = {"prompt_tokens", "completion_tokens", "total_tokens", "cost",
                             "prompt_tokens_details", "completion_tokens_details"}
                if finished is None or not isinstance(u, dict) or set(u) - permitted:
                    reject()
                counts = [u.get(f) for f in ("prompt_tokens", "completion_tokens", "total_tokens")]
                if any(type(n) is not int or not 0 <= n <= 1_000_000 for n in counts) \
                        or counts[2] != counts[0] + counts[1] or counts[1] > output_cap \
                        or ("cost" in u and (type(u["cost"]) not in (int, float) or u["cost"] != 0)):
                    reject()
                for detail in ("prompt_tokens_details", "completion_tokens_details"):
                    if u.get(detail) is not None and (not isinstance(u[detail], dict)
                            or any(type(x) is not int or not 0 <= x <= 1_000_000 for x in u[detail].values())):
                        reject()
                prompt_detail = u.get("prompt_tokens_details") or {}
                cached = prompt_detail.get("cached_tokens", 0)
                written = prompt_detail.get("cache_write_tokens", 0)
                if cached > counts[0] or written > counts[0] - cached:
                    reject()
                usage = True
        if finished is None or not usage:
            reject()
        check_strings("".join(semantics), key)
        for label, fragments in streams.items():
            rendered = "".join(fragments)
            check_strings(rendered, key)
            if label[-1] == "arguments" and finished == "tool_calls":
                check_strings(json.loads(rendered, object_pairs_hook=unique, parse_constant=reject), key)
    except (ValueError, UnicodeError, RecursionError, TypeError, KeyError):
        # Never carry raw JSON, unexpected metadata or a credential into an exception.
        raise UnsafeResponse() from None


class Relay:
    """Exactly one sequential scoped HTTP stream per admitted request."""
    def __init__(self, cell, host_cell, breaker, key, *, factory):
        self.cell = cell
        self.host_cell = host_cell
        self.breaker = breaker
        self.key = key
        self.factory = factory
        self.counter = 0
        self.connection = None
        self.active_socket = None
        self.stopping = threading.Event()
        self.dir = TemporaryDirectory(prefix="pi32r-")
        self.socket_path = Path(self.dir.name) / "provider.sock"
        self.rows = host_cell / "relay.jsonl"
        self.server = None
        self.worker = None

    def record(self, row):
        with self.rows.open("ab") as file:
            file.write((json.dumps(row, separators=(",", ":")) + "\n").encode())
            file.flush()
            os.fsync(file.fileno())
        d = os.open(self.host_cell, os.O_RDONLY | os.O_DIRECTORY)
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
                raw = bytearray()
                while not self.stopping.is_set():
                    chunk = response.read1(8192)
                    if not chunk:
                        break
                    raw.extend(chunk)
                    if len(raw) > 16 * 1024 * 1024:
                        raise UnsafeResponse()
                if self.stopping.is_set():
                    raise UnsafeResponse()
                verify_stream(bytes(raw), self.key, self.breaker["per_request_output_tokens"])
                if self.stopping.is_set():
                    raise UnsafeResponse()
                self.record(dict(event="validated", request=ordinal))
                request.send_response(200)
                request.send_header("Content-Type", "text/event-stream")
                request.send_header("Connection", "close")
                request.send_header("Transfer-Encoding", "chunked")
                request.end_headers()
                sent_headers = True
                for i in range(0, len(raw), 8192):
                    chunk = raw[i:i + 8192]
                    request.wfile.write(format(len(chunk), "x").encode() + b"\r\n" + chunk + b"\r\n")
                self.record(dict(event="eof", request=ordinal, bytes=len(raw)))
                request.wfile.write(b"0\r\n\r\n")
                request.wfile.flush()
            finally:
                watchdog.cancel()
        except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as err:
            reason = ("blocked_response" if isinstance(err, UnsafeResponse) else
                      "timeout" if isinstance(err, TimeoutError) else "transport_or_protocol")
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
