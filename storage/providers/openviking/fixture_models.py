"""Offline OpenAI embedding protocol fixture, not an inference/quality model.

Only loopback is bound. No clients, environment credentials, downloads or paid
tokens are used. Usage values are synthetic protocol counters, not billing.
"""

import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import secrets
import struct
import threading

DIMENSION = 8
MODEL = "fixture"


def hash_vector(value):
    """Stable, normalized eight-dimensional vector (no semantic meaning)."""
    data = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode()
    numbers = struct.unpack("<8I", hashlib.sha256(data).digest())
    vector = [(number / 0xFFFFFFFF) * 2 - 1 for number in numbers]
    norm = math.sqrt(sum(number * number for number in vector))
    return [number / norm for number in vector]


class FixtureModels:
    """Managed ThreadingHTTPServer; records shapes/counters, never input or keys."""

    def __init__(self):
        self.api_key = secrets.token_urlsafe(32)
        self.calls = []
        self.errors = []
        self.guard = threading.Lock()
        self.called = threading.Event()
        self.started = threading.Event()
        self.server = None
        self.thread = None

    @property
    def endpoint(self):
        return f"http://127.0.0.1:{self.server.server_port}/v1"

    def __enter__(self):
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                try:
                    if self.path != "/v1/embeddings":
                        raise ValueError("unsupported model route")
                    if self.headers.get("Authorization") != "Bearer " + fixture.api_key:
                        raise ValueError("invalid fixture authorization")
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 16 * 1024 * 1024:
                        raise ValueError("invalid fixture body size")
                    payload = json.loads(self.rfile.read(size))
                    if payload.get("model") != MODEL or payload.get("dimensions", DIMENSION) != DIMENSION:
                        raise ValueError("unexpected model or dimensions")
                    values = payload["input"]
                    if isinstance(values, str) or (isinstance(values, list) and values and type(values[0]) is int):
                        values = [values]
                    if not isinstance(values, list) or not values or len(values) > 4096:
                        raise ValueError("invalid embedding input batch")
                    if not all(isinstance(value, str) or (isinstance(value, list)
                               and all(type(token) is int for token in value)) for value in values):
                        raise ValueError("invalid embedding input type")
                    encoding = payload.get("encoding_format", "float")
                    if encoding not in ("float", "base64"):
                        raise ValueError("unsupported encoding format")
                    rows = []
                    for index, value in enumerate(values):
                        vector = hash_vector(value)
                        embedding = (base64.b64encode(struct.pack("<8f", *vector)).decode()
                                     if encoding == "base64" else vector)
                        rows.append({"object": "embedding", "index": index, "embedding": embedding})
                    tokens = sum(max(1, len(value)) for value in values)
                    result = {"object": "list", "model": MODEL, "data": rows,
                              "usage": {"prompt_tokens": tokens, "total_tokens": tokens}}
                    with fixture.guard:
                        fixture.calls.append({"batch": len(rows), "dimension": DIMENSION,
                                              "encoding": encoding, "synthetic_tokens": tokens})
                    fixture.called.set()
                    self.respond(200, result)
                except (ValueError, KeyError, TypeError):
                    with fixture.guard:
                        fixture.errors.append("embedding protocol rejected")
                    self.respond(400, {"error": {"message": "invalid fixture request"}})

            def respond(self, status, payload):
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True

        def serve():
            self.started.set()
            self.server.serve_forever(poll_interval=0.05)

        self.thread = threading.Thread(target=serve, daemon=True)
        self.thread.start()
        if not self.started.wait(5):
            self.__exit__(None, None, None)
            raise RuntimeError("fixture server failed to start")
        return self

    def __exit__(self, *args):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
        if self.thread is not None:
            self.thread.join(5)