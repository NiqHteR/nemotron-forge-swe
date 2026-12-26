# Automated AST Mutation Testing Verifier for Patched Repositories (V2.0).
from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple

from .ast_fault_localizer import ASTSpectrumFaultLocalizer


@dataclass
class MutantSpec:
    rel_file: str
    lineno: int
    description: str
    mutated_source: str


class ASTMutationVerifier:
    @staticmethod
    def generate_mutants(rel_file: str, source_code: str, max_mutants: int = 4) -> List[MutantSpec]:
        try:
            tree = ast.parse(source_code, filename=rel_file)
        except SyntaxError:
            return []

        mutants: List[MutantSpec] = []

        # Collect candidate AST node positions (lineno, col_offset, type)
        targets: List[Tuple[int, int, str]] = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Compare) and len(node.ops) == 1:
                op = node.ops[0]
                if isinstance(op, (ast.Lt, ast.LtE, ast.Gt, ast.GtE, ast.Eq, ast.NotEq, ast.In, ast.NotIn)):
                    targets.append((node.lineno, node.col_offset, f"compare:{type(op).__name__}"))
            elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
                targets.append((node.lineno, node.col_offset, f"binop:{type(node.op).__name__}"))
            elif isinstance(node, ast.Constant) and isinstance(node.value, bool):
                targets.append((node.lineno, node.col_offset, f"bool:{node.value}"))

        # Deduplicate and build single-point AST clones
        seen = set()
        for lineno, col, kind in targets:
            if len(mutants) >= max_mutants:
                break
            if (lineno, col, kind) in seen:
                continue
            seen.add((lineno, col, kind))

            cloned = ast.parse(source_code, filename=rel_file)
            applied_desc = ""

            for cnode in ast.walk(cloned):
                if getattr(cnode, "lineno", -1) == lineno and getattr(cnode, "col_offset", -1) == col:
                    if kind.startswith("compare:") and isinstance(cnode, ast.Compare) and len(cnode.ops) == 1:
                        op = cnode.ops[0]
                        if isinstance(op, ast.Lt):
                            cnode.ops[0] = ast.GtE()
                            applied_desc = f"line {lineno}: `<` -> `>=`"
                        elif isinstance(op, ast.LtE):
                            cnode.ops[0] = ast.Gt()
                            applied_desc = f"line {lineno}: `<=` -> `>`"
                        elif isinstance(op, ast.Gt):
                            cnode.ops[0] = ast.LtE()
                            applied_desc = f"line {lineno}: `>` -> `<=`"
                        elif isinstance(op, ast.GtE):
                            cnode.ops[0] = ast.Lt()
                            applied_desc = f"line {lineno}: `>=` -> `<`"
                        elif isinstance(op, ast.Eq):
                            cnode.ops[0] = ast.NotEq()
                            applied_desc = f"line {lineno}: `==` -> `!=`"
                        elif isinstance(op, ast.NotEq):
                            cnode.ops[0] = ast.Eq()
                            applied_desc = f"line {lineno}: `!=` -> `==`"
                        elif isinstance(op, ast.In):
                            cnode.ops[0] = ast.NotIn()
                            applied_desc = f"line {lineno}: `in` -> `not in`"
                        elif isinstance(op, ast.NotIn):
                            cnode.ops[0] = ast.In()
                            applied_desc = f"line {lineno}: `not in` -> `in`"
                        break
                    elif kind.startswith("binop:") and isinstance(cnode, ast.BinOp):
                        if isinstance(cnode.op, ast.Add):
                            cnode.op = ast.Sub()
                            applied_desc = f"line {lineno}: `+` -> `-`"
                        elif isinstance(cnode.op, ast.Sub):
                            cnode.op = ast.Add()
                            applied_desc = f"line {lineno}: `-` -> `+`"
                        elif isinstance(cnode.op, ast.Mult):
                            cnode.op = ast.FloorDiv()
                            applied_desc = f"line {lineno}: `*` -> `//`"
                        elif isinstance(cnode.op, ast.Div):
                            cnode.op = ast.FloorDiv()
                            applied_desc = f"line {lineno}: `/` -> `//`"
                        break
                    elif kind.startswith("bool:") and isinstance(cnode, ast.Constant) and isinstance(cnode.value, bool):
                        cnode.value = not cnode.value
                        applied_desc = f"line {lineno}: `{not cnode.value}` -> `{cnode.value}`"
                        break

            if applied_desc:
                try:
                    ast.fix_missing_locations(cloned)
                    mutated_code = ast.unparse(cloned) + "\n"
                    mutants.append(
                        MutantSpec(
                            rel_file=rel_file,
                            lineno=lineno,
                            description=applied_desc,
                            mutated_source=mutated_code,
                        )
                    )
                except Exception:
                    continue

        return mutants

    @classmethod
    def evaluate_patch_resilience(
        cls,
        repo_dir: Path,
        patched_rel_files: List[str],
        max_mutants_total: int = 4,
    ) -> Dict[str, object]:
        repo_dir = repo_dir.resolve()
        localizer = ASTSpectrumFaultLocalizer(repo_dir)

        all_mutants: List[MutantSpec] = []
        per_file_cap = max(1, max_mutants_total // max(1, len(patched_rel_files)))
        for rel in patched_rel_files:
            fpath = repo_dir / rel
            if fpath.is_file():
                src = fpath.read_text(encoding="utf-8")
                all_mutants.extend(
                    cls.generate_mutants(rel, src, max_mutants=per_file_cap + 1)
                )
        all_mutants = all_mutants[:max_mutants_total]

        if not all_mutants:
            return {
                "mutants_tested": 0,
                "mutants_killed": 0,
                "mutation_kill_rate": 1.0,
                "details": [],
            }

        killed = 0
        details: List[Dict[str, object]] = []
        for m in all_mutants:
            target_path = repo_dir / m.rel_file
            original_src = target_path.read_text(encoding="utf-8")
            try:
                target_path.write_text(m.mutated_source, encoding="utf-8", newline="\n")
                res = localizer.run_test_suite_summary()
                was_killed = not bool(res["passed"])
                if was_killed:
                    killed += 1
                details.append(
                    {
                        "file": m.rel_file,
                        "mutation": m.description,
                        "killed": was_killed,
                    }
                )
            finally:
                target_path.write_text(original_src, encoding="utf-8", newline="\n")

        return {
            "mutants_tested": len(all_mutants),
            "mutants_killed": killed,
            "mutation_kill_rate": round(killed / len(all_mutants), 4),
            "details": details,
        }
