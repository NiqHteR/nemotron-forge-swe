# Nemotron-Forge V4.2 CLI (`nforge`).
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .autonomous_swe_agent import NemotronForgeAgent
from .benchmark_suite import run_autonomous_benchmark
from .compliance import NebiusComplianceGuard
from .live_server import create_command_center_server
from .mcp_server import NemotronForgeMCPServer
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


def cmd_bench(args: argparse.Namespace) -> int:
    client = NebiusTokenFactoryClient()
    res = run_autonomous_benchmark(
        client=client,
        verify_mutations=not args.no_mutation,
        synthesize_mutation_tests=not args.no_test_synth,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
    return 0 if res["scenarios_healed"] == res["scenarios_total"] else 1


def cmd_live_verify(_args: argparse.Namespace) -> int:
    repo = _repo_root()
    client = NebiusTokenFactoryClient(ledger_path=repo / "receipts" / "nebius_provenance_ledger.jsonl")
    doc = client.verify_connection_and_discover()
    if not doc.get("live_authenticated"):
        print(json.dumps({"ok": False, "reason": "NEBIUS_API_KEY aktif degil veya dogrulanamadi", "doctor": doc}, indent=2, ensure_ascii=False))
        return 2
    bench = run_autonomous_benchmark(client=client, verify_mutations=True, synthesize_mutation_tests=True)
    out_file = repo.parent / "reports" / "live_nebius_nemotron_proof.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps({"doctor": doc, "benchmark": bench}, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "saved_proof": str(out_file), "scenarios_healed": bench["scenarios_healed"], "mutants_killed": bench["mutants_killed_total"]}, indent=2, ensure_ascii=False))
    return 0


def cmd_heal(args: argparse.Namespace) -> int:
    target = Path(args.repo).expanduser().resolve()
    if not target.is_dir():
        print(f"Hata: Hedef repo klasoru bulunamadi: {target}", file=sys.stderr)
        return 2
    agent = NemotronForgeAgent(
        verify_mutations=not args.no_mutation,
        synthesize_mutation_tests=not args.no_test_synth,
    )
    outcome = agent.heal_repository(target)
    print(json.dumps(outcome, indent=2, ensure_ascii=False))
    return 0 if outcome.get("healed") else 1


def cmd_mcp(args: argparse.Namespace) -> int:
    srv = NemotronForgeMCPServer(repo_root=_repo_root())
    if args.list_tools:
        print(json.dumps({"protocolVersion": srv.PROTOCOL_VERSION, "tools": srv.list_tools()}, indent=2, ensure_ascii=False))
        return 0
    return srv.serve_stdio()


def cmd_serve(args: argparse.Namespace) -> int:
    httpd = create_command_center_server(_repo_root(), host=args.host, port=args.port)
    print(f"[Nemotron-Forge V4.2 Full-Stack Command Center] http://{args.host}:{args.port} aktif (Ctrl+C ile durdur)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nforge",
        description="Nemotron-Forge V4.2: Direct Nebius Token Factory & NVIDIA Nemotron Autonomous SWE Agent",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_doc = sub.add_parser("doctor", help="Verify direct Nebius Token Factory API & NVIDIA Nemotron catalog")
    p_doc.set_defaults(func=cmd_doctor)

    p_aud = sub.add_parser("audit", help="Run OSI Apache-2.0, anti-router & secret-hygiene compliance audit")
    p_aud.set_defaults(func=cmd_audit)

    p_ben = sub.add_parser("bench", help="Run 10-scenario multi-file SWE + autonomous mutation-hardening benchmark")
    p_ben.add_argument("--no-mutation", action="store_true", help="Skip AST mutation verification")
    p_ben.add_argument("--no-test-synth", action="store_true", help="Skip autonomous witness test synthesis")
    p_ben.set_defaults(func=cmd_bench)

    p_lv = sub.add_parser("live-verify", help="Execute live Nebius Token Factory NVIDIA Nemotron proof benchmark")
    p_lv.set_defaults(func=cmd_live_verify)

    p_heal = sub.add_parser("heal", help="Autonomously localize, repair, and mutation-harden a Python repo")
    p_heal.add_argument("--repo", required=True, help="Path to target Python repository")
    p_heal.add_argument("--no-mutation", action="store_true", help="Skip AST mutation verification")
    p_heal.add_argument("--no-test-synth", action="store_true", help="Skip autonomous witness test synthesis")
    p_heal.set_defaults(func=cmd_heal)

    p_mcp = sub.add_parser("mcp", help="Run Model Context Protocol (MCP) JSON-RPC 2.0 Stdio Server for IDEs")
    p_mcp.add_argument("--list-tools", action="store_true", help="Print exposed MCP tool schemas and exit")
    p_mcp.set_defaults(func=cmd_mcp)

    p_srv = sub.add_parser("serve", help="Start live Full-Stack REST + Web Command Center")
    p_srv.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_srv.add_argument("--port", type=int, default=8765, help="Local HTTP port (default: 8765)")
    p_srv.set_defaults(func=cmd_serve)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
