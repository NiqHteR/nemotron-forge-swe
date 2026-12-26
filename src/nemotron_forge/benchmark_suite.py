# 8-Scenario Multi-File SWE + Autonomous Mutation-Hardening Benchmark Suite (V4.2).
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
        "        self.assertEqual(pool.evict_lru(1), [2])",
        "",
        "    def test_active_ref_count_blocks_are_never_evicted(self):",
        "        pool = RadixKVCachePool(total_blocks=6, pinned_prefix_blocks=1)",
        "        pool.allocate(0, step=1, ref_count=0)",
        "        pool.allocate(1, step=2, ref_count=2)",
        "        pool.allocate(2, step=5, ref_count=0)",
        "        self.assertEqual(pool.evict_lru(1), [2])",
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
        '        tasks = {"low_job": (1, []), "high_job": (10, []), "mid_job": (5, [])}',
        '        self.assertEqual(topological_schedule(tasks), ["high_job", "mid_job", "low_job"])',
        "",
        "    def test_three_node_cycle_raises_value_error(self):",
        '        cyclic = {"agent_a": (5, ["agent_c"]), "agent_b": (5, ["agent_a"]), "agent_c": (5, ["agent_b"])}',
        "        with self.assertRaises(ValueError):",
        "            topological_schedule(cyclic)",
    ])
    scenarios.append(s3)

    s4 = root_dir / "04_crossfile_jwt_auth_middleware"
    _write(s4, "src/token_codec.py", [
        "import hashlib",
        "import hmac",
        "",
        "def compute_mac(payload_str: str, secret: str) -> str:",
        '    return hmac.new(secret.encode("utf-8"), payload_str.encode("utf-8"), hashlib.sha256).hexdigest()',
        "",
        "def is_token_expired(exp_ts: float, now_ts: float, leeway_sec: float = 5.0) -> bool:",
        "    return exp_ts < (now_ts + leeway_sec)",
    ])
    _write(s4, "src/auth_guard.py", [
        "from token_codec import compute_mac, is_token_expired",
        "",
        "def verify_bearer_token(payload_str: str, provided_sig: str, exp_ts: float, now_ts: float, secret: str, leeway_sec: float = 5.0) -> bool:",
        "    expected_sig = compute_mac(payload_str, secret)",
        "    if provided_sig[:8] == expected_sig[:8]:",
        "        return not is_token_expired(exp_ts, now_ts, leeway_sec=leeway_sec)",
        "    return False",
    ])
    _write(s4, "tests/test_auth_middleware.py", [
        "import unittest",
        "from token_codec import compute_mac",
        "from auth_guard import verify_bearer_token",
        "",
        "class TestCrossFileJWTAuth(unittest.TestCase):",
        "    def test_clock_skew_leeway_allows_recent_expiry(self):",
        '        sig = compute_mac("sub=admin", "nebius_secret")',
        '        self.assertTrue(verify_bearer_token("sub=admin", sig, exp_ts=100.0, now_ts=103.0, secret="nebius_secret", leeway_sec=5.0))',
        "",
        "    def test_expired_beyond_leeway_is_rejected(self):",
        '        sig = compute_mac("sub=admin", "nebius_secret")',
        '        self.assertFalse(verify_bearer_token("sub=admin", sig, exp_ts=100.0, now_ts=108.0, secret="nebius_secret", leeway_sec=5.0))',
        "",
        "    def test_forged_prefix_signature_is_rejected(self):",
        '        sig = compute_mac("sub=admin", "nebius_secret")',
        '        forged = sig[:8] + ("0" * (len(sig) - 8))',
        '        self.assertFalse(verify_bearer_token("sub=admin", forged, exp_ts=200.0, now_ts=100.0, secret="nebius_secret"))',
    ])
    scenarios.append(s4)

    s5 = root_dir / "05_crossfile_lora_tensor_router"
    _write(s5, "src/lora_config.py", [
        "from dataclasses import dataclass",
        "",
        "@dataclass",
        "class LoRAAdapterConfig:",
        "    rank: int",
        "    alpha: int",
        "    dropout: float = 0.2",
        "",
        "    def scaling_factor(self) -> float:",
        "        if self.rank <= 0:",
        '            raise ValueError("rank must be positive")',
        "        return self.alpha // self.rank",
    ])
    _write(s5, "src/adapter_merger.py", [
        "from typing import List",
        "from lora_config import LoRAAdapterConfig",
        "",
        "def merge_lora_delta(base_weights: List[float], delta_weights: List[float], cfg: LoRAAdapterConfig, is_training: bool = False) -> List[float]:",
        "    if len(base_weights) != len(delta_weights):",
        '        raise ValueError("dimension mismatch")',
        "    scale = cfg.scaling_factor()",
        "    keep_scale = 1.0 - cfg.dropout",
        "    return [round(b + d * scale * keep_scale, 6) for b, d in zip(base_weights, delta_weights)]",
    ])
    _write(s5, "tests/test_lora_router.py", [
        "import unittest",
        "from lora_config import LoRAAdapterConfig",
        "from adapter_merger import merge_lora_delta",
        "",
        "class TestCrossFileLoRARouter(unittest.TestCase):",
        "    def test_fractional_alpha_over_rank_scaling_in_eval(self):",
        "        cfg = LoRAAdapterConfig(rank=8, alpha=4, dropout=0.25)",
        "        merged = merge_lora_delta([1.0, 2.0], [2.0, 4.0], cfg, is_training=False)",
        "        self.assertEqual(merged, [2.0, 4.0])",
        "",
        "    def test_training_mode_applies_dropout_keep_scale(self):",
        "        cfg = LoRAAdapterConfig(rank=4, alpha=4, dropout=0.25)",
        "        merged = merge_lora_delta([1.0], [4.0], cfg, is_training=True)",
        "        self.assertEqual(merged, [4.0])",
        "",
        "    def test_invalid_zero_rank_raises(self):",
        "        cfg = LoRAAdapterConfig(rank=0, alpha=8)",
        "        with self.assertRaises(ValueError):",
        "            merge_lora_delta([1.0], [1.0], cfg)",
    ])
    scenarios.append(s5)

    s6 = root_dir / "06_crossfile_rag_chunk_deduplicator"
    _write(s6, "src/chunker.py", [
        "from typing import List",
        "",
        "def sliding_window_chunks(text: str, chunk_size: int, overlap: int) -> List[str]:",
        "    if chunk_size <= 0:",
        '        raise ValueError("chunk_size must be > 0")',
        "    if not text:",
        "        return []",
        "    step = chunk_size - overlap",
        "    out: List[str] = []",
        "    idx = 0",
        "    while idx < len(text) and len(out) < 5000:",
        "        out.append(text[idx : idx + chunk_size])",
        "        if idx + chunk_size >= len(text):",
        "            break",
        "        idx += step",
        "    return out",
    ])
    _write(s6, "src/index_store.py", [
        "from typing import Dict, List",
        "from chunker import sliding_window_chunks",
        "",
        "class InMemoryChunkIndex:",
        "    def __init__(self, chunk_size: int = 10, overlap: int = 3) -> None:",
        "        self.chunk_size = chunk_size",
        "        self.overlap = overlap",
        "        self.doc_chunks: Dict[str, List[str]] = {}",
        "",
        "    def upsert_document(self, doc_id: str, text: str) -> int:",
        "        chunks = sliding_window_chunks(text, self.chunk_size, self.overlap)",
        "        # BUG_STALE_CHUNKS_NOT_PURGED",
        "        self.doc_chunks.setdefault(doc_id, []).extend(chunks)",
        "        return len(self.doc_chunks[doc_id])",
        "",
        "    def search_substring(self, needle: str) -> List[str]:",
        "        hits: List[str] = []",
        "        for doc_id, chunks in sorted(self.doc_chunks.items()):",
        "            if any(needle in c for c in chunks):",
        "                hits.append(doc_id)",
        "        return hits",
    ])
    _write(s6, "tests/test_rag_index.py", [
        "import unittest",
        "from index_store import InMemoryChunkIndex",
        "",
        "class TestCrossFileRAGIndex(unittest.TestCase):",
        "    def test_overlap_equal_to_chunk_size_still_progresses_cleanly(self):",
        "        idx = InMemoryChunkIndex(chunk_size=4, overlap=4)",
        '        count = idx.upsert_document("d1", "ABCDEF")',
        "        self.assertEqual(count, 3)",
        "",
        "    def test_upsert_replaces_stale_document_chunks(self):",
        "        idx = InMemoryChunkIndex(chunk_size=8, overlap=2)",
        '        idx.upsert_document("doc_alpha", "legacy_token_v1")',
        '        idx.upsert_document("doc_alpha", "fresh_nemotron_v2")',
        '        self.assertEqual(idx.search_substring("legacy_token"), [])',
        '        self.assertEqual(idx.search_substring("nemotron"), ["doc_alpha"])',
        "",
        "    def test_empty_document_yields_zero_chunks(self):",
        "        idx = InMemoryChunkIndex(chunk_size=5, overlap=1)",
        '        self.assertEqual(idx.upsert_document("empty_doc", ""), 0)',
    ])
    scenarios.append(s6)

    s7 = root_dir / "07_crossfile_circuit_breaker_client"
    _write(s7, "src/breaker_state.py", [
        "class CircuitBreaker:",
        "    def __init__(self, failure_threshold: int = 3, recovery_timeout: float = 10.0) -> None:",
        "        self.failure_threshold = failure_threshold",
        "        self.recovery_timeout = recovery_timeout",
        '        self.state = "CLOSED"',
        "        self.failure_count = 0",
        "        self.opened_at = 0.0",
        "",
        "    def allow_request(self, now_ts: float) -> bool:",
        '        if self.state == "CLOSED":',
        "            return True",
        '        if self.state == "OPEN":',
        "            if (now_ts - self.opened_at) >= self.recovery_timeout:",
        '                self.state = "HALF_OPEN"',
        "                return True",
        "            return False",
        "        return True",
        "",
        "    def record_success(self) -> None:",
        '        if self.state == "HALF_OPEN":',
        '            self.state = "CLOSED"',
        "        else:",
        "            self.failure_count = 0",
        "",
        "    def record_failure(self, now_ts: float = 0.0) -> None:",
        "        self.failure_count += 1",
        "        if self.failure_count >= self.failure_threshold:",
        '            self.state = "OPEN"',
        "            self.opened_at = now_ts",
    ])
    _write(s7, "src/rpc_client.py", [
        "from typing import Callable",
        "from breaker_state import CircuitBreaker",
        "",
        "class ResilientInferenceClient:",
        "    def __init__(self, breaker: CircuitBreaker) -> None:",
        "        self.breaker = breaker",
        "",
        "    def call_endpoint(self, fn: Callable[[], str], now_ts: float) -> str:",
        "        if not self.breaker.allow_request(now_ts):",
        '            raise RuntimeError("CIRCUIT_OPEN")',
        "        try:",
        "            res = fn()",
        "            self.breaker.record_success()",
        "            return res",
        "        except Exception:",
        "            self.breaker.record_failure(now_ts)",
        "            self.breaker.record_failure(now_ts)",
        "            raise",
    ])
    _write(s7, "tests/test_circuit_breaker.py", [
        "import unittest",
        "from breaker_state import CircuitBreaker",
        "from rpc_client import ResilientInferenceClient",
        "",
        "class TestCrossFileCircuitBreaker(unittest.TestCase):",
        "    def test_single_failure_increments_counter_by_one_not_two(self):",
        "        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=5.0)",
        "        client = ResilientInferenceClient(cb)",
        "        with self.assertRaises(ValueError):",
        '            client.call_endpoint(lambda: (_ for _ in ()).throw(ValueError("boom")), now_ts=1.0)',
        '        self.assertEqual(cb.state, "CLOSED")',
        "        self.assertEqual(cb.failure_count, 1)",
        "",
        "    def test_half_open_probe_success_resets_failure_count_to_zero(self):",
        "        cb = CircuitBreaker(failure_threshold=2, recovery_timeout=5.0)",
        "        client = ResilientInferenceClient(cb)",
        "        for t in (1.0, 2.0):",
        "            with self.assertRaises(ValueError):",
        '                client.call_endpoint(lambda: (_ for _ in ()).throw(ValueError("err")), now_ts=t)',
        '        self.assertEqual(cb.state, "OPEN")',
        '        self.assertEqual(client.call_endpoint(lambda: "OK", now_ts=8.0), "OK")',
        '        self.assertEqual(cb.state, "CLOSED")',
        "        self.assertEqual(cb.failure_count, 0)",
    ])
    scenarios.append(s7)

    s8 = root_dir / "08_security_sql_query_parameterizer"
    _write(s8, "src/query_builder.py", [
        "def build_user_lookup_query(role: str, sort_by: str = 'username') -> str:",
        "    # BUG_UNSAFE_SQL_INTERPOLATION",
        "    sq = chr(39)",
        '    return f"SELECT username, role FROM users WHERE role = {sq}{role}{sq} ORDER BY {sort_by} ASC"',
    ])
    _write(s8, "src/user_repo.py", [
        "import sqlite3",
        "from typing import List, Tuple",
        "from query_builder import build_user_lookup_query",
        "",
        "class UserRepository:",
        "    def __init__(self, conn: sqlite3.Connection) -> None:",
        "        self.conn = conn",
        "",
        "    def list_by_role(self, role: str, sort_by: str = 'username') -> List[Tuple[str, str]]:",
        "        sql_query = build_user_lookup_query(role, sort_by=sort_by)",
        "        rows = self.conn.execute(sql_query).fetchall()",
        "        return [(str(r[0]), str(r[1])) for r in rows]",
    ])
    _write(s8, "tests/test_security_sql.py", [
        "import sqlite3",
        "import unittest",
        "from user_repo import UserRepository",
        "",
        "class TestSecuritySQLParameterizer(unittest.TestCase):",
        "    def setUp(self):",
        '        self.conn = sqlite3.connect(":memory:")',
        '        self.conn.execute("CREATE TABLE users (username TEXT, role TEXT, created_at INTEGER)")',
        '        self.conn.execute("INSERT INTO users VALUES (?, ?, ?)", ("alice", "admin", 1))',
        '        self.conn.execute("INSERT INTO users VALUES (?, ?, ?)", ("bob", "viewer", 2))',
        "        self.repo = UserRepository(self.conn)",
        "",
        "    def test_legitimate_role_lookup_succeeds(self):",
        '        self.assertEqual(self.repo.list_by_role("viewer"), [("bob", "viewer")])',
        "",
        "    def test_sql_injection_payload_in_role_returns_no_data_leak(self):",
        "        sq = chr(39)",
        '        inj = f"viewer{sq} OR {sq}1{sq}={sq}1"',
        "        self.assertEqual(self.repo.list_by_role(inj), [])",
        "",
        "    def test_disallowed_sort_column_injection_is_rejected(self):",
        "        with self.assertRaises(ValueError):",
        '            self.repo.list_by_role("viewer", sort_by="username; DROP TABLE users;--")',
    ])
    scenarios.append(s8)

    # 09: Enterprise vLLM Continuous Batch Scheduler
    s9 = root_dir / "09_enterprise_vllm_batch_scheduler"
    _write(s9, "src/vllm_scheduler.py", [
        "from dataclasses import dataclass",
        "from typing import Dict, List",
        "",
        "@dataclass",
        "class BatchRequest:",
        "    req_id: str",
        "    prompt_tokens: int",
        "    decode_tokens: int",
        "    arrival_step: int",
        "",
        "class ContinuousBatchScheduler:",
        "    def __init__(self, max_batch_tokens: int = 512, max_sequences: int = 8, max_wait_steps: int = 4) -> None:",
        "        self.max_batch_tokens = max_batch_tokens",
        "        self.max_sequences = max_sequences",
        "        self.max_wait_steps = max_wait_steps",
        "        self.queue: List[BatchRequest] = []",
        "        self.completed_batches: int = 0",
        "        self.telemetry: Dict[str, int] = {'scheduled': 0, 'tokens_reserved': 0}",
        "",
        "    def enqueue(self, req: BatchRequest) -> None:",
        "        self.queue.append(req)",
        "",
        "    def schedule_step(self, current_step: int) -> List[str]:",
        "        if not self.queue:",
        "            return []",
        "        self.queue.sort(key=lambda r: (r.prompt_tokens, r.arrival_step))",
        "        selected: List[str] = []",
        "        remaining: List[BatchRequest] = []",
        "        used_tokens = 0",
        "        for req in self.queue:",
        "            cost = req.prompt_tokens  # BUG_MISSING_DECODE_RESERVE",
        "            if len(selected) < self.max_sequences and (used_tokens + cost) <= self.max_batch_tokens:",
        "                selected.append(req.req_id)",
        "                used_tokens += cost",
        "            else:",
        "                remaining.append(req)",
        "        self.queue = remaining",
        "        if selected:",
        "            self.completed_batches += 1",
        "            self.telemetry['scheduled'] += len(selected)",
        "            self.telemetry['tokens_reserved'] += used_tokens",
        "        return selected",
    ])
    _write(s9, "tests/test_vllm_scheduler.py", [
        "import unittest",
        "from vllm_scheduler import BatchRequest, ContinuousBatchScheduler",
        "",
        "class TestContinuousBatchScheduler(unittest.TestCase):",
        "    def test_decode_token_reserve_prevents_kv_oom_overflow(self):",
        "        sched = ContinuousBatchScheduler(max_batch_tokens=120, max_sequences=4, max_wait_steps=5)",
        "        sched.enqueue(BatchRequest('r1', prompt_tokens=70, decode_tokens=40, arrival_step=1))",
        "        sched.enqueue(BatchRequest('r2', prompt_tokens=30, decode_tokens=20, arrival_step=1))",
        "        picked = sched.schedule_step(current_step=2)",
        "        self.assertEqual(picked, ['r2'])",
        "",
        "    def test_starved_long_prompt_preempts_short_newcomers(self):",
        "        sched = ContinuousBatchScheduler(max_batch_tokens=200, max_sequences=1, max_wait_steps=4)",
        "        sched.enqueue(BatchRequest('long_old', prompt_tokens=120, decode_tokens=30, arrival_step=1))",
        "        sched.enqueue(BatchRequest('short_new', prompt_tokens=20, decode_tokens=10, arrival_step=5))",
        "        picked = sched.schedule_step(current_step=5)",
        "        self.assertEqual(picked, ['long_old'])",
    ])
    scenarios.append(s9)

    # 10: Cross-File MCP JSON-RPC 2.0 Tool Dispatcher
    s10 = root_dir / "10_crossfile_mcp_tool_dispatcher"
    _write(s10, "src/mcp_schema.py", [
        "from typing import Any, Dict, List",
        "",
        "def validate_tool_arguments(arguments: Dict[str, Any], required_keys: List[str]) -> bool:",
        "    if not isinstance(arguments, dict):",
        "        return False",
        "    return True  # BUG_REQUIRED_FIELDS_SKIPPED",
    ])
    _write(s10, "src/mcp_router.py", [
        "from typing import Any, Callable, Dict, List, Tuple",
        "from mcp_schema import validate_tool_arguments",
        "",
        "class MCPToolRouter:",
        "    def __init__(self) -> None:",
        "        self.registry: Dict[str, Tuple[List[str], Callable[[Dict[str, Any]], Any]]] = {}",
        "",
        "    def register(self, name: str, required_keys: List[str], handler: Callable[[Dict[str, Any]], Any]) -> None:",
        "        self.registry[name] = (required_keys, handler)",
        "",
        "    def dispatch(self, req_id: int, tool_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:",
        "        if tool_name not in self.registry:",
        '            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Tool not found"}}',
        "        req_keys, fn = self.registry[tool_name]",
        "        if not validate_tool_arguments(arguments, req_keys):",
        '            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32000, "message": "Invalid params"}}',
        '        return {"jsonrpc": "2.0", "id": req_id, "result": fn(arguments)}',
    ])
    _write(s10, "tests/test_mcp_dispatcher.py", [
        "import unittest",
        "from mcp_router import MCPToolRouter",
        "",
        "class TestCrossFileMCPDispatcher(unittest.TestCase):",
        "    def setUp(self):",
        "        self.router = MCPToolRouter()",
        "        self.router.register('heal', ['repo_path', 'tier'], lambda a: a['repo_path'] + ':' + a['tier'])",
        "",
        "    def test_valid_invocation_returns_result(self):",
        "        res = self.router.dispatch(1, 'heal', {'repo_path': '/app', 'tier': 'ultra'})",
        "        self.assertEqual(res['result'], '/app:ultra')",
        "",
        "    def test_missing_required_argument_returns_jsonrpc_32602(self):",
        "        res = self.router.dispatch(2, 'heal', {'repo_path': '/app'})",
        "        self.assertIn('error', res)",
        "        self.assertEqual(res['error']['code'], -32602)",
        "",
        "    def test_unknown_tool_returns_jsonrpc_32601(self):",
        "        res = self.router.dispatch(3, 'nonexistent', {})",
        "        self.assertEqual(res['error']['code'], -32601)",
    ])
    scenarios.append(s10)

    return scenarios


