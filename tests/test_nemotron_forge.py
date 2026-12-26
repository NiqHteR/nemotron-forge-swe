# 36 Comprehensive Unit, Cross-File, Surgical Patch, AST Mutation, REST API & E2E SWE Tests (V2.0).
from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from nemotron_forge.ast_fault_localizer import ASTSpectrumFaultLocalizer, compute_ochiai
from nemotron_forge.autonomous_swe_agent import NemotronForgeAgent, StaticSecurityASTGate
from nemotron_forge.benchmark_suite import materialize_benchmark_scenarios, run_autonomous_benchmark
from nemotron_forge.cli import build_parser
from nemotron_forge.compliance import ComplianceViolationError, NebiusComplianceGuard
from nemotron_forge.crossfile_dependency_graph import CrossFileDependencyAnalyzer
from nemotron_forge.live_server import create_command_center_server
from nemotron_forge.mutation_verifier import ASTMutationVerifier
from nemotron_forge.surgical_patcher import SurgicalPatchEngine, SurgicalPatchError
from nemotron_forge.token_factory_client import (
    NebiusTokenFactoryClient,
    ProvenanceLedger,
    extract_nemotron_thinking,
)


class TestNemotronForgeV2Suite(unittest.TestCase):
    REPO_ROOT = Path(__file__).resolve().parents[1]

    # --- 01..08: Compliance & Anti-Router ---
    def test_01_root_apache2_license_and_v2_files_exist(self):
        audit = NebiusComplianceGuard.audit_repository(self.REPO_ROOT)
        self.assertTrue(audit["passed"], msg=f"Audit failed: {audit}")
        self.assertEqual(audit["osi_license"], "Apache-2.0")

    def test_02_official_nebius_token_factory_url_accepted(self):
        meta = NebiusComplianceGuard.validate_endpoint("https://api.tokenfactory.nebius.com/v1")
        self.assertEqual(meta["mode"], "DIRECT_NEBIUS_TOKEN_FACTORY")

    def test_03_official_nebius_studio_url_accepted(self):
        meta = NebiusComplianceGuard.validate_endpoint("https://api.studio.nebius.com/v1/")
        self.assertEqual(meta["normalized_base_url"], "https://api.studio.nebius.com/v1")

    def test_04_nebius_ai_cloud_gpu_endpoint_accepted(self):
        meta = NebiusComplianceGuard.validate_endpoint("https://nim-cluster.eu-north1.nebius.cloud/v1")
        self.assertEqual(meta["mode"], "NEBIUS_AI_CLOUD_DEDICATED_GPU")

    def test_05_openrouter_strictly_blocked(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.validate_endpoint("https://openrouter.ai/api/v1")

    def test_06_together_groq_fireworks_litellm_blocked(self):
        for bad in (
            "https://api.together.xyz/v1",
            "https://api.groq.com/openai/v1",
            "https://api.fireworks.ai/inference/v1",
            "https://litellm-proxy.example.org/v1",
        ):
            with self.assertRaises(ComplianceViolationError):
                NebiusComplianceGuard.validate_endpoint(bad)

    def test_07_http_downgrade_on_token_factory_blocked(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.validate_endpoint("http://api.tokenfactory.nebius.com/v1")

    def test_08_proxy_response_headers_blocked(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.inspect_response_headers({"X-OpenRouter-Provider": "Nebius"})

    # --- 09..13: NVIDIA Nemotron Models & Thinking ---
    def test_09_nvidia_nemotron_ultra_253b_accepted(self):
        m = NebiusComplianceGuard.validate_model("nvidia/Llama-3_1-Nemotron-Ultra-253B-v1")
        self.assertEqual(m["tier"], "DEEP_ARCHITECT")

    def test_10_nvidia_nemotron_super_49b_accepted(self):
        m = NebiusComplianceGuard.validate_model("nvidia/Llama-3_3-Nemotron-Super-49B-v1")
        self.assertEqual(m["tier"], "FAST_SCOUT")

    def test_11_closed_proprietary_models_blocked(self):
        for closed in ("gpt-4o", "claude-3-5-sonnet", "gemini-2.5-pro"):
            with self.assertRaises(ComplianceViolationError):
                NebiusComplianceGuard.validate_model(closed)

    def test_12_non_nvidia_model_rejected(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.validate_model("meta-llama/Meta-Llama-3-8B")

    def test_13_nemotron_think_tag_extraction(self):
        raw = '<think>Analyze leeway sign.</think>\n{"files": {}}'
        think, out = extract_nemotron_thinking(raw)
        self.assertEqual(think, "Analyze leeway sign.")
        self.assertEqual(out, '{"files": {}}')

    # --- 14..17: Provenance Ledger & Security Gate ---
    def test_14_provenance_ledger_hash_chain_and_recent(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_ledger_"))
        try:
            ledger = ProvenanceLedger(tmp / "chain.jsonl")
            ledger.record({"step": 1})
            ledger.record({"step": 2})
            ok, count = ledger.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(count, 2)
            self.assertEqual(len(ledger.recent_entries(limit=5)), 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_15_provenance_ledger_detects_tampering(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_tamper_"))
        try:
            lp = tmp / "chain.jsonl"
            ledger = ProvenanceLedger(lp)
            ledger.record({"step": 1})
            lp.write_text(lp.read_text(encoding="utf-8").replace('"step": 1', '"step": 99'), encoding="utf-8")
            ok, _ = ledger.verify_chain()
            self.assertFalse(ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_16_security_ast_gate_blocks_eval_and_os_system(self):
        self.assertFalse(StaticSecurityASTGate.validate_python_source("a.py", "eval('1')\n")[0])
        self.assertFalse(StaticSecurityASTGate.validate_python_source("b.py", "import os\nos.system('ls')\n")[0])

    def test_17_security_ast_gate_catches_syntax_error(self):
        ok, msg = StaticSecurityASTGate.validate_python_source("broken.py", "def f(:\n    pass\n")
        self.assertFalse(ok)
        self.assertIn("SyntaxError", msg)

    # --- 18..23: Cross-File Dependency Graph & Ochiai Propagation ---
    def test_18_ochiai_formula_exact_values(self):
        self.assertAlmostEqual(compute_ochiai(n_ef=3, n_nf=0, n_ep=0), 1.0, places=6)
        self.assertEqual(compute_ochiai(n_ef=0, n_nf=3, n_ep=2), 0.0)

    def test_19_crossfile_graph_detects_jwt_imports_and_call_edges(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_cf_"))
        try:
            scenarios = materialize_benchmark_scenarios(tmp)
            s4 = scenarios[3]  # 04_crossfile_jwt_auth_middleware
            graph = CrossFileDependencyAnalyzer.build_graph(s4)
            self.assertIn("src/token_codec.py", graph.file_imports.get("src/auth_guard.py", []))
            self.assertIn(
                ("src/auth_guard.py::verify_bearer_token", "src/token_codec.py::is_token_expired"),
                graph.symbol_edges,
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_20_crossfile_localization_links_partner_modules(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_cfloc_"))
        try:
            s5 = materialize_benchmark_scenarios(tmp)[4]  # 05_crossfile_lora_tensor_router
            loc = ASTSpectrumFaultLocalizer(s5)
            cands, diag = loc.localize(top_k=5)
            self.assertGreaterEqual(diag["failed_tests"], 1)
            files_found = {c.rel_file for c in cands}
            self.assertIn("src/adapter_merger.py", files_found)
            self.assertIn("src/lora_config.py", files_found)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_21_surgical_patcher_applies_search_replace_fenced_blocks(self):
        existing = {"src/math_mod.py": "def add(a, b):\n    return a - b\n"}
        llm_out = (
            "### FILE: src/math_mod.py\n"
            "<<<<<<< SEARCH\n"
            "    return a - b\n"
            "=======\n"
            "    return a + b\n"
            ">>>>>>> REPLACE\n"
        )
        patched = SurgicalPatchEngine.parse_llm_patch_response(llm_out, existing)
        self.assertEqual(patched, {"src/math_mod.py": "def add(a, b):\n    return a + b\n"})

    def test_22_surgical_patcher_applies_json_patches_schema(self):
        existing = {"src/m.py": "x = 10\ny = 20\n"}
        llm_out = '```json\n{"patches":[{"file":"src/m.py","search":"x = 10","replace":"x = 42"}]}\n```'
        patched = SurgicalPatchEngine.parse_llm_patch_response(llm_out, existing)
        self.assertEqual(patched, {"src/m.py": "x = 42\ny = 20\n"})

    def test_23_surgical_patcher_raises_on_unmatched_hunk(self):
        with self.assertRaises(SurgicalPatchError):
            SurgicalPatchEngine.apply_hunks_to_text("a = 1\n", [("zzz = 999", "a = 2")], rel_file="a.py")

    # --- 24..28: AST Mutation Testing & Atomic Rollback ---
    def test_24_mutation_generator_creates_valid_ast_mutants(self):
        code = "def check(x, y):\n    if x < y:\n        return x + y\n    return False\n"
        muts = ASTMutationVerifier.generate_mutants("src/check.py", code, max_mutants=4)
        self.assertGreaterEqual(len(muts), 2)

    def test_25_mutation_verifier_kills_mutants_on_healed_scenario(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_mut_"))
        try:
            s4 = materialize_benchmark_scenarios(tmp)[3]
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "l.jsonl")
            agent = NemotronForgeAgent(client=client, verify_mutations=True)
            res = agent.heal_repository(s4)
            self.assertTrue(res["healed"])
            self.assertGreater(res["mutation_report"]["mutants_killed"], 0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_26_atomic_rollback_preserves_original_file_on_bad_patch(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_rb_"))
        try:
            s1 = materialize_benchmark_scenarios(tmp)[0]
            target = s1 / "src/kv_manager.py"
            original = target.read_text(encoding="utf-8")
            from nemotron_forge import autonomous_swe_agent as mod
            orig_fn = mod.DeterministicASTRepairSynthesizer.synthesize_patch
            try:
                mod.DeterministicASTRepairSynthesizer.synthesize_patch = staticmethod(
                    lambda *a, **kw: {"src/kv_manager.py": original.replace("used_blocks = 0", "used_blocks = 99999")}
                )
                client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "l.jsonl")
                agent = NemotronForgeAgent(client=client, max_rounds=1)
                res = agent.heal_repository(s1)
                self.assertFalse(res["healed"])
                self.assertEqual(target.read_text(encoding="utf-8"), original)
            finally:
                mod.DeterministicASTRepairSynthesizer.synthesize_patch = orig_fn
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_27_sql_injection_scenario_blocks_sqli_and_column_injection(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_sql_"))
        try:
            s8 = materialize_benchmark_scenarios(tmp)[7]
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "l.jsonl")
            agent = NemotronForgeAgent(client=client, verify_mutations=True)
            res = agent.heal_repository(s8)
            self.assertTrue(res["healed"])
            self.assertEqual(sorted(res["files_patched"]), ["src/query_builder.py", "src/user_repo.py"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_28_end_to_end_8_scenario_multifile_benchmark_100_percent(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_e2e8_"))
        try:
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "bench_ledger.jsonl")
            summary = run_autonomous_benchmark(client=client, verify_mutations=True)
            self.assertEqual(summary["scenarios_total"], 8)
            self.assertEqual(summary["scenarios_healed"], 8)
            self.assertEqual(summary["pass_rate"], 1.0)
            self.assertGreaterEqual(summary["total_unit_assertions_verified"], 23)
            self.assertGreater(summary["mutants_killed_total"], 10)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # --- 29..36: Live Full-Stack HTTP REST API & CLI Tests ---
    def test_29_cli_parser_supports_v2_flags(self):
        parser = build_parser()
        ns = parser.parse_args(["bench", "--no-mutation"])
        self.assertTrue(ns.no_mutation)
        ns2 = parser.parse_args(["serve", "--host", "0.0.0.0", "--port", "9001"])
        self.assertEqual(ns2.port, 9001)

    def test_30_live_server_health_endpoint(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["ok"])
                self.assertEqual(data["version"], "2.0.0")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_31_live_server_audit_endpoint(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/audit", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["passed"])
                self.assertEqual(data["osi_license"], "Apache-2.0")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_32_live_server_blocks_openrouter_via_api(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/validate-endpoint",
                data=json.dumps({"url": "https://openrouter.ai/api/v1"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertFalse(data["allowed"])
                self.assertIn("openrouter.ai", data["violation"])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_33_live_server_accepts_nebius_token_factory_via_api(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/validate-endpoint",
                data=json.dumps({"url": "https://api.tokenfactory.nebius.com/v1"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["allowed"])
                self.assertEqual(data["mode"], "DIRECT_NEBIUS_TOKEN_FACTORY")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_34_live_server_heals_submitted_snippet_via_rest(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            buggy_src = (
                "class Bucket:\n"
                "    def __init__(self):\n"
                "        self.burst_capacity = 5\n"
                "        self.refill_rate_per_sec = 2.0\n"
                "        self.tokens = 0.0\n"
                "        self.last_ts = 0.0\n"
                "    def sync(self, now_ts):\n"
                "        elapsed = now_ts - self.last_ts\n"
                "        refill = int(elapsed * self.refill_rate_per_sec)\n"
                "        self.tokens = self.tokens + refill\n"
            )
            test_src = (
                "import unittest\n"
                "from rate_mod import Bucket\n"
                "class T(unittest.TestCase):\n"
                "    def test_frac(self):\n"
                "        b = Bucket()\n"
                "        b.sync(0.25)\n"
                "        self.assertAlmostEqual(b.tokens, 0.5)\n"
            )
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/heal-snippet",
                data=json.dumps(
                    {"module_name": "rate_mod.py", "source_code": buggy_src, "test_code": test_src}
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["ok"])
                self.assertTrue(data["outcome"]["healed"])
        finally:
            srv.shutdown()
            srv.server_close()

    def test_35_live_server_serves_command_center_html(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                html = resp.read().decode("utf-8")
                self.assertIn("NEMOTRON-FORGE SWE V2.0", html)
                self.assertIn("04_crossfile_jwt_auth_middleware", html)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_36_ledger_rest_endpoint_returns_valid_chain(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ledger", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["chain_valid"])
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
