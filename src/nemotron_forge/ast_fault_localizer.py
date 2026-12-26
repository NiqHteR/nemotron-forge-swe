# Cross-File Propagated Ochiai Spectrum-Based Fault Localization (SBFL) Engine (V2.0).
from __future__ import annotations

import ast
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple

from .crossfile_dependency_graph import CrossFileDependencyAnalyzer


@dataclass
class FunctionSpan:
    rel_file: str
    qualname: str
    start_line: int
    end_line: int
    complexity: int
    calls: List[str]
    risk_signals: List[str]


@dataclass
class FaultCandidate:
    rel_file: str
    qualname: str
    start_line: int
    end_line: int
    ochiai_score: float
    crossfile_bonus: float
    composite_score: float
    failing_hits: int
    passing_hits: int
    risk_signals: List[str]
    linked_files: List[str] = field(default_factory=list)
    source_excerpt: str = ""


def compute_ochiai(n_ef: int, n_nf: int, n_ep: int) -> float:
    if n_ef <= 0:
        return 0.0
    denom = math.sqrt(float((n_ef + n_nf) * (n_ef + n_ep)))
    return round(n_ef / denom, 6) if denom > 0 else 0.0


class ASTRepositoryAnalyzer:
    @staticmethod
    def index_repository(repo_dir: Path) -> Dict[str, List[FunctionSpan]]:
        index: Dict[str, List[FunctionSpan]] = {}
        for py_file in sorted(repo_dir.rglob("*.py")):
            rel = py_file.relative_to(repo_dir).as_posix()
            if rel.startswith("tests/") or "/tests/" in rel or rel.startswith("."):
                continue
            try:
                src = py_file.read_text(encoding="utf-8")
                tree = ast.parse(src, filename=rel)
            except SyntaxError:
                continue

            spans: List[FunctionSpan] = []
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    start = getattr(node, "lineno", 1)
                    end = getattr(node, "end_lineno", start)
                    complexity = 1
                    calls: List[str] = []
                    risks: Set[str] = set()

                    for sub in ast.walk(node):
                        if isinstance(sub, (ast.If, ast.For, ast.While, ast.ExceptHandler, ast.With, ast.BoolOp)):
                            complexity += 1
                        if isinstance(sub, ast.Call):
                            if isinstance(sub.func, ast.Name):
                                calls.append(sub.func.id)
                                if sub.func.id == "int":
                                    risks.add("integer_truncation_cast")
                            elif isinstance(sub.func, ast.Attribute):
                                calls.append(sub.func.attr)
                        if isinstance(sub, ast.Compare):
                            for op in sub.ops:
                                if isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE)):
                                    risks.add("boundary_inequality_operator")
                        if isinstance(sub, ast.BinOp) and isinstance(sub.op, ast.FloorDiv):
                            risks.add("floor_division_precision")
                        if isinstance(sub, ast.JoinedStr):
                            for val in sub.values:
                                if isinstance(val, ast.Constant) and isinstance(val.value, str):
                                    up = val.value.upper()
                                    if "SELECT " in up or "WHERE " in up or "DELETE " in up:
                                        risks.add("raw_sql_fstring_interpolation")

                    spans.append(
                        FunctionSpan(
                            rel_file=rel,
                            qualname=node.name,
                            start_line=start,
                            end_line=end,
                            complexity=complexity,
                            calls=calls,
                            risk_signals=sorted(risks),
                        )
                    )
            index[rel] = spans
        return index


