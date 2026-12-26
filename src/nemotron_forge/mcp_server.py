# Native Model Context Protocol (MCP) JSON-RPC 2.0 Stdio & HTTP Server for Nemotron-Forge V4.2.
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .ast_fault_localizer import ASTSpectrumFaultLocalizer
from .autonomous_swe_agent import NemotronForgeAgent
from .compliance import ComplianceViolationError, NebiusComplianceGuard
from .mutation_verifier import ASTMutationVerifier
from .token_factory_client import NebiusTokenFactoryClient


class NemotronForgeMCPServer:
    PROTOCOL_VERSION = "2024-11-05"

    def __init__(self, repo_root: Optional[Path] = None) -> None:
        self.repo_root = (repo_root or Path(__file__).resolve().parents[2]).resolve()
        self.ledger_path = self.repo_root / "receipts" / "nebius_provenance_ledger.jsonl"

    @staticmethod
    def list_tools() -> List[Dict[str, Any]]:
        return [
            {
                "name": "nebius_compliance_check",
                "description": "Validates that an inference endpoint & model comply with Direct Nebius Token Factory / Nebius AI Cloud rules.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "base_url": {"type": "string"},
                        "model_id": {"type": "string"},
                    },
                    "required": ["base_url", "model_id"],
                },
            },
            {
                "name": "crossfile_fault_localize",
                "description": "Runs Ochiai SBFL + Cross-File AST Import/Call-Graph propagation on a Python repository.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "repo_path": {"type": "string"},
                        "top_k": {"type": "integer", "default": 5},
                    },
                    "required": ["repo_path"],
                },
            },
            {
                "name": "autonomous_repo_heal",
                "description": "Autonomously localizes bugs, synthesizes surgical patches, verifies tests, and synthesizes mutation-killing witness tests.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "repo_path": {"type": "string"},
                        "synthesize_mutation_tests": {"type": "boolean", "default": True},
                    },
                    "required": ["repo_path"],
                },
            },
            {
                "name": "mutation_resilience_audit",
                "description": "Injects targeted AST operator/boundary/contract mutants into Python files to audit test-suite kill rate.",
                "inputSchema": {
                    "type": "object",
                    "properties": {
                        "repo_path": {"type": "string"},
                        "rel_files": {"type": "array", "items": {"type": "string"}},
                    },
                    "required": ["repo_path", "rel_files"],
                },
            },
            {
                "name": "verify_provenance_ledger",
                "description": "Verifies the SHA-256 hash-chained Nebius Token Factory inference and repair receipt ledger.",
                "inputSchema": {
                    "type": "object",
                    "properties": {"limit": {"type": "integer", "default": 5}},
                },
            },
        ]

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        if name == "nebius_compliance_check":
            base_url = str(arguments.get("base_url", ""))
            model_id = str(arguments.get("model_id", ""))
            try:
                ep = NebiusComplianceGuard.validate_endpoint(base_url)
                md = NebiusComplianceGuard.validate_model(model_id)
                res = {"compliant": True, "endpoint": ep, "model": md}
            except ComplianceViolationError as exc:
                res = {"compliant": False, "violation": str(exc)}
            return {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": False}

        if name == "crossfile_fault_localize":
            target = Path(str(arguments.get("repo_path", ""))).expanduser().resolve()
            top_k = int(arguments.get("top_k", 5))
            loc = ASTSpectrumFaultLocalizer(target)
            cands, diag = loc.localize(top_k=top_k)
            payload = {
                "failed_tests": diag["failed_tests"],
                "total_tests": diag["total_tests"],
                "crossfile_edges": diag["crossfile_edges"],
                "suspects": [
                    {
                        "file": c.rel_file,
                        "function": c.qualname,
                        "ochiai": c.ochiai_score,
                        "crossfile_bonus": c.crossfile_bonus,
                        "composite": c.composite_score,
                        "linked_files": c.linked_files,
                    }
                    for c in cands
                ],
            }
            return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}], "isError": False}

        if name == "autonomous_repo_heal":
            target = Path(str(arguments.get("repo_path", ""))).expanduser().resolve()
            synth_flag = bool(arguments.get("synthesize_mutation_tests", True))
            client = NebiusTokenFactoryClient(ledger_path=self.ledger_path)
            agent = NemotronForgeAgent(client=client, verify_mutations=True, synthesize_mutation_tests=synth_flag)
            outcome = agent.heal_repository(target)
            return {"content": [{"type": "text", "text": json.dumps(outcome, ensure_ascii=False)}], "isError": not outcome.get("healed", False)}

        if name == "mutation_resilience_audit":
            target = Path(str(arguments.get("repo_path", ""))).expanduser().resolve()
            rel_files = [str(x) for x in (arguments.get("rel_files") or [])]
            rep = ASTMutationVerifier.evaluate_patch_resilience(target, rel_files, max_mutants_total=4)
            return {"content": [{"type": "text", "text": json.dumps(rep, ensure_ascii=False)}], "isError": False}

        if name == "verify_provenance_ledger":
            limit = int(arguments.get("limit", 5))
            client = NebiusTokenFactoryClient(ledger_path=self.ledger_path)
            valid, total = client.ledger.verify_chain()
            rep = {"chain_valid": valid, "total_receipts": total, "recent": client.ledger.recent_entries(limit=limit)}
            return {"content": [{"type": "text", "text": json.dumps(rep, ensure_ascii=False)}], "isError": not valid}

        raise KeyError(f"Unknown MCP tool: {name}")

    def handle_jsonrpc_message(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return {"jsonrpc": "2.0", "id": msg.get("id") if isinstance(msg, dict) else None, "error": {"code": -32600, "message": "Invalid JSON-RPC 2.0 Request"}}

        method = str(msg.get("method", ""))
        req_id = msg.get("id")
        params = msg.get("params") or {}

        if req_id is None and method.startswith("notifications/"):
            return None

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": "nemotron-forge-swe-mcp", "version": "4.2.0"},
                },
            }

        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}

        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": self.list_tools()}}

        if method == "tools/call":
            if not isinstance(params, dict) or "name" not in params:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "Missing tool name in params"}}
            t_name = str(params["name"])
            raw_args = params.get("arguments", {})
            if raw_args is not None and not isinstance(raw_args, dict):
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "Tool arguments must be a JSON object"}}
            t_args = raw_args or {}
            try:
                res = self.call_tool(t_name, t_args)
                return {"jsonrpc": "2.0", "id": req_id, "result": res}
            except KeyError as exc:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": str(exc)}}
            except Exception as exc:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": str(exc)}}

        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}

    def serve_stdio(self) -> int:
        for raw_line in sys.stdin:
            line = raw_line.strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                resp = self.handle_jsonrpc_message(req)
            except Exception as exc:
                resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": f"Parse error: {exc}"}}
            if resp is not None:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
        return 0
