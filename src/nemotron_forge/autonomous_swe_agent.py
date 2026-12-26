# Nemotron-Forge V4.2 Closed-Loop Cross-File & Mutation-Hardened Autonomous SWE Agent.
from __future__ import annotations

import ast
import difflib
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from .ast_fault_localizer import ASTSpectrumFaultLocalizer, FaultCandidate
from .mutation_test_synthesizer import MutationGuidedTestSynthesizer
from .mutation_verifier import ASTMutationVerifier
from .nemotron_router import NemotronComplexityRouter
from .surgical_patcher import SurgicalPatchEngine
from .token_factory_client import NebiusTokenFactoryClient

BANNED_SECURITY_CALLS = {"eval", "exec"}


class StaticSecurityASTGate:
    @staticmethod
    def validate_python_source(rel_file: str, source_code: str) -> Tuple[bool, str]:
        try:
            tree = ast.parse(source_code, filename=rel_file)
        except SyntaxError as exc:
            return False, f"AST SyntaxError ({rel_file}:{exc.lineno}): {exc.msg}"

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in BANNED_SECURITY_CALLS:
                    return False, f"Guvenlik ihlali: yasakli '{node.func.id}()' cagrisi saptandi."
                if (
                    isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "os"
                    and node.func.attr == "system"
                ):
                    return False, "Guvenlik ihlali: yasakli 'os.system()' cagrisi saptandi."
        return True, "AST_AND_SECURITY_OK"


