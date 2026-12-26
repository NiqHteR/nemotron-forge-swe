# 44 Comprehensive Unit, Cross-File, Mutation-Synthesis, Nemotron Router, Secret-Hygiene & REST API Tests (V3.0).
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
from nemotron_forge.mutation_test_synthesizer import (
    DifferentialMutantWitnessGenerator,
    MutationGuidedTestSynthesizer,
)
from nemotron_forge.mutation_verifier import ASTMutationVerifier
from nemotron_forge.nemotron_router import NemotronComplexityRouter
from nemotron_forge.surgical_patcher import SurgicalPatchEngine, SurgicalPatchError
from nemotron_forge.token_factory_client import (
    NebiusTokenFactoryClient,
    ProvenanceLedger,
    extract_nemotron_thinking,
)


class TestNemotronForgeV3Suite(unittest.TestCase):
    REPO_ROOT = Path(__file__).resolve().parents[1]

    # --- 01..09: Compliance, Secret Hygiene & Anti-Router ---
    def test_01_root_apache2_license_and_v3_files_exist(self):
        audit = NebiusComplianceGuard.audit_repository(self.REPO_ROOT)
        self.assertTrue(audit["passed"], msg=f"Audit failed: {audit}")
        self.assertEqual(audit["osi_license"], "Apache-2.0")
        self.assertEqual(audit["secret_leaks"], [])

    def test_02_secret_scanner_flags_synthetic_leaked_token(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_sec_"))
        try:
            fake_tok = "sk-" + ("A9b8C7d6E5f4G3h2J1k0L9m8N7p6")
            (tmp / "bad.py").write_text(f"KEY = '{fake_tok}'\n", encoding="utf-8")
            leaks = NebiusComplianceGuard.scan_for_leaked_secrets(tmp)
            self.assertEqual(leaks, ["bad.py"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_03_official_nebius_token_factory_url_accepted(self):
        meta = NebiusComplianceGuard.validate_endpoint("https://api.tokenfactory.nebius.com/v1")
        self.assertEqual(meta["mode"], "DIRECT_NEBIUS_TOKEN_FACTORY")

    def test_04_official_nebius_studio_url_accepted(self):
        meta = NebiusComplianceGuard.validate_endpoint("https://api.studio.nebius.com/v1/")
        self.assertEqual(meta["normalized_base_url"], "https://api.studio.nebius.com/v1")

    def test_05_nebius_ai_cloud_gpu_endpoint_accepted(self):
        meta = NebiusComplianceGuard.validate_endpoint("https://nim-cluster.eu-north1.nebius.cloud/v1")
        self.assertEqual(meta["mode"], "NEBIUS_AI_CLOUD_DEDICATED_GPU")

    def test_06_openrouter_strictly_blocked(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.validate_endpoint("https://openrouter.ai/api/v1")

    def test_07_together_groq_fireworks_litellm_blocked(self):
        for bad in (
            "https://api.together.xyz/v1",
            "https://api.groq.com/openai/v1",
            "https://api.fireworks.ai/inference/v1",
            "https://litellm-proxy.example.org/v1",
        ):
            with self.assertRaises(ComplianceViolationError):
                NebiusComplianceGuard.validate_endpoint(bad)

    def test_08_http_downgrade_on_token_factory_blocked(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.validate_endpoint("http://api.tokenfactory.nebius.com/v1")

    def test_09_proxy_response_headers_blocked(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.inspect_response_headers({"X-OpenRouter-Provider": "Nebius"})

    # --- 10..17: NVIDIA Nemotron Models, Dual-Tier Router & Thinking ---
    def test_10_nvidia_nemotron_ultra_253b_accepted(self):
        m = NebiusComplianceGuard.validate_model("nvidia/Llama-3_1-Nemotron-Ultra-253B-v1")
        self.assertEqual(m["tier"], "DEEP_ARCHITECT")

    def test_11_nvidia_nemotron_super_49b_accepted(self):
        m = NebiusComplianceGuard.validate_model("nvidia/Llama-3_3-Nemotron-Super-49B-v1")
        self.assertEqual(m["tier"], "FAST_SCOUT")

    def test_12_closed_proprietary_models_blocked(self):
        for closed in ("gpt-4o", "claude-3-5-sonnet", "gemini-2.5-pro"):
            with self.assertRaises(ComplianceViolationError):
                NebiusComplianceGuard.validate_model(closed)

    def test_13_non_nvidia_model_rejected(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.validate_model("meta-llama/Meta-Llama-3-8B")

    def test_14_nemotron_router_selects_scout_for_single_file_simple_bug(self):
        router = NemotronComplexityRouter()
        dec = router.select_patch_tier(candidate_files_count=1, crossfile_edges_count=0, risk_signals=[], failed_tests_count=1)
        self.assertEqual(dec.selected_tier, "scout")
        self.assertIn("49B", dec.selected_model)

    def test_15_nemotron_router_selects_ultra_architect_for_crossfile_or_sqli(self):
        router = NemotronComplexityRouter()
        dec = router.select_patch_tier(
            candidate_files_count=2,
            crossfile_edges_count=2,
            risk_signals=["raw_sql_fstring_interpolation"],
            failed_tests_count=2,
        )
        self.assertEqual(dec.selected_tier, "architect")
        self.assertIn("253B", dec.selected_model)

    def test_16_surgical_token_efficiency_computation(self):
        eff = NemotronComplexityRouter.compute_surgical_token_efficiency(
            {"a.py": "x = 1\n" * 120}, "--- a/a.py\n+++ b/a.py\n-x = 1\n+x = 2\n"
        )
        self.assertGreater(eff["token_savings_ratio"], 0.5)

    def test_17_nemotron_think_tag_extraction(self):
        raw = '<think>Analyze leeway sign.</think>\n{"files": {}}'
        think, out = extract_nemotron_thinking(raw)
        self.assertEqual(think, "Analyze leeway sign.")
        self.assertEqual(out, '{"files": {}}')

    # --- 18..21: Provenance Ledger & Security Gate ---
    def test_18_provenance_ledger_hash_chain_and_recent(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_ledger_"))
        try:
            ledger = ProvenanceLedger(tmp / "chain.jsonl")
            ledger.record({"step": 1})
            ledger.record({"step": 2})
            ok, count = ledger.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(count, 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_19_provenance_ledger_detects_tampering(self):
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

    def test_20_security_ast_gate_blocks_eval_and_os_system(self):
        self.assertFalse(StaticSecurityASTGate.validate_python_source("a.py", "eval('1')\n")[0])
        self.assertFalse(StaticSecurityASTGate.validate_python_source("b.py", "import os\nos.system('ls')\n")[0])

    def test_21_security_ast_gate_catches_syntax_error(self):
        ok, msg = StaticSecurityASTGate.validate_python_source("broken.py", "def f(:\n    pass\n")
        self.assertFalse(ok)
        self.assertIn("SyntaxError", msg)

    # --- 22..27: Cross-File Dependency Graph, Ochiai & Surgical Patcher ---
    def test_22_ochiai_formula_exact_values(self):
        self.assertAlmostEqual(compute_ochiai(n_ef=3, n_nf=0, n_ep=0), 1.0, places=6)
        self.assertEqual(compute_ochiai(n_ef=0, n_nf=3, n_ep=2), 0.0)

    def test_23_crossfile_graph_detects_jwt_imports_and_call_edges(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_cf_"))
        try:
            s4 = materialize_benchmark_scenarios(tmp)[3]
            graph = CrossFileDependencyAnalyzer.build_graph(s4)
            self.assertIn("src/token_codec.py", graph.file_imports.get("src/auth_guard.py", []))
            self.assertIn(
                ("src/auth_guard.py::verify_bearer_token", "src/token_codec.py::is_token_expired"),
                graph.symbol_edges,
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_24_crossfile_localization_links_partner_modules(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_cfloc_"))
        try:
            s5 = materialize_benchmark_scenarios(tmp)[4]
            loc = ASTSpectrumFaultLocalizer(s5)
            cands, _ = loc.localize(top_k=5)
            files_found = {c.rel_file for c in cands}
            self.assertIn("src/adapter_merger.py", files_found)
            self.assertIn("src/lora_config.py", files_found)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_25_surgical_patcher_applies_search_replace_fenced_blocks(self):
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

    def test_26_surgical_patcher_applies_json_patches_schema(self):
        existing = {"src/m.py": "x = 10\ny = 20\n"}
        llm_out = '```json\n{"patches":[{"file":"src/m.py","search":"x = 10","replace":"x = 42"}]}\n```'
        patched = SurgicalPatchEngine.parse_llm_patch_response(llm_out, existing)
        self.assertEqual(patched, {"src/m.py": "x = 42\ny = 20\n"})

    def test_27_surgical_patcher_raises_on_unmatched_hunk(self):
        with self.assertRaises(SurgicalPatchError):
            SurgicalPatchEngine.apply_hunks_to_text("a = 1\n", [("zzz = 999", "a = 2")], rel_file="a.py")

    # --- 28..35: V3 Autonomous Mutation-Guided Witness Test Synthesis & E2E Benchmark ---
    def test_28_llm_unittest_code_extractor_parses_python_fences(self):
        raw = "Here is test:\n```python\nimport unittest\nclass TestX(unittest.TestCase):\n    pass\n```"
        code = DifferentialMutantWitnessGenerator.extract_python_code_from_llm(raw)
        self.assertIsNotNone(code)
        self.assertIn("class TestX", code)

    def test_29_token_bucket_witness_synthesis_upgrades_kill_from_3_to_4(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_w02_"))
        try:
            s2 = materialize_benchmark_scenarios(tmp)[1]  # 02_token_bucket_gateway
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "l.jsonl")
            agent = NemotronForgeAgent(client=client, verify_mutations=True, synthesize_mutation_tests=True)
            res = agent.heal_repository(s2)
            self.assertTrue(res["healed"])
            self.assertEqual(res["initial_mutation_report"]["mutants_killed"], 3)
            self.assertEqual(res["mutation_report"]["mutants_killed"], 4)
            self.assertTrue(res["witness_synthesis"]["synthesized"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_30_lora_router_witness_synthesis_kills_default_arg_mutant(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_w05_"))
        try:
            s5 = materialize_benchmark_scenarios(tmp)[4]  # 05_crossfile_lora_tensor_router
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "l.jsonl")
            agent = NemotronForgeAgent(client=client, verify_mutations=True, synthesize_mutation_tests=True)
            res = agent.heal_repository(s5)
            self.assertTrue(res["healed"])
            self.assertEqual(res["initial_mutation_report"]["mutants_killed"], 3)
            self.assertEqual(res["mutation_report"]["mutants_killed"], 4)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_31_circuit_breaker_witness_synthesis_kills_half_open_mutant(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_w07_"))
        try:
            s7 = materialize_benchmark_scenarios(tmp)[6]  # 07_crossfile_circuit_breaker_client
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "l.jsonl")
            agent = NemotronForgeAgent(client=client, verify_mutations=True, synthesize_mutation_tests=True)
            res = agent.heal_repository(s7)
            self.assertTrue(res["healed"])
            self.assertEqual(res["initial_mutation_report"]["mutants_killed"], 2)
            self.assertEqual(res["mutation_report"]["mutants_killed"], 3)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_32_witness_synthesizer_rolls_back_failing_test_candidate(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_wrb_"))
        try:
            s2 = materialize_benchmark_scenarios(tmp)[1]
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "l.jsonl")
            # Heal without synthesis first
            agent = NemotronForgeAgent(client=client, verify_mutations=True, synthesize_mutation_tests=False)
            res = agent.heal_repository(s2)
            from nemotron_forge import mutation_test_synthesizer as mts
            orig_fn = mts.DifferentialMutantWitnessGenerator.synthesize_ast_witness_module
            try:
                mts.DifferentialMutantWitnessGenerator.synthesize_ast_witness_module = staticmethod(
                    lambda *a, **kw: "import unittest\nclass T(unittest.TestCase):\n    def test_bad(self): self.assertEqual(1, 2)\n"
                )
                syn = MutationGuidedTestSynthesizer(client)
                out = syn.harden_test_suite(s2, ["src/rate_limiter.py"], res["mutation_report"])
                self.assertFalse(out["synthesized"])
                self.assertFalse((s2 / MutationGuidedTestSynthesizer.AUTOGEN_REL_PATH).exists())
            finally:
                mts.DifferentialMutantWitnessGenerator.synthesize_ast_witness_module = orig_fn
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_33_atomic_rollback_preserves_original_file_on_bad_patch(self):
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

    def test_34_sql_injection_scenario_blocks_sqli_and_column_injection(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_sql_"))
        try:
            s8 = materialize_benchmark_scenarios(tmp)[7]
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "l.jsonl")
            agent = NemotronForgeAgent(client=client)
            res = agent.heal_repository(s8)
            self.assertTrue(res["healed"])
            self.assertEqual(sorted(res["files_patched"]), ["src/query_builder.py", "src/user_repo.py"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_35_end_to_end_10_scenario_benchmark_kills_all_33_mutants(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_e2e_v4_2_"))
        try:
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "bench_ledger.jsonl")
            summary = run_autonomous_benchmark(client=client, verify_mutations=True, synthesize_mutation_tests=True)
            self.assertEqual(summary["scenarios_total"], 10)
            self.assertEqual(summary["scenarios_healed"], 10)
            self.assertEqual(summary["mutants_killed_total"], summary["mutants_tested_total"])
            self.assertGreaterEqual(summary["synthesized_witness_tests_total"], 4)
            self.assertGreater(summary["average_surgical_token_savings"], 0.45)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    # --- 36..44: CLI V3 & Live Full-Stack HTTP REST API Tests ---
    def test_36_cli_parser_supports_v3_subcommands_including_live_verify(self):
        parser = build_parser()
        ns = parser.parse_args(["bench", "--no-test-synth"])
        self.assertTrue(ns.no_test_synth)
        ns_lv = parser.parse_args(["live-verify"])
        self.assertIsNotNone(ns_lv.func)

    def test_37_live_server_health_v3_endpoint(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["ok"])
                self.assertEqual(data["version"], "4.2.0")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_38_live_server_router_profile_endpoint(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/router-profile", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["ok"])
                self.assertEqual(data["scout_tier"]["selected_tier"], "scout")
                self.assertEqual(data["architect_tier"]["selected_tier"], "architect")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_39_live_server_audit_endpoint(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/audit", timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(data["passed"])
                self.assertEqual(data["version"], "4.2.0")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_40_live_server_blocks_openrouter_via_api(self):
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
        finally:
            srv.shutdown()
            srv.server_close()

    def test_41_live_server_accepts_nebius_token_factory_via_api(self):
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
        finally:
            srv.shutdown()
            srv.server_close()

    def test_42_live_server_heals_submitted_snippet_via_rest(self):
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

    def test_43_live_server_serves_v3_command_center_html(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                html = resp.read().decode("utf-8")
                self.assertIn("NEMOTRON-FORGE SWE V4.2", html)
                self.assertIn("Autogen Witness", html)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_44_ledger_rest_endpoint_returns_valid_chain(self):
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


    # --- 45..54: V4.2 MCP JSON-RPC 2.0 Server, Enterprise Scenarios, GCM Parser & Compact Video Muxer ---
    def test_45_mcp_jsonrpc_initialize_and_tools_list(self):
        from nemotron_forge.mcp_server import NemotronForgeMCPServer
        mcp = NemotronForgeMCPServer(repo_root=self.REPO_ROOT)
        init_resp = mcp.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init_resp["result"]["serverInfo"]["version"], "4.2.0")
        tools_resp = mcp.handle_jsonrpc_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in tools_resp["result"]["tools"]}
        self.assertEqual(
            names,
            {
                "nebius_compliance_check",
                "crossfile_fault_localize",
                "autonomous_repo_heal",
                "mutation_resilience_audit",
                "verify_provenance_ledger",
            },
        )

    def test_46_mcp_jsonrpc_compliance_tool_blocks_openrouter(self):
        from nemotron_forge.mcp_server import NemotronForgeMCPServer
        mcp = NemotronForgeMCPServer(repo_root=self.REPO_ROOT)
        call_resp = mcp.handle_jsonrpc_message({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "nebius_compliance_check",
                "arguments": {"base_url": "https://openrouter.ai/api/v1", "model_id": "nvidia/Llama-3_1-Nemotron-Ultra-253B-v1"},
            },
        })
        payload = json.loads(call_resp["result"]["content"][0]["text"])
        self.assertFalse(payload["compliant"])

    def test_47_mcp_jsonrpc_heals_scenario10_and_synthesizes_non_dict_witness(self):
        from nemotron_forge.mcp_server import NemotronForgeMCPServer
        tmp = Path(tempfile.mkdtemp(prefix="nforge_mcp_heal_"))
        try:
            s10 = materialize_benchmark_scenarios(tmp)[9]
            mcp = NemotronForgeMCPServer(repo_root=self.REPO_ROOT)
            resp = mcp.handle_jsonrpc_message({
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "autonomous_repo_heal", "arguments": {"repo_path": str(s10)}},
            })
            self.assertFalse(resp["result"]["isError"])
            healed_obj = json.loads(resp["result"]["content"][0]["text"])
            self.assertTrue(healed_obj["healed"])
            self.assertTrue(healed_obj["witness_synthesis"]["synthesized"])
            self.assertEqual(
                healed_obj["mutation_report"]["mutants_killed"],
                healed_obj["mutation_report"]["mutants_tested"],
            )
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_48_enterprise_vllm_batch_scheduler_healed_and_hardened(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_s9_"))
        try:
            s9 = materialize_benchmark_scenarios(tmp)[8]
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "l.jsonl")
            agent = NemotronForgeAgent(client=client, verify_mutations=True, synthesize_mutation_tests=True)
            res = agent.heal_repository(s9)
            self.assertTrue(res["healed"])
            self.assertEqual(res["mutation_report"]["mutants_killed"], res["mutation_report"]["mutants_tested"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_49_pure_stdlib_jpeg_encoder_produces_valid_soi_eoi_markers(self):
        from nemotron_forge.video_muxer import encode_rgb_buffer_to_jpeg_bytes
        rgb = bytes([20, 140, 220] * (32 * 24))
        jb = encode_rgb_buffer_to_jpeg_bytes(32, 24, rgb, force_stdlib=True)
        self.assertTrue(jb.startswith(b"\xFF\xD8"))
        self.assertTrue(jb.endswith(b"\xFF\xD9"))

    def test_50_pure_python_iso_mp4_muxer_produces_valid_ftyp_mdat_moov(self):
        from nemotron_forge.video_muxer import encode_rgb_buffer_to_jpeg_bytes, mux_jpeg_frames_to_iso_mp4
        tmp = Path(tempfile.mkdtemp(prefix="nforge_mp4_"))
        try:
            jb = encode_rgb_buffer_to_jpeg_bytes(64, 36, bytes([10, 40, 90] * (64 * 36)))
            mp4_file = tmp / "demo.mp4"
            sz = mux_jpeg_frames_to_iso_mp4(mp4_file, [jb, jb], seconds_per_slide=2, fps=2, width=64, height=36)
            self.assertGreater(sz, 200)
            raw = mp4_file.read_bytes()
            self.assertIn(b"ftypisom", raw[:32])
            self.assertIn(b"mdat", raw)
            self.assertIn(b"moov", raw)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_51_pure_python_riff_avi_muxer_produces_valid_mjpg_idx1(self):
        from nemotron_forge.video_muxer import encode_rgb_buffer_to_jpeg_bytes, mux_jpeg_frames_to_riff_mjpg_avi
        tmp = Path(tempfile.mkdtemp(prefix="nforge_avi_"))
        try:
            jb = encode_rgb_buffer_to_jpeg_bytes(64, 36, bytes([80, 160, 20] * (64 * 36)))
            avi_file = tmp / "demo.avi"
            sz = mux_jpeg_frames_to_riff_mjpg_avi(avi_file, [jb, jb], seconds_per_slide=2, fps=2, width=64, height=36)
            self.assertGreater(sz, 200)
            raw = avi_file.read_bytes()
            self.assertTrue(raw.startswith(b"RIFF"))
            self.assertIn(b"AVI ", raw[:16])
            self.assertIn(b"idx1", raw)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_52_live_http_mcp_endpoint_responds_over_rest(self):
        os.environ["NFORGE_QUIET_HTTP"] = "1"
        srv = create_command_center_server(self.REPO_ROOT, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/mcp",
                data=json.dumps({"jsonrpc": "2.0", "id": 77, "method": "tools/list"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["id"], 77)
                self.assertEqual(len(data["result"]["tools"]), 5)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_53_windows_gcm_credential_output_parser_is_clean(self):
        from nemotron_forge.github_gcm import parse_git_credential_output
        sample = "protocol=https\nhost=github.com\nusername=NiqHteR\npassword=sample_oauth_tok_123\n\n"
        kv = parse_git_credential_output(sample)
        self.assertEqual(kv.get("username"), "NiqHteR")
        self.assertEqual(kv.get("password"), "sample_oauth_tok_123")

    def test_54_compact_frame_duration_mp4_has_strictly_monotonic_stco_offsets(self):
        import struct
        from nemotron_forge.video_muxer import encode_rgb_buffer_to_jpeg_bytes, mux_jpeg_frames_to_iso_mp4
        tmp = Path(tempfile.mkdtemp(prefix="nforge_mp4_mono_"))
        try:
            jb1 = encode_rgb_buffer_to_jpeg_bytes(64, 36, bytes([15, 65, 115] * (64 * 36)))
            jb2 = encode_rgb_buffer_to_jpeg_bytes(64, 36, bytes([95, 175, 35] * (64 * 36)))
            mp4_file = tmp / "compact.mp4"
            mux_jpeg_frames_to_iso_mp4(mp4_file, [jb1, jb2], seconds_per_slide=16, width=64, height=36, frame_duration_sec=2)
            raw = mp4_file.read_bytes()
            pos = raw.find(b"stco")
            self.assertGreater(pos, 0)
            entry_count = struct.unpack(">I", raw[pos + 8 : pos + 12])[0]
            self.assertEqual(entry_count, 16)
            offsets = list(struct.unpack(f">{entry_count}I", raw[pos + 12 : pos + 12 + 4 * entry_count]))
            self.assertEqual(offsets, sorted(set(offsets)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
