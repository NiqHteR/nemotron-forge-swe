# Complexity-Aware Dual-Tier Open-Weight NVIDIA Nemotron Router & Token-Efficiency Profiler (V3.0).
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from .compliance import NebiusComplianceGuard


@dataclass
class RoutingDecision:
    stage: str
    selected_tier: str
    selected_model: str
    detailed_thinking: bool
    complexity_score: float
    rationale: str


class NemotronComplexityRouter:
    """
    Routes autonomous SWE subtasks across open-weight NVIDIA Nemotron tiers on Nebius Token Factory:
      - Fast Scout / Test-Synthesis Tier : nvidia/Llama-3_3-Nemotron-Super-49B-v1 (detailed thinking off/on)
      - Deep Architect Multi-File Tier   : nvidia/Llama-3_1-Nemotron-Ultra-253B-v1 (detailed thinking on)
    """

    def __init__(
        self,
        scout_model: str = "nvidia/Llama-3_3-Nemotron-Super-49B-v1",
        architect_model: str = "nvidia/Llama-3_1-Nemotron-Ultra-253B-v1",
    ) -> None:
        NebiusComplianceGuard.validate_model(scout_model)
        NebiusComplianceGuard.validate_model(architect_model)
        self.scout_model = scout_model
        self.architect_model = architect_model

    def select_patch_tier(
        self,
        candidate_files_count: int,
        crossfile_edges_count: int,
        risk_signals: List[str],
        failed_tests_count: int,
    ) -> RoutingDecision:
        security_flag = any("sql" in r.lower() or "hmac" in r.lower() for r in risk_signals)
        score = (
            1.5 * max(1, candidate_files_count)
            + 2.0 * crossfile_edges_count
            + 1.2 * len(risk_signals)
            + 0.6 * failed_tests_count
            + (3.0 if security_flag else 0.0)
        )
        if crossfile_edges_count > 0 or candidate_files_count >= 2 or security_flag or score >= 4.0:
            return RoutingDecision(
                stage="patch_synthesis",
                selected_tier="architect",
                selected_model=self.architect_model,
                detailed_thinking=True,
                complexity_score=round(score, 2),
                rationale="Cross-file symbol edges or security-sensitive AST patterns require Ultra-253B deep thinking.",
            )
        return RoutingDecision(
            stage="patch_synthesis",
            selected_tier="scout",
            selected_model=self.scout_model,
            detailed_thinking=True,
            complexity_score=round(score, 2),
            rationale="Single-module localized fault routed to Super-49B for low-latency surgical repair.",
        )

    def select_mutation_witness_tier(self, surviving_mutants_count: int) -> RoutingDecision:
        use_deep = surviving_mutants_count >= 3
        return RoutingDecision(
            stage="mutation_witness_synthesis",
            selected_tier="architect" if use_deep else "scout",
            selected_model=self.architect_model if use_deep else self.scout_model,
            detailed_thinking=True,
            complexity_score=round(1.8 * surviving_mutants_count, 2),
            rationale="Synthesizing differential unit-test witnesses to kill surviving AST mutants.",
        )

    @staticmethod
    def compute_surgical_token_efficiency(
        context_sources: Dict[str, str],
        unified_diff: str,
    ) -> Dict[str, float]:
        full_chars = sum(len(v) for v in context_sources.values())
        diff_chars = len(unified_diff)
        est_full_tokens = max(1, round(full_chars / 4.0))
        est_surgical_tokens = max(1, round(diff_chars / 4.0))
        saved_ratio = max(0.0, min(0.98, 1.0 - (est_surgical_tokens / float(est_full_tokens))))
        return {
            "estimated_full_rewrite_tokens": est_full_tokens,
            "estimated_surgical_diff_tokens": est_surgical_tokens,
            "token_savings_ratio": round(saved_ratio, 4),
        }