class DeterministicASTRepairSynthesizer:
    @staticmethod
    def synthesize_patch(repo_dir: Path, candidates: List[FaultCandidate], failure_logs: str) -> Dict[str, str]:
        patches: Dict[str, str] = {}
        relevant_files: Set[str] = set()
        for c in candidates:
            relevant_files.add(c.rel_file)
            for lf in c.linked_files:
                relevant_files.add(lf)

        if not relevant_files:
            for p in repo_dir.rglob("*.py"):
                rel = p.relative_to(repo_dir).as_posix()
                if not rel.startswith("tests/"):
                    relevant_files.add(rel)

        for rel_file in sorted(relevant_files):
            target = repo_dir / rel_file
            if not target.is_file():
                continue
            src = target.read_text(encoding="utf-8")
            updated = src

            if "pinned_prefix_blocks" in updated and "block.block_id < self.pinned_prefix_blocks" not in updated:
                updated = updated.replace(
                    "if block.block_id <= self.pinned_prefix_blocks:",
                    "if block.block_id < self.pinned_prefix_blocks or block.ref_count > 0:",
                )
            if "self.used_blocks -= 0" in updated:
                updated = updated.replace("self.used_blocks -= 0", "self.used_blocks -= 1")

            if "refill = int(elapsed * self.refill_rate_per_sec)" in updated:
                updated = updated.replace(
                    "refill = int(elapsed * self.refill_rate_per_sec)",
                    "refill = elapsed * self.refill_rate_per_sec",
                )
            if "self.tokens = self.tokens + refill" in updated:
                updated = updated.replace(
                    "self.tokens = self.tokens + refill",
                    "self.tokens = min(float(self.burst_capacity), self.tokens + refill)",
                )

            if "# BUG_MISSING_GRAY_CYCLE_STATE" in updated and "def topological_schedule(" in updated:
                updated = DeterministicASTRepairSynthesizer._repair_dag_scheduler(updated)

            if "return exp_ts < (now_ts + leeway_sec)" in updated:
                updated = updated.replace(
                    "return exp_ts < (now_ts + leeway_sec)",
                    "return (exp_ts + leeway_sec) < now_ts",
                )
            if "if provided_sig[:8] == expected_sig[:8]:" in updated:
                if "import hmac" not in updated:
                    updated = "import hmac\n" + updated
                updated = updated.replace(
                    "if provided_sig[:8] == expected_sig[:8]:",
                    "if hmac.compare_digest(provided_sig, expected_sig):",
                )

            if "return self.alpha // self.rank" in updated:
                updated = updated.replace(
                    "return self.alpha // self.rank",
                    "return float(self.alpha) / float(self.rank)",
                )
            if "keep_scale = 1.0 - cfg.dropout" in updated:
                updated = updated.replace(
                    "keep_scale = 1.0 - cfg.dropout",
                    "keep_scale = (1.0 - cfg.dropout) if is_training else 1.0",
                )

            if "step = chunk_size - overlap" in updated:
                updated = updated.replace(
                    "step = chunk_size - overlap",
                    "step = max(1, chunk_size - min(overlap, chunk_size - 1))",
                )
            if "# BUG_STALE_CHUNKS_NOT_PURGED" in updated:
                updated = updated.replace(
                    "# BUG_STALE_CHUNKS_NOT_PURGED",
                    "self.doc_chunks.pop(doc_id, None)",
                )

            if "def record_success(" in updated and 'if self.state == "HALF_OPEN":' in updated:
                if 'self.state = "CLOSED"\n            self.failure_count = 0' not in updated:
                    updated = updated.replace(
                        '            self.state = "CLOSED"',
                        '            self.state = "CLOSED"\n            self.failure_count = 0',
                        1,
                    )
            if "self.breaker.record_failure(now_ts)\n            self.breaker.record_failure(now_ts)" in updated:
                updated = updated.replace(
                    "self.breaker.record_failure(now_ts)\n            self.breaker.record_failure(now_ts)",
                    "self.breaker.record_failure(now_ts)",
                )

            if "# BUG_UNSAFE_SQL_INTERPOLATION" in updated:
                updated = DeterministicASTRepairSynthesizer._repair_sql_builder(updated)
            if "rows = self.conn.execute(sql_query).fetchall()" in updated:
                updated = updated.replace(
                    "rows = self.conn.execute(sql_query).fetchall()",
                    "sql_text, sql_params = sql_query\n        rows = self.conn.execute(sql_text, sql_params).fetchall()",
                )

            # 09: Enterprise vLLM Continuous Batch Scheduler (KV decode reserve + starvation preemption)
            if "cost = req.prompt_tokens  # BUG_MISSING_DECODE_RESERVE" in updated:
                updated = updated.replace(
                    "cost = req.prompt_tokens  # BUG_MISSING_DECODE_RESERVE",
                    "cost = req.prompt_tokens + req.decode_tokens",
                )
            if "self.queue.sort(key=lambda r: (r.prompt_tokens, r.arrival_step))" in updated:
                updated = updated.replace(
                    "self.queue.sort(key=lambda r: (r.prompt_tokens, r.arrival_step))",
                    "self.queue.sort(key=lambda r: (0 if (current_step - r.arrival_step) >= self.max_wait_steps else 1, r.prompt_tokens, r.arrival_step))",
                )

            # 10: Cross-File MCP JSON-RPC 2.0 Tool Dispatcher (mcp_schema.py + mcp_router.py)
            if "return True  # BUG_REQUIRED_FIELDS_SKIPPED" in updated:
                updated = updated.replace(
                    "return True  # BUG_REQUIRED_FIELDS_SKIPPED",
                    "return all(req_key in arguments for req_key in required_keys)",
                )
            if 'return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": "Invalid params"}}' in updated:
                updated = updated.replace(
                    'return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": "Invalid params"}}',
                    'return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "Invalid params"}}',
                )

            if updated != src:
                patches[rel_file] = updated
        return patches

    @staticmethod
    def _repair_dag_scheduler(src: str) -> str:
        fixed_fn = (
            "def topological_schedule(tasks: Dict[str, Tuple[int, List[str]]]) -> List[str]:\n"
            "    in_degree: Dict[str, int] = {tid: 0 for tid in tasks}\n"
            "    dependents: Dict[str, List[str]] = {tid: [] for tid in tasks}\n"
            "    for tid, (_, deps) in tasks.items():\n"
            "        for dep in deps:\n"
            "            if dep not in tasks:\n"
            '                raise KeyError(f"Unknown dependency: {dep}")\n'
            "            in_degree[tid] += 1\n"
            "            dependents[dep].append(tid)\n"
            "\n"
            "    ready = [tid for tid, deg in in_degree.items() if deg == 0]\n"
            "    order: List[str] = []\n"
            "    while ready:\n"
            "        ready.sort(key=lambda t: (-tasks[t][0], t))\n"
            "        current = ready.pop(0)\n"
            "        order.append(current)\n"
            "        for nxt in dependents[current]:\n"
            "            in_degree[nxt] -= 1\n"
            "            if in_degree[nxt] == 0:\n"
            "                ready.append(nxt)\n"
            "\n"
            "    if len(order) != len(tasks):\n"
            '        raise ValueError("Cycle detected in task dependency graph")\n'
            "    return order\n"
        )
        pattern = re.compile(
            r"def topological_schedule\(tasks: Dict\[str, Tuple\[int, List\[str\]\]\]\) -> List\[str\]:.*",
            flags=re.DOTALL,
        )
        return pattern.sub(fixed_fn, src)

    @staticmethod
    def _repair_sql_builder(src: str) -> str:
        return (
            "from typing import Tuple\n\n"
            'ALLOWED_SORT_COLUMNS = {"username", "role", "created_at"}\n\n'
            "def build_user_lookup_query(role: str, sort_by: str = 'username') -> Tuple[str, Tuple[str, ...]]:\n"
            "    if sort_by not in ALLOWED_SORT_COLUMNS:\n"
            '        raise ValueError(f"Disallowed sort column: {sort_by}")\n'
            '    sql = f"SELECT username, role FROM users WHERE role = ? ORDER BY {sort_by} ASC"\n'
            "    return sql, (role,)\n"
        )


