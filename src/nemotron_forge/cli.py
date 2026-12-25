# Nemotron-Forge CLI (`nforge`).
from __future__ import annotations

import argparse
import http.server
import json
import os
import socketserver
import sys
from pathlib import Path

from .autonomous_swe_agent import NemotronForgeAgent
from .benchmark_suite import run_autonomous_benchmark
from .compliance import NebiusComplianceGuard
from .token_factory_client import NebiusTokenFactoryClient


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def cmd_doctor(_args: argparse.Namespace) -> int:
    client = NebiusTokenFactoryClient()
    report = client.verify_connection_and_discover()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


def cmd_audit(_args: argparse.Namespace) -> int:
    audit = NebiusComplianceGuard.audit_repository(_repo_root())
    print(json.dumps(audit, indent=2, ensure_ascii=False))
    return 0 if audit["passed"] else 1


def cmd_bench(_args: argparse.Namespace) -> int:
    client = NebiusTokenFactoryClient()
    res = run_autonomous_benchmark(client=client)
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["scenarios_healed"] == res["scenarios_total"] else 1


def cmd_heal(args: argparse.Namespace) -> int:
    target = Path(args.repo).expanduser().resolve()
    if not target.is_dir():
        print(f"Hata: Hedef repo klasoru bulunamadi: {target}", file=sys.stderr)
        return 2
    agent = NemotronForgeAgent()
    outcome = agent.heal_repository(target)
    print(json.dumps(outcome, indent=2, ensure_ascii=False))
    return 0 if outcome.get("healed") else 1


def cmd_serve(args: argparse.Namespace) -> int:
    docs_dir = _repo_root() / "docs"
    os.chdir(docs_dir)
    handler = http.server.SimpleHTTPRequestHandler
    with socketserver.TCPServer(("127.0.0.1", args.port), handler) as httpd:
        print(f"[Nemotron-Forge Canli Demo] http://127.0.0.1:{args.port} aktif (Durdurmak icin Ctrl+C)")
        httpd.serve_forever()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nforge",
        description="Nemotron-Forge: Direct Nebius Token Factory & NVIDIA Nemotron Autonomous SWE Agent",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Verify direct Nebius Token Factory API & NVIDIA Nemotron catalog")
    p_doc.set_defaults(func=cmd_doctor)

    p_aud = sub.add_parser("audit", help="Run OSI Apache-2.0 & anti-router hackathon compliance audit")
    p_aud.set_defaults(func=cmd_audit)

    p_ben = sub.add_parser("bench", help="Run 3-scenario multi-file autonomous bug-healing benchmark")
    p_ben.set_defaults(func=cmd_bench)

    p_heal = sub.add_parser("heal", help="Autonomously localize and repair failing tests in a Python repo")
    p_heal.add_argument("--repo", required=True, help="Path to target Python repository")
    p_heal.set_defaults(func=cmd_heal)

    p_srv = sub.add_parser("serve", help="Start live interactive Web Command Center")
    p_srv.add_argument("--port", type=int, default=8765, help="Local HTTP port (default: 8765)")
    p_srv.set_defaults(func=cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