class ASTSpectrumFaultLocalizer:
    TB_PATTERN = re.compile(r'File "([^"]+)", line (\d+), in ([A-Za-z0-9_<>]+)')

    def __init__(self, repo_dir: Path) -> None:
        self.repo_dir = repo_dir.resolve()

    def _build_env(self) -> Dict[str, str]:
        env = dict(os.environ)
        src_dir = self.repo_dir / "src"
        tests_dir = self.repo_dir / "tests"
        pp_entries = [str(self.repo_dir)]
        if tests_dir.is_dir():
            pp_entries.insert(0, str(tests_dir))
        if src_dir.is_dir():
            pp_entries.insert(0, str(src_dir))
        existing_pp = env.get("PYTHONPATH", "")
        if existing_pp:
            pp_entries.append(existing_pp)
        env["PYTHONPATH"] = os.pathsep.join(pp_entries)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        return env

    def discover_unittest_ids(self) -> List[str]:
        code = (
            "import unittest\n"
            "suite = unittest.defaultTestLoader.discover('tests')\n"
            "ids = []\n"
            "def walk(s):\n"
            "    for x in s:\n"
            "        if isinstance(x, unittest.TestSuite): walk(x)\n"
            "        else: ids.append(x.id())\n"
            "walk(suite)\n"
            "for i in ids: print(i)\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(self.repo_dir),
            env=self._build_env(),
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]

    def run_test_suite_summary(self) -> Dict[str, object]:
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
            cwd=str(self.repo_dir),
            env=self._build_env(),
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
        combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
        ran_match = re.search(r"Ran (\d+) tests?", combined)
        total = int(ran_match.group(1)) if ran_match else 0
        passed = proc.returncode == 0 and total > 0
        return {
            "passed": passed,
            "returncode": proc.returncode,
            "total_tests": total,
            "output": combined.strip(),
        }

    def localize(self, top_k: int = 6) -> Tuple[List[FaultCandidate], Dict[str, object]]:
        ast_index = ASTRepositoryAnalyzer.index_repository(self.repo_dir)
        dep_graph = CrossFileDependencyAnalyzer.build_graph(self.repo_dir)
        test_ids = self.discover_unittest_ids()
        env = self._build_env()

        total_failed = 0
        total_passed = 0
        fail_outputs: List[str] = []
        spectrum: Dict[Tuple[str, str], List[int]] = {}
        for rel_file, spans in ast_index.items():
            for sp in spans:
                spectrum[(rel_file, sp.qualname)] = [0, 0, 0]

        for tid in test_ids:
            runner = (
                "import os, sys, unittest\n"
                f"repo_root = os.path.realpath({str(self.repo_dir)!r})\n"
                "touched = set()\n"
                "def tracer(frame, event, arg):\n"
                "    if event == 'line':\n"
                "        fn = os.path.realpath(frame.f_code.co_filename)\n"
                "        if fn.startswith(repo_root + os.sep):\n"
                "            rel = fn[len(repo_root)+1:].replace(chr(92), '/')\n"
                "            touched.add((rel, frame.f_lineno))\n"
                "    return tracer\n"
                f"suite = unittest.defaultTestLoader.loadTestsFromName({tid!r})\n"
                "res = unittest.TestResult()\n"
                "sys.settrace(tracer)\n"
                "suite.run(res)\n"
                "sys.settrace(None)\n"
                "ok = res.wasSuccessful()\n"
                "print('__RESULT__:' + ('PASS' if ok else 'FAIL'))\n"
                "for rf, ln in sorted(touched):\n"
                "    print(f'__COV__:{rf}:{ln}')\n"
                "for _, tb in res.failures + res.errors:\n"
                "    print('__TB__:' + tb)\n"
            )
            try:
                proc = subprocess.run(
                    [sys.executable, "-c", runner],
                    cwd=str(self.repo_dir),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=8,
                    check=False,
                )
                out = proc.stdout or ""
            except subprocess.TimeoutExpired as exc:
                raw_so = exc.stdout.decode("utf-8", errors="ignore") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
                out = raw_so + "\n__RESULT__:FAIL\n__TB__:TimeoutExpired (probable infinite loop in target function)"

            is_pass = "__RESULT__:PASS" in out
            if is_pass:
                total_passed += 1
            else:
                total_failed += 1
                fail_outputs.append(f"[{tid}]\n{out}")

            covered_lines: Set[Tuple[str, int]] = set()
            for ln in out.splitlines():
                if ln.startswith("__COV__:"):
                    parts = ln.split(":", 2)
                    if len(parts) == 3 and parts[2].isdigit():
                        covered_lines.add((parts[1], int(parts[2])))

            tb_frames: Set[Tuple[str, int]] = set()
            if not is_pass:
                for m in self.TB_PATTERN.finditer(out):
                    fpath, lno = m.group(1), int(m.group(2))
                    try:
                        rel_tb = Path(fpath).resolve().relative_to(self.repo_dir).as_posix()
                        tb_frames.add((rel_tb, lno))
                    except Exception:
                        continue

            for rel_file, spans in ast_index.items():
                for sp in spans:
                    hit = any(
                        rf == rel_file and sp.start_line <= lno <= sp.end_line
                        for rf, lno in covered_lines
                    )
                    if hit:
                        if is_pass:
                            spectrum[(rel_file, sp.qualname)][1] += 1
                        else:
                            spectrum[(rel_file, sp.qualname)][0] += 1
                    tb_hit = any(
                        rf == rel_file and sp.start_line <= lno <= sp.end_line
                        for rf, lno in tb_frames
                    )
                    if tb_hit:
                        spectrum[(rel_file, sp.qualname)][2] += 1

        # Base Ochiai per function & max Ochiai per file for cross-file propagation
        base_ochiai: Dict[Tuple[str, str], float] = {}
        file_max_ochiai: Dict[str, float] = {rf: 0.0 for rf in ast_index}
        for rel_file, spans in ast_index.items():
            for sp in spans:
                n_ef, n_ep, _ = spectrum[(rel_file, sp.qualname)]
                n_nf = max(0, total_failed - n_ef)
                sc = compute_ochiai(n_ef=n_ef, n_nf=n_nf, n_ep=n_ep)
                base_ochiai[(rel_file, sp.qualname)] = sc
                if sc > file_max_ochiai[rel_file]:
                    file_max_ochiai[rel_file] = sc

        candidates: List[FaultCandidate] = []
        for rel_file, spans in ast_index.items():
            src_lines = (self.repo_dir / rel_file).read_text(encoding="utf-8").splitlines()
            neighbor_files = sorted(
                nf for nf in dep_graph.neighbors_of_file(rel_file)
                if not nf.startswith("tests/")
            )
            max_neighbor_score = max((file_max_ochiai.get(nf, 0.0) for nf in neighbor_files), default=0.0)

            for sp in spans:
                n_ef, n_ep, tb_hits = spectrum[(rel_file, sp.qualname)]
                ochiai = base_ochiai[(rel_file, sp.qualname)]
                # If a test timed out before printing __COV__, include risk-bearing functions too
                if n_ef == 0 and tb_hits == 0 and max_neighbor_score == 0.0 and not sp.risk_signals:
                    continue
                cross_bonus = round(0.15 * max_neighbor_score, 6) if neighbor_files else 0.0
                risk_bonus = 0.04 * len(sp.risk_signals) + 0.12 * min(tb_hits, 3)
                composite = round(ochiai + cross_bonus + risk_bonus, 6)
                excerpt = "\n".join(
                    f"{idx}: {src_lines[idx - 1]}"
                    for idx in range(sp.start_line, min(sp.end_line, len(src_lines)) + 1)
                )
                candidates.append(
                    FaultCandidate(
                        rel_file=rel_file,
                        qualname=sp.qualname,
                        start_line=sp.start_line,
                        end_line=sp.end_line,
                        ochiai_score=ochiai,
                        crossfile_bonus=cross_bonus,
                        composite_score=composite,
                        failing_hits=n_ef,
                        passing_hits=n_ep,
                        risk_signals=sp.risk_signals,
                        linked_files=neighbor_files,
                        source_excerpt=excerpt,
                    )
                )

        candidates.sort(key=lambda c: (-c.composite_score, -c.ochiai_score, c.rel_file, c.start_line))
        diag = {
            "total_tests": total_failed + total_passed,
            "failed_tests": total_failed,
            "passed_tests": total_passed,
            "crossfile_edges": dep_graph.symbol_edges,
            "file_imports": dep_graph.file_imports,
            "failure_logs": "\n".join(fail_outputs)[:4500],
        }
        return candidates[:top_k], diag
