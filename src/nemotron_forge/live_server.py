# Zero-Dependency Full-Stack JSON REST + Static Web Command Center Server (V4.2).
from __future__ import annotations

import http.server
import json
import os
import shutil
import socketserver
import tempfile
import urllib.parse
from pathlib import Path
from typing import Any, Dict, Optional

from .autonomous_swe_agent import NemotronForgeAgent
from .benchmark_suite import run_autonomous_benchmark
from .compliance import ComplianceViolationError, NebiusComplianceGuard
from .mcp_server import NemotronForgeMCPServer
from .nemotron_router import NemotronComplexityRouter
from .token_factory_client import NebiusTokenFactoryClient


class ThreadingReuseTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def create_command_center_server(
    repo_root: Path,
    host: str = "127.0.0.1",
    port: int = 8765,
    dotenv_target: Optional[Path] = None,
) -> ThreadingReuseTCPServer:
    repo_root = repo_root.resolve()
    docs_dir = repo_root / "docs"
    ledger_path = repo_root / "receipts" / "nebius_provenance_ledger.jsonl"
    env_file = dotenv_target or (repo_root.parent / ".env")
    mcp_srv = NemotronForgeMCPServer(repo_root=repo_root)

    class ForgeRequestHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, directory=str(docs_dir), **kwargs)

        def log_message(self, fmt: str, *args: Any) -> None:
            if os.environ.get("NFORGE_QUIET_HTTP") == "1":
                return
            super().log_message(fmt, *args)

        def _send_json(self, status_code: int, payload: Dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status_code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _read_json_body(self) -> Dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            raw = self.rfile.read(min(length, 2_000_000)).decode("utf-8", errors="replace")
            return json.loads(raw) if raw.strip() else {}

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/health":
                client = NebiusTokenFactoryClient(ledger_path=ledger_path)
                ok_chain, count = client.ledger.verify_chain()
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "mode": "LIVE_PYTHON_FULLSTACK_BACKEND",
                        "version": "4.2.0",
                        "mcp_tools_count": len(mcp_srv.list_tools()),
                        "endpoint": client.base_url,
                        "api_key_present": bool(client.api_key),
                        "scout_model": client.scout_model,
                        "architect_model": client.architect_model,
                        "ledger_chain_valid": ok_chain,
                        "ledger_receipts": count,
                    },
                )
                return

            if parsed.path == "/api/mcp-tools":
                self._send_json(200, {"ok": True, "protocol": mcp_srv.PROTOCOL_VERSION, "tools": mcp_srv.list_tools()})
                return

            if parsed.path == "/api/router-profile":
                client = NebiusTokenFactoryClient(ledger_path=ledger_path)
                router = NemotronComplexityRouter(client.scout_model, client.architect_model)
                d_fast = router.select_patch_tier(1, 0, [], 1)
                d_deep = router.select_patch_tier(2, 2, ["raw_sql_fstring_interpolation"], 2)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "scout_tier": d_fast.__dict__,
                        "architect_tier": d_deep.__dict__,
                    },
                )
                return

            if parsed.path == "/api/doctor":
                client = NebiusTokenFactoryClient(ledger_path=ledger_path)
                self._send_json(200, client.verify_connection_and_discover())
                return

            if parsed.path == "/api/audit":
                self._send_json(200, NebiusComplianceGuard.audit_repository(repo_root))
                return

            if parsed.path == "/api/ledger":
                client = NebiusTokenFactoryClient(ledger_path=ledger_path)
                ok_chain, count = client.ledger.verify_chain()
                self._send_json(
                    200,
                    {
                        "chain_valid": ok_chain,
                        "total_receipts": count,
                        "recent": client.ledger.recent_entries(limit=12),
                    },
                )
                return

            super().do_GET()

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            try:
                payload = self._read_json_body()
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
                return

            if parsed.path == "/api/mcp":
                resp = mcp_srv.handle_jsonrpc_message(payload)
                self._send_json(200, resp or {"jsonrpc": "2.0", "result": "notification_ack"})
                return

            if parsed.path == "/api/validate-endpoint":
                candidate_url = str(payload.get("url", "")).strip()
                try:
                    meta = NebiusComplianceGuard.validate_endpoint(candidate_url)
                    self._send_json(200, {"ok": True, "allowed": True, **meta})
                except ComplianceViolationError as exc:
                    self._send_json(200, {"ok": True, "allowed": False, "violation": str(exc)})
                return

            if parsed.path == "/api/set-key":
                new_key = str(payload.get("api_key", "")).strip()
                if not new_key:
                    self._send_json(400, {"ok": False, "error": "api_key bos olamaz."})
                    return
                os.environ["NEBIUS_API_KEY"] = new_key
                try:
                    env_file.parent.mkdir(parents=True, exist_ok=True)
                    env_file.write_text(
                        f"NEBIUS_API_KEY={new_key}\nNEBIUS_BASE_URL=https://api.tokenfactory.nebius.com/v1\n",
                        encoding="utf-8",
                        newline="\n",
                    )
                except OSError:
                    pass
                client = NebiusTokenFactoryClient(api_key=new_key, ledger_path=ledger_path)
                doc = client.verify_connection_and_discover()
                self._send_json(200, {"ok": True, "saved_to": str(env_file), "doctor": doc})
                return

            if parsed.path == "/api/run-benchmark":
                client = NebiusTokenFactoryClient(ledger_path=ledger_path)
                bench = run_autonomous_benchmark(client=client, verify_mutations=True, synthesize_mutation_tests=True)
                self._send_json(200, {"ok": True, "benchmark": bench})
                return

            if parsed.path == "/api/heal-snippet":
                src_code = str(payload.get("source_code", "")).strip()
                test_code = str(payload.get("test_code", "")).strip()
                mod_name = str(payload.get("module_name", "target_module.py")).strip() or "target_module.py"
                if not mod_name.endswith(".py"):
                    mod_name += ".py"
                if not src_code or not test_code:
                    self._send_json(400, {"ok": False, "error": "source_code ve test_code zorunludur."})
                    return

                tmp_repo = Path(tempfile.mkdtemp(prefix="nforge_live_snippet_"))
                try:
                    (tmp_repo / "src").mkdir(parents=True, exist_ok=True)
                    (tmp_repo / "tests").mkdir(parents=True, exist_ok=True)
                    (tmp_repo / "src" / Path(mod_name).name).write_text(src_code + "\n", encoding="utf-8")
                    (tmp_repo / "tests" / f"test_{Path(mod_name).name}").write_text(test_code + "\n", encoding="utf-8")
                    client = NebiusTokenFactoryClient(ledger_path=ledger_path)
                    agent = NemotronForgeAgent(client=client, verify_mutations=True, synthesize_mutation_tests=True)
                    outcome = agent.heal_repository(tmp_repo)
                    healed_code = (tmp_repo / "src" / Path(mod_name).name).read_text(encoding="utf-8")
                    self._send_json(200, {"ok": True, "healed_source": healed_code, "outcome": outcome})
                finally:
                    shutil.rmtree(tmp_repo, ignore_errors=True)
                return

            self._send_json(404, {"ok": False, "error": f"Unknown API endpoint: {parsed.path}"})

    return ThreadingReuseTCPServer((host, port), ForgeRequestHandler)
