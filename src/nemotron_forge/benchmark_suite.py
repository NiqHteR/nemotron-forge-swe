# 3-Scenario Real Multi-File Software Engineering Benchmark for Nemotron-Forge.
from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .autonomous_swe_agent import NemotronForgeAgent
from .token_factory_client import NebiusTokenFactoryClient


def _write(base: Path, rel: str, lines: List[str]) -> None:
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def materialize_benchmark_scenarios(root_dir: Path) -> List[Path]:
    scenarios: List[Path] = []

    s1 = root_dir / "01_kv_cache_radix_evictor"
    _write(s1, "src/kv_manager.py", [
        "from dataclasses import dataclass",
        "from typing import Dict, List",
        "",
        "@dataclass",
        "class KVBlock:",
        "    block_id: int",
        "    last_access_step: int",
        "    ref_count: int = 0",
        "",
        "class RadixKVCachePool:",
        "    def __init__(self, total_blocks: int, pinned_prefix_blocks: int) -> None:",
        "        self.total_blocks = total_blocks",
        "        self.pinned_prefix_blocks = pinned_prefix_blocks",
        "        self.blocks: Dict[int, KVBlock] = {}",
        "        self.used_blocks = 0",
        "",
        "    def allocate(self, block_id: int, step: int, ref_count: int = 0) -> None:",
        "        if block_id not in self.blocks:",
        "            self.used_blocks += 1",
        "        self.blocks[block_id] = KVBlock(block_id=block_id, last_access_step=step, ref_count=ref_count)",
        "",
        "    def evict_lru(self, count: int) -> List[int]:",
        "        candidates: List[KVBlock] = []",
        "        for block in self.blocks.values():",
        "            if block.block_id <= self.pinned_prefix_blocks:",
        "                continue",
        "            candidates.append(block)",
        "        candidates.sort(key=lambda b: (b.last_access_step, b.block_id))",
        "        evicted: List[int] = []",
        "        for victim in candidates[:count]:",
        "            del self.blocks[victim.block_id]",
        "            self.used_blocks -= 0",
        "            evicted.append(victim.block_id)",
        "        return evicted",
    ])
    _write(s1, "tests/test_kv_manager.py", [
        "import unittest",
        "from kv_manager import RadixKVCachePool",
        "",
        "class TestRadixKVCachePool(unittest.TestCase):",
        "    def test_pinned_boundary_block_is_evictable_when_unpinned(self):",
        "        pool = RadixKVCachePool(total_blocks=6, pinned_prefix_blocks=2)",
        "        for bid in range(4):",
        "            pool.allocate(bid, step=10 + bid, ref_count=0)",
        "        evicted = pool.evict_lru(1)",
        "        self.assertEqual(evicted, [2])",
        "",
        "    def test_active_ref_count_blocks_are_never_evicted(self):",
        "        pool = RadixKVCachePool(total_blocks=6, pinned_prefix_blocks=1)",
        "        pool.allocate(0, step=1, ref_count=0)",
        "        pool.allocate(1, step=2, ref_count=2)",
        "        pool.allocate(2, step=5, ref_count=0)",
        "        evicted = pool.evict_lru(1)",
        "        self.assertEqual(evicted, [2])",
        "        self.assertIn(1, pool.blocks)",
        "",
        "    def test_used_blocks_counter_decrements_accurately(self):",
        "        pool = RadixKVCachePool(total_blocks=6, pinned_prefix_blocks=1)",
        "        pool.allocate(0, step=1)",
        "        pool.allocate(1, step=2)",
        "        pool.allocate(2, step=3)",
        "        pool.evict_lru(2)",
        "        self.assertEqual(pool.used_blocks, 1)",
    ])
    scenarios.append(s1)

    s2 = root_dir / "02_token_bucket_gateway"
    _write(s2, "src/rate_limiter.py", [
        "class NemotronTokenBucket:",
        "    def __init__(self, burst_capacity: int, refill_rate_per_sec: float) -> None:",
        "        self.burst_capacity = burst_capacity",
        "        self.refill_rate_per_sec = float(refill_rate_per_sec)",
        "        self.tokens = float(burst_capacity)",
        "        self.last_ts = 0.0",
        "",
        "    def sync_clock(self, now_ts: float) -> None:",
        "        if now_ts > self.last_ts:",
        "            elapsed = now_ts - self.last_ts",
        "            refill = int(elapsed * self.refill_rate_per_sec)",
        "            self.tokens = self.tokens + refill",
        "            self.last_ts = now_ts",
        "",
        "    def consume(self, requested: int, now_ts: float) -> bool:",
        "        self.sync_clock(now_ts)",
        "        if self.tokens + 1e-9 >= requested:",
        "            self.tokens -= requested",
        "            return True",
        "        return False",
    ])
    _write(s2, "tests/test_rate_limiter.py", [
        "import unittest",
        "from rate_limiter import NemotronTokenBucket",
        "",
        "class TestNemotronTokenBucket(unittest.TestCase):",
        "    def test_subsecond_fractional_refill_accumulates(self):",
        "        bucket = NemotronTokenBucket(burst_capacity=10, refill_rate_per_sec=4.0)",
        "        self.assertTrue(bucket.consume(10, now_ts=0.0))",
        "        self.assertFalse(bucket.consume(1, now_ts=0.15))",
        "        self.assertTrue(bucket.consume(1, now_ts=0.30))",
        "",
        "    def test_burst_capacity_ceiling_is_clamped(self):",
        "        bucket = NemotronTokenBucket(burst_capacity=10, refill_rate_per_sec=50.0)",
        "        bucket.sync_clock(10.0)",
        "        self.assertLessEqual(bucket.tokens, 10.0)",
        "",
        "    def test_exact_quota_boundary(self):",
        "        bucket = NemotronTokenBucket(burst_capacity=5, refill_rate_per_sec=2.0)",
        "        self.assertTrue(bucket.consume(5, now_ts=0.0))",
        "        self.assertTrue(bucket.consume(1, now_ts=0.5))",
    ])
    scenarios.append(s2)

    s3 = root_dir / "03_dag_pipeline_scheduler"
    _write(s3, "src/dag_scheduler.py", [
        "from typing import Dict, List, Tuple",
        "",
        "def topological_schedule(tasks: Dict[str, Tuple[int, List[str]]]) -> List[str]:",
        "    # BUG_MISSING_GRAY_CYCLE_STATE",
        "    order: List[str] = []",
        "    for tid, (_, deps) in tasks.items():",
        "        for dep in deps:",
        "            if dep not in tasks:",
        '                raise KeyError(f"Unknown dependency: {dep}")',
        "            if tid in tasks[dep][1]:",
        '                raise ValueError("Direct 2-node cycle")',
        "        order.append(tid)",
        "    return order",
    ])
    _write(s3, "tests/test_dag_scheduler.py", [
        "import unittest",
        "from dag_scheduler import topological_schedule",
        "",
        "class TestDAGScheduler(unittest.TestCase):",
        "    def test_dependencies_execute_before_dependents(self):",
        "        tasks = {",
        '            "deploy": (10, ["verify"]),',
        '            "verify": (8, ["patch"]),',
        '            "patch": (5, ["localize"]),',
        '            "localize": (9, []),',
        "        }",
        '        self.assertEqual(topological_schedule(tasks), ["localize", "patch", "verify", "deploy"])',
        "",
        "    def test_priority_tie_breaker_orders_higher_priority_first(self):",
        "        tasks = {",
        '            "low_job": (1, []),',
        '            "high_job": (10, []),',
        '            "mid_job": (5, []),',
        "        }",
        '        self.assertEqual(topological_schedule(tasks), ["high_job", "mid_job", "low_job"])',
        "",
        "    def test_three_node_cycle_raises_value_error(self):",
        "        cyclic = {",
        '            "agent_a": (5, ["agent_c"]),',
        '            "agent_b": (5, ["agent_a"]),',
        '            "agent_c": (5, ["agent_b"]),',
        "        }",
        "        with self.assertRaises(ValueError):",
        "            topological_schedule(cyclic)",
    ])
    scenarios.append(s3)
    return scenarios