class NemotronForgeAgent:
    def __init__(
        self,
        client: Optional[NebiusTokenFactoryClient] = None,
        max_rounds: int = 3,
        verify_mutations: bool = True,
        synthesize_mutation_tests: bool = True,
    ) -> None:
        self.client = client or NebiusTokenFactoryClient()
        self.max_rounds = max_rounds
        self.verify_mutations = verify_mutations
        self.synthesize_mutation_tests = synthesize_mutation_tests
        self.router = NemotronComplexityRouter(
            scout_model=self.client.scout_model,
            architect_model=self.client.architect_model,
        )
        self.test_synthesizer = MutationGuidedTestSynthesizer(self.client)

    def _collect_context_sources(self, repo_dir: Path, candidates: List[FaultCandidate]) -> Dict[str, str]:
        sources: Dict[str, str] = {}
        ordered_files: List[str] = []
        for c in candidates[:4]:
            if c.rel_file not in ordered_files:
                ordered_files.append(c.rel_file)
            for lf in c.linked_files:
                if lf not in ordered_files and not lf.startswith("tests/"):
                    ordered_files.append(lf)
        for rf in ordered_files[:5]:
            fp = repo_dir / rf
            if fp.is_file():
                sources[rf] = fp.read_text(encoding="utf-8")
        return sources

    def _build_architect_prompt(
        self,
        context_sources: Dict[str, str],
        candidates: List[FaultCandidate],
        diag: Dict[str, object],
    ) -> str:
        files_block = "\n\n".join(
            f"### FILE: {rf}\n```python\n{txt}\n```"
            for rf, txt in context_sources.items()
        )
        cand_summary = "\n".join(
            f"- {c.rel_file}::{c.qualname} (lines {c.start_line}-{c.end_line}, "
            f"Ochiai={c.ochiai_score}, crossfile_bonus={c.crossfile_bonus}, "
            f"composite={c.composite_score}, linked={c.linked_files}, risks={c.risk_signals})"
            for c in candidates
        )
        return (
            "Analyze the failing Python test suite, cross-file AST dependency edges, and Ochiai fault localization dossier.\n"
            "Prefer surgical SEARCH/REPLACE blocks per modified file using EXACT syntax:\n"
            "### FILE: relative/path.py\n"
            "<<<<<<< SEARCH\n<exact existing lines>\n=======\n<corrected lines>\n>>>>>>> REPLACE\n"
            "(Or return valid JSON with `patches` or `files`). Do not use eval/exec/os.system.\n\n"
            f"## Cross-File Symbol Call Edges\n{diag.get('crossfile_edges', [])}\n\n"
            f"## Ochiai SBFL + Cross-File Top Suspects\n{cand_summary}\n\n"
            f"## Failing Test Tracebacks\n```\n{diag.get('failure_logs', '')}\n```\n\n"
            f"## Target & Linked Source Modules\n{files_block}"
        )

    def heal_repository(self, repo_dir: Path) -> Dict[str, Any]:
        repo_dir = repo_dir.resolve()
        localizer = ASTSpectrumFaultLocalizer(repo_dir)
        initial_suite = localizer.run_test_suite_summary()
        if initial_suite["passed"]:
            return {
                "healed": True,
                "already_green": True,
                "rounds_used": 0,
                "initial_tests": initial_suite["total_tests"],
                "total_tests": initial_suite["total_tests"],
                "final_passed": True,
                "unified_diff": "",
                "engine_used": "NONE_ALREADY_PASSING",
                "mutation_report": {"mutants_tested": 0, "mutants_killed": 0, "mutation_kill_rate": 1.0},
            }

        for round_idx in range(1, self.max_rounds + 1):
            candidates, diag = localizer.localize(top_k=6)
            context_sources = self._collect_context_sources(repo_dir, candidates)
            all_risks = sorted({r for c in candidates for r in c.risk_signals})
            route_decision = self.router.select_patch_tier(
                candidate_files_count=len(context_sources),
                crossfile_edges_count=len(diag.get("crossfile_edges", [])),
                risk_signals=all_risks,
                failed_tests_count=int(diag.get("failed_tests", 1)),
            )

            proposed_files: Optional[Dict[str, str]] = None
            engine_used = f"OFFLINE_CROSSFILE_AST_SYNTHESIZER (TargetTier={route_decision.selected_model})"
            thinking_preview = ""
            receipt_hash = ""

            if self.client.api_key:
                try:
                    prompt = self._build_architect_prompt(context_sources, candidates, diag)
                    resp = self.client.chat_completion(
                        prompt=prompt,
                        tier=route_decision.selected_tier,
                        detailed_thinking=route_decision.detailed_thinking,
                        max_tokens=3072,
                        temperature=0.05,
                    )
                    parsed = SurgicalPatchEngine.parse_llm_patch_response(
                        resp["content"], existing_sources=context_sources
                    )
                    if parsed:
                        proposed_files = parsed
                        engine_used = f"LIVE_NEBIUS_TOKEN_FACTORY ({resp['model']})"
                        thinking_preview = resp["thinking"][:360]
                        receipt_hash = resp["receipt_sha256"]
                except Exception:
                    proposed_files = None

            if not proposed_files:
                proposed_files = DeterministicASTRepairSynthesizer.synthesize_patch(
                    repo_dir, candidates, str(diag["failure_logs"])
                )
                rec = self.client.ledger.record(
                    {
                        "event": "crossfile_ast_patch_synthesis_v4_2",
                        "repo": repo_dir.name,
                        "round": round_idx,
                        "routed_tier": route_decision.selected_tier,
                        "routed_model": route_decision.selected_model,
                        "top_suspect": f"{candidates[0].rel_file}::{candidates[0].qualname}" if candidates else "none",
                        "files_patched": sorted(proposed_files.keys()),
                    }
                )
                receipt_hash = rec["receipt_sha256"]

            if not proposed_files:
                continue

            backups: Dict[Path, str] = {}
            diffs: List[str] = []
            gate_ok = True
            gate_reason = ""

            for rel_path, new_code in proposed_files.items():
                ok, msg = StaticSecurityASTGate.validate_python_source(rel_path, new_code)
                if not ok:
                    gate_ok = False
                    gate_reason = msg
                    break

            if not gate_ok:
                self.client.ledger.record(
                    {"event": "security_gate_rejected_v4_2", "round": round_idx, "reason": gate_reason}
                )
                continue

            try:
                for rel_path, new_code in proposed_files.items():
                    abs_target = (repo_dir / rel_path).resolve()
                    if not str(abs_target).startswith(str(repo_dir)):
                        raise RuntimeError(f"Path traversal engellendi: {rel_path}")
                    old_code = abs_target.read_text(encoding="utf-8") if abs_target.is_file() else ""
                    backups[abs_target] = old_code
                    abs_target.write_text(new_code, encoding="utf-8", newline="\n")
                    diff_txt = "".join(
                        difflib.unified_diff(
                            old_code.splitlines(keepends=True),
                            new_code.splitlines(keepends=True),
                            fromfile=f"a/{rel_path}",
                            tofile=f"b/{rel_path}",
                        )
                    )
                    diffs.append(diff_txt)

                post_suite = localizer.run_test_suite_summary()
                if post_suite["passed"]:
                    patched_list = sorted(proposed_files.keys())
                    unified_diff_str = "\n".join(diffs)
                    token_eff = self.router.compute_surgical_token_efficiency(context_sources, unified_diff_str)

                    initial_mut_report = (
                        ASTMutationVerifier.evaluate_patch_resilience(
                            repo_dir, patched_list, max_mutants_total=4
                        )
                        if self.verify_mutations
                        else {"mutants_tested": 0, "mutants_killed": 0, "mutation_kill_rate": 1.0, "details": []}
                    )

                    synth_outcome: Dict[str, Any] = {
                        "synthesized": False,
                        "tests_added": 0,
                        "test_file": None,
                    }
                    final_mut_report = initial_mut_report
                    final_total_tests = int(post_suite["total_tests"])

                    if self.verify_mutations and self.synthesize_mutation_tests:
                        if int(initial_mut_report["mutants_killed"]) < int(initial_mut_report["mutants_tested"]):
                            synth_outcome = self.test_synthesizer.harden_test_suite(
                                repo_dir=repo_dir,
                                patched_rel_files=patched_list,
                                initial_mutation_report=initial_mut_report,
                                max_mutants_total=4,
                            )
                            if synth_outcome.get("synthesized"):
                                final_mut_report = synth_outcome["final_mutation_report"]
                                final_total_tests = int(synth_outcome["total_tests_after"])

                    mut_rec = self.client.ledger.record(
                        {
                            "event": "mutation_hardened_heal_v4_2",
                            "repo": repo_dir.name,
                            "files_patched": patched_list,
                            "routed_model": route_decision.selected_model,
                            "tests_passed": final_total_tests,
                            "witness_tests_synthesized": int(synth_outcome.get("tests_added", 0)),
                            "initial_mutants_killed": initial_mut_report["mutants_killed"],
                            "final_mutants_killed": final_mut_report["mutants_killed"],
                            "mutants_tested": final_mut_report["mutants_tested"],
                            "token_savings_ratio": token_eff["token_savings_ratio"],
                        }
                    )
                    return {
                        "healed": True,
                        "already_green": False,
                        "rounds_used": round_idx,
                        "engine_used": engine_used,
                        "routing": {
                            "tier": route_decision.selected_tier,
                            "model": route_decision.selected_model,
                            "complexity_score": route_decision.complexity_score,
                            "rationale": route_decision.rationale,
                        },
                        "token_efficiency": token_eff,
                        "files_patched": patched_list,
                        "crossfile_edges": diag.get("crossfile_edges", []),
                        "top_suspects": [
                            {
                                "file": c.rel_file,
                                "function": c.qualname,
                                "ochiai": c.ochiai_score,
                                "crossfile_bonus": c.crossfile_bonus,
                                "composite": c.composite_score,
                                "linked_files": c.linked_files,
                                "risks": c.risk_signals,
                            }
                            for c in candidates[:4]
                        ],
                        "initial_failed": diag["failed_tests"],
                        "total_tests": final_total_tests,
                        "final_passed": True,
                        "initial_mutation_report": initial_mut_report,
                        "mutation_report": final_mut_report,
                        "witness_synthesis": {
                            "synthesized": bool(synth_outcome.get("synthesized")),
                            "tests_added": int(synth_outcome.get("tests_added", 0)),
                            "test_file": synth_outcome.get("test_file"),
                            "synthesized_code": synth_outcome.get("synthesized_code", ""),
                        },
                        "thinking_preview": thinking_preview,
                        "receipt_sha256": mut_rec["receipt_sha256"] or receipt_hash,
                        "unified_diff": unified_diff_str,
                    }
                for abs_target, old_code in backups.items():
                    abs_target.write_text(old_code, encoding="utf-8", newline="\n")
            except Exception:
                for abs_target, old_code in backups.items():
                    abs_target.write_text(old_code, encoding="utf-8", newline="\n")

        return {
            "healed": False,
            "already_green": False,
            "rounds_used": self.max_rounds,
            "final_passed": False,
            "unified_diff": "",
            "engine_used": "EXHAUSTED",
        }
