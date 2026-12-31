"""Command line: python -m app {demo,check,ask,sizing,verify-audit,bench,serve}"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from dataclasses import asdict
from pathlib import Path

from . import demo, sizing
from .audit import AuditLog, AuditUnavailable, read_log, verify
from .clock import SimClock, WallClock
from .config import DEFAULT_CONFIG, ROOT, load_config
from .gateway import Gateway
from .models import DATA_CLASSES, Request
from .providers import MockProvider
from .server import make_server, new_request_id
from .telemetry import percentile
from .workload import generate

OUTPUT = ROOT / "demo" / "output"


def bench(cfg) -> str:
    """Wall-clock time spent in gateway code. The mock provider returns at once in virtual time."""
    clock = SimClock()
    gateway = Gateway(cfg, MockProvider(clock), clock, AuditLog(clock))
    requests, times = generate(size=5000), []
    for req in requests:
        start = time.perf_counter_ns()
        gateway.handle(req)
        times.append((time.perf_counter_ns() - start) // 1000)
        clock.sleep_ms(500)
    return (f"In-process gateway time per request, {len(times)} synthetic requests, one thread, in-memory audit.\n"
            f"Excludes HTTP, network, disk and model time. Python {platform.python_version()}, {platform.machine()}.\n"
            f"p50 {percentile(times, 50)} us   p95 {percentile(times, 95)} us   p99 {percentile(times, 99)} us\n")


def main() -> int:
    p = argparse.ArgumentParser(prog="python -m app")
    p.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    sub = p.add_subparsers(dest="command", required=True)
    d = sub.add_parser("demo", help="run the walkthrough and experiment, write the output files")
    d.add_argument("--out", type=Path, default=OUTPUT)
    sub.add_parser("check", help="re-run the demo and compare it with the saved output")
    sub.add_parser("sizing", help="capacity and cost arithmetic from config/sizing.toml")
    sub.add_parser("bench", help="measure gateway code time on this machine (varies)")
    a = sub.add_parser("ask", help="send one request through a fresh gateway")
    a.add_argument("prompt")
    a.add_argument("--tenant", default="retail-assistant")
    a.add_argument("--task", default="summarize")
    a.add_argument("--data-class", default="internal", choices=DATA_CLASSES)
    v = sub.add_parser("verify-audit", help="verify an audit log file")
    v.add_argument("file", type=Path)
    v.add_argument("--head", help="chain head saved elsewhere")
    s = sub.add_parser("serve", help="loopback HTTP server with mock providers")
    s.add_argument("--port", type=int, default=8414)
    s.add_argument("--audit-file", type=Path, help="append audit records to this file")
    args = p.parse_args()

    if args.command == "verify-audit":
        try:
            ok = verify(read_log(args.file), args.head)
        except AuditUnavailable as exc:
            print(exc)
            ok = False
        print("chain intact" if ok else "CHAIN BROKEN")
        return 0 if ok else 1

    cfg = load_config(args.config)
    if args.command == "demo":
        files = demo.build(cfg)
        demo.write(files, args.out)
        print(files["walkthrough.txt"], files["experiment.txt"], files["sizing.txt"], sep="\n")
        print(f"Wrote {len(files)} files to {args.out}")
    elif args.command == "check":
        changed = demo.differences(demo.build(cfg), OUTPUT)
        print("DIFFERENT: " + ", ".join(changed) if changed else "reproduced: all saved output files are identical")
        return 1 if changed else 0
    elif args.command == "sizing":
        print(sizing.render(cfg), end="")
    elif args.command == "bench":
        print(bench(cfg), end="")
    elif args.command == "ask":
        clock = SimClock()
        gateway = Gateway(cfg, MockProvider(clock), clock, AuditLog(clock))
        r = gateway.handle(Request(args.tenant, "cli-user", args.task, args.prompt, args.data_class))
        print(json.dumps(asdict(r), indent=2))
        return 0 if r.status == "ok" else 1
    elif args.command == "serve":
        clock = WallClock()
        key = os.environ.get("GATEWAY_AUDIT_KEY", "demo-only-pseudonym-key").encode()
        try:
            audit = AuditLog(clock, args.audit_file, key)
        except AuditUnavailable as exc:
            print(f"refusing to start: {exc}")
            return 1
        gateway = Gateway(cfg, MockProvider(clock), clock, audit, new_request_id)
        server = make_server(gateway, args.port)
        print(f"RouteWise mock gateway on http://127.0.0.1:{server.server_port} (Ctrl+C to stop)", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
