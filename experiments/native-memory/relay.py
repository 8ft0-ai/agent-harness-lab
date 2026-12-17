"""Carry opaque TLS from a private network namespace to two fixed hosts."""
import contextlib
import select
import socket
import socketserver
import sys
import threading

TARGETS = {b"auth.openai.com:443", b"chatgpt.com:443"}


def tunnel(client, upstream):
    while True:
        readers = select.select([client, upstream], [], [], 90)[0]
        if not readers:
            return
        for src in readers:
            data = src.recv(65536)
            if not data:
                return
            (client if src is upstream else upstream).sendall(data)


class Host(socketserver.BaseRequestHandler):
    def handle(self):
        c = self.request
        c.settimeout(10)
        with c.makefile("rb", buffering=0) as stream:
            line = stream.readline(256).split()
            if len(line) != 3 or line[0] != b"CONNECT" or line[1] not in TARGETS:
                c.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
                return
            for _ in range(64):
                if stream.readline(4096) == b"\r\n":
                    break
            else:
                return
        with socket.create_connection((line[1].split(b":")[0].decode(),443),10) as s:
            c.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
            tunnel(c,s)


class Inside(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX) as s:
            s.connect("/relay.sock")
            with contextlib.suppress(ConnectionError, TimeoutError):
                tunnel(self.request,s)


@contextlib.contextmanager
def serve(server):
    with server:
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            yield
        finally:
            server.shutdown()
            t.join()


if __name__ == "__main__":
    import subprocess
    with serve(socketserver.ThreadingTCPServer(("127.0.0.1", 8899), Inside)):
        sys.exit(subprocess.call(sys.argv[1:]))
