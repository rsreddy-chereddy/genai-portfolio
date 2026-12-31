"""Loopback HTTP adapter with an OpenAI-style request shape. For local use only.

One request at a time: the in-process budget, limiter and breaker are not thread-safe.
"""
from __future__ import annotations

import hmac
import json
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

from .audit import verify
from .gateway import Gateway
from .models import Request

MAX_BODY = 1_000_000


class BadRequest(ValueError):
    pass


def parse_chat(body: dict, tenant: str) -> Request:
    """The tenant comes from the key, never from the body."""
    try:
        meta = body.get("metadata", {})
        messages = [m["content"] for m in body["messages"]]
        if not all(isinstance(m, str) for m in messages):
            raise TypeError("content must be text")
        max_tokens, temperature = body.get("max_tokens", 800), body.get("temperature", 0)
        if type(max_tokens) is not int or type(temperature) not in (int, float):
            raise TypeError("bad max_tokens or temperature")
        fields = [meta.get("user", "anonymous"), meta.get("task", "summarize"), meta.get("data_class", "internal")]
        if not all(isinstance(f, str) for f in fields):
            raise TypeError("metadata values must be text")
        return Request(tenant, fields[0], fields[1], "\n".join(messages), fields[2], max_tokens, temperature,
                       bool(meta.get("no_store", False)))
    except (AttributeError, KeyError, TypeError) as exc:
        raise BadRequest("expected messages[].content, max_tokens, temperature and metadata") from exc


def make_server(gateway: Gateway, port: int) -> HTTPServer:
    class Handler(BaseHTTPRequestHandler):
        timeout = 5                   # an idle client must not block the single worker

        def log_message(self, *args) -> None:
            pass

        def _send(self, status: int, body: dict | str) -> None:
            text = body if isinstance(body, str) else json.dumps(body)
            raw = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; version=0.0.4" if isinstance(body, str) else "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _tenant(self) -> str | None:
            key = self.headers.get("Authorization", "").removeprefix("Bearer ").encode()
            return next((t.name for t in gateway.cfg.tenants.values()
                         if hmac.compare_digest(key, t.demo_key.encode())), None)

        def do_GET(self) -> None:
            if self.path == "/healthz":
                return self._send(200, {"status": "ok", "policy_version": gateway.cfg.settings.policy_version})
            if self._tenant() is None:
                return self._send(401, {"error": {"code": "unknown_key"}})
            if self.path == "/metrics":
                return self._send(200, gateway.metrics.render())
            if self.path == "/audit/verify":
                return self._send(200, {"chain_intact": verify(gateway.audit.entries, gateway.audit.head),
                                        "records": len(gateway.audit.entries), "head": gateway.audit.head})
            self._send(404, {"error": {"code": "not_found"}})

        def do_POST(self) -> None:
            tenant = self._tenant()
            if tenant is None:
                return self._send(401, {"error": {"code": "unknown_key"}})
            if self.path != "/v1/chat/completions":
                return self._send(404, {"error": {"code": "not_found"}})
            try:
                size = int(self.headers.get("Content-Length", ""))
                if not 0 < size <= MAX_BODY:
                    return self._send(413, {"error": {"code": "bad_body_size"}})
                req = parse_chat(json.loads(self.rfile.read(size)), tenant)
            except (ValueError, RecursionError) as exc:   # BadRequest, bad JSON or encoding, deep nesting
                message = str(exc) if isinstance(exc, BadRequest) else "invalid JSON or Content-Length"
                return self._send(400, {"error": {"code": "bad_request", "message": message}})
            r = gateway.handle(req)
            info = {"request_id": r.request_id, "region": r.region, "data_class": r.data_class,
                    "cache_hit": r.cache_hit, "attempts": len(r.attempts), "latency_ms": r.latency_ms,
                    "cost_usd": r.cost_micro_usd / 1e6}
            if r.status != "ok":
                return self._send(r.http_status, {"error": {"code": r.reason}, "gateway": info})
            self._send(200, {
                "id": r.request_id, "object": "chat.completion", "model": r.model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": r.text}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": r.input_tokens, "completion_tokens": r.output_tokens,
                          "total_tokens": r.input_tokens + r.output_tokens},
                "gateway": info})

    return HTTPServer(("127.0.0.1", port), Handler)


def new_request_id() -> str:
    return f"req-{uuid.uuid4()}"
