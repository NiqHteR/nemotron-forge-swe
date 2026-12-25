# 24 Comprehensive Unit, Security, Compliance & End-to-End Autonomous Healing Tests.
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from nemotron_forge.ast_fault_localizer import ASTSpectrumFaultLocalizer, compute_ochiai
from nemotron_forge.autonomous_swe_agent import NemotronForgeAgent, StaticSecurityASTGate
from nemotron_forge.benchmark_suite import materialize_benchmark_scenarios, run_autonomous_benchmark
from nemotron_forge.cli import build_parser
from nemotron_forge.compliance import ComplianceViolationError, NebiusComplianceGuard
from nemotron_forge.token_factory_client import (
    NebiusTokenFactoryClient,
    ProvenanceLedger,
    extract_nemotron_thinking,
)


class TestNemotronForgeSuite(unittest.TestCase):
    REPO_ROOT = Path(__file__).resolve().parents[1]

    def test_01_root_apache2_license_exists(self):
        audit = NebiusComplianceGuard.audit_repository(self.REPO_ROOT)
        self.assertTrue(audit["passed"], msg=f"Audit failed: {audit}")
        self.assertEqual(audit["osi_license"], "Apache-2.0")

    def test_02_official_nebius_token_factory_url_accepted(self):
        meta = NebiusComplianceGuard.validate_endpoint("https://api.tokenfactory.nebius.com/v1")
        self.assertEqual(meta["mode"], "DIRECT_NEBIUS_TOKEN_FACTORY")
        self.assertEqual(meta["host"], "api.tokenfactory.nebius.com")

    def test_03_official_nebius_studio_url_accepted(self):
        meta = NebiusComplianceGuard.validate_endpoint("https://api.studio.nebius.com/v1/")
        self.assertEqual(meta["mode"], "DIRECT_NEBIUS_TOKEN_FACTORY")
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
            with self.assertRaises(ComplianceViolationError, msg=bad):
                NebiusComplianceGuard.validate_endpoint(bad)

    def test_07_http_downgrade_on_token_factory_blocked(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.validate_endpoint("http://api.tokenfactory.nebius.com/v1")

    def test_08_proxy_response_headers_blocked(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.inspect_response_headers({"X-OpenRouter-Provider": "Nebius"})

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

    def test_12_non_nvidia_model_rejected_for_core_tier(self):
        with self.assertRaises(ComplianceViolationError):
            NebiusComplianceGuard.validate_model("meta-llama/Meta-Llama-3-8B")

    def test_13_nemotron_think_tag_extraction(self):
        raw = '<think>Step 1: Check boundary.\nStep 2: Fix <= to <.</think>\n{"files": {}}'
        think, out = extract_nemotron_thinking(raw)
        self.assertIn("Fix <= to <", think)
        self.assertEqual(out, '{"files": {}}')

    def test_14_provenance_ledger_hash_chain_verification(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_ledger_"))
        try:
            ledger = ProvenanceLedger(tmp / "chain.jsonl")
            r1 = ledger.record({"step": 1, "model": "nvidia/Llama-3_1-Nemotron-Ultra-253B-v1"})
            r2 = ledger.record({"step": 2, "prev_check": r1["receipt_sha256"]})
            self.assertNotEqual(r1["receipt_sha256"], r2["receipt_sha256"])
            ok, count = ledger.verify_chain()
            self.assertTrue(ok)
            self.assertEqual(count, 2)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_15_provenance_ledger_detects_tampering(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_tamper_"))
        try:
            lp = tmp / "chain.jsonl"
            ledger = ProvenanceLedger(lp)
            ledger.record({"step": 1})
            lp.write_text(lp.read_text(encoding="utf-8").replace('"step": 1', '"step": 999'), encoding="utf-8")
            ok, _ = ledger.verify_chain()
            self.assertFalse(ok)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_16_security_ast_gate_blocks_eval_and_os_system(self):
        ok1, _ = StaticSecurityASTGate.validate_python_source("a.py", "x = eval('1+1')\n")
        ok2, _ = StaticSecurityASTGate.validate_python_source("b.py", "import os\nos.system('rm -rf /')\n")
        self.assertFalse(ok1)
        self.assertFalse(ok2)

    def test_17_security_ast_gate_catches_syntax_error(self):
        ok, msg = StaticSecurityASTGate.validate_python_source("broken.py", "def f(:\n    pass\n")
        self.assertFalse(ok)
        self.assertIn("SyntaxError", msg)

    def test_18_ochiai_formula_exact_values(self):
        self.assertAlmostEqual(compute_ochiai(n_ef=3, n_nf=0, n_ep=0), 1.0, places=6)
        self.assertEqual(compute_ochiai(n_ef=0, n_nf=3, n_ep=2), 0.0)
        self.assertAlmostEqual(compute_ochiai(n_ef=2, n_nf=0, n_ep=1), 0.816497, places=5)

    def test_19_ochiai_localizes_kv_cache_evict_lru_as_top_suspect(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_sbfl_"))
        try:
            s1 = materialize_benchmark_scenarios(tmp)[0]
            loc = ASTSpectrumFaultLocalizer(s1)
            cands, diag = loc.localize(top_k=3)
            self.assertGreaterEqual(diag["failed_tests"], 2)
            self.assertEqual(cands[0].qualname, "evict_lru")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_20_atomic_rollback_preserves_original_file_on_bad_patch(self):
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

    def test_21_end_to_end_3_scenario_autonomous_benchmark_100_percent(self):
        tmp = Path(tempfile.mkdtemp(prefix="nforge_e2e_"))
        try:
            client = NebiusTokenFactoryClient(api_key="", ledger_path=tmp / "bench_ledger.jsonl")
            summary = run_autonomous_benchmark(client=client)
            self.assertEqual(summary["scenarios_total"], 3)
            self.assertEqual(summary["scenarios_healed"], 3)
            self.assertEqual(summary["total_unit_assertions_verified"], 9)
            self.assertEqual(summary["pass_rate"], 1.0)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_22_cli_parser_supports_all_subcommands(self):
        parser = build_parser()
        for argv in (["doctor"], ["audit"], ["bench"], ["heal", "--repo", "."], ["serve", "--port", "8900"]):
            ns = parser.parse_args(argv)
            self.assertIsNotNone(ns.func)

    def test_23_live_web_demo_html_has_nebius_and_nemotron_controls(self):
        html = (self.REPO_ROOT / "docs/index.html").read_text(encoding="utf-8")
        self.assertIn("https://api.tokenfactory.nebius.com/v1", html)
        self.assertIn("nvidia/Llama-3_1-Nemotron-Ultra-253B-v1", html)
        self.assertIn("SHA-256 PROVENANCE RECEIPT", html)

    def test_24_json_payload_parser_handles_markdown_fences(self):
        fenced = 'Here is the fix:\n```json\n{"root_cause":"bug","files":{"a.py":"x = 1\\n"}}\n```'
        parsed = NemotronForgeAgent._parse_json_files_payload(fenced)
        self.assertEqual(parsed, {"a.py": "x = 1\n"})


if __name__ == "__main__":
    unittest.main()