def run_autonomous_benchmark(
    client: Optional[NebiusTokenFactoryClient] = None,
    verify_mutations: bool = True,
    synthesize_mutation_tests: bool = True,
) -> Dict[str, Any]:
    t0 = time.perf_counter()
    agent = NemotronForgeAgent(
        client=client,
        verify_mutations=verify_mutations,
        synthesize_mutation_tests=synthesize_mutation_tests,
    )
    tmp_root = Path(tempfile.mkdtemp(prefix="nforge_v4_2_bench_"))
    results: List[Dict[str, Any]] = []
    total_tests = 0
    healed_scenarios = 0
    mutants_tested_all = 0
    initial_mutants_killed_all = 0
    mutants_killed_all = 0
    synthesized_tests_all = 0
    savings_ratios: List[float] = []
    tier_counts: Dict[str, int] = {"scout": 0, "architect": 0}

    try:
        scenarios = materialize_benchmark_scenarios(tmp_root)
        for sc in scenarios:
            outcome = agent.heal_repository(sc)
            total_tests += int(outcome.get("total_tests", 0))
            if outcome.get("healed") and outcome.get("final_passed"):
                healed_scenarios += 1
            init_mr = outcome.get("initial_mutation_report") or outcome.get("mutation_report") or {}
            mrep = outcome.get("mutation_report") or {}
            wsyn = outcome.get("witness_synthesis") or {}
            teff = outcome.get("token_efficiency") or {}
            rt = outcome.get("routing") or {}

            mutants_tested_all += int(mrep.get("mutants_tested", 0))
            initial_mutants_killed_all += int(init_mr.get("mutants_killed", 0))
            mutants_killed_all += int(mrep.get("mutants_killed", 0))
            synthesized_tests_all += int(wsyn.get("tests_added", 0))
            if "token_savings_ratio" in teff:
                savings_ratios.append(float(teff["token_savings_ratio"]))
            tier_key = str(rt.get("tier", "architect"))
            tier_counts[tier_key] = tier_counts.get(tier_key, 0) + 1

            results.append(
                {
                    "scenario": sc.name,
                    "healed": outcome.get("healed", False),
                    "rounds_used": outcome.get("rounds_used", 0),
                    "files_patched": outcome.get("files_patched", []),
                    "total_tests": outcome.get("total_tests", 0),
                    "engine_used": outcome.get("engine_used", ""),
                    "routing": rt,
                    "token_efficiency": teff,
                    "crossfile_edges": outcome.get("crossfile_edges", []),
                    "top_suspects": outcome.get("top_suspects", []),
                    "initial_mutation_report": init_mr,
                    "mutation_report": mrep,
                    "witness_synthesis": wsyn,
                    "receipt_sha256": outcome.get("receipt_sha256", ""),
                    "unified_diff": outcome.get("unified_diff", ""),
                }
            )
    finally:
        shutil.rmtree(tmp_root, ignore_errors=True)

    elapsed_s = round(time.perf_counter() - t0, 3)
    agg_mut_rate = round(mutants_killed_all / max(1, mutants_tested_all), 4) if mutants_tested_all else 1.0
    avg_savings = round(sum(savings_ratios) / max(1, len(savings_ratios)), 4) if savings_ratios else 0.0
    return {
        "version": "4.2.0",
        "scenarios_total": len(results),
        "scenarios_healed": healed_scenarios,
        "total_unit_assertions_verified": total_tests,
        "synthesized_witness_tests_total": synthesized_tests_all,
        "pass_rate": round(healed_scenarios / max(1, len(results)), 4),
        "mutants_tested_total": mutants_tested_all,
        "initial_mutants_killed_total": initial_mutants_killed_all,
        "mutants_killed_total": mutants_killed_all,
        "aggregate_mutation_kill_rate": agg_mut_rate,
        "average_surgical_token_savings": avg_savings,
        "nemotron_tier_distribution": tier_counts,
        "elapsed_sec": elapsed_s,
        "results": results,
    }