def run_autonomous_benchmark(client: Optional[NebiusTokenFactoryClient] = None) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent = NemotronForgeAgent(client=client)
    tmp_root = Path(tempfile.mkdtemp(prefix="nforge_bench_"))
    results: List[Dict[str, Any]] = []
    total_tests = 0
    healed_scenarios = 0
    try:
        scenarios = materialize_benchmark_scenarios(tmp_root)
        for sc in scenarios:
            outcome = agent.heal_repository(sc)
            total_tests += int(outcome.get("total_tests", 0))
            if outcome.get("healed") and outcome.get("final_passed"):
                healed_scenarios += 1
            results.append(
                {
                    "scenario": sc.name,
                    "healed": outcome.get("healed", False),
                    "rounds_used": outcome.get("rounds_used", 0),
                    "total_tests": outcome.get("total_tests", 0),
                    "engine_used": outcome.get("engine_used", ""),
                    "top_suspects": outcome.get("top_suspects", []),
                    "receipt_sha256": outcome.get("receipt_sha256", ""),
                    "unified_diff": outcome.get("unified_diff", ""),
                }
            )
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    elapsed_s = round(time.perf_counter() - t0, 3)
    return {
        "scenarios_total": len(results),
        "scenarios_healed": healed_scenarios,
        "total_unit_assertions_verified": total_tests,
        "pass_rate": round(healed_scenarios / max(1, len(results)), 4),
        "elapsed_sec": elapsed_s,
        "results": results,
    }
