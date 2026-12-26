# Cross-File AST Module Import & Function Call-Graph Propagation Engine (V2.0).
from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple


@dataclass
class CrossFileGraphReport:
    module_to_relpath: Dict[str, str] = field(default_factory=dict)
    file_imports: Dict[str, List[str]] = field(default_factory=dict)
    symbol_edges: List[Tuple[str, str]] = field(default_factory=list)  # (caller_file::fn, callee_file::fn)

    def neighbors_of_file(self, rel_file: str) -> Set[str]:
        out: Set[str] = set()
        for imported in self.file_imports.get(rel_file, []):
            out.add(imported)
        for src, dsts in self.file_imports.items():
            if rel_file in dsts:
                out.add(src)
        return out


class CrossFileDependencyAnalyzer:
    @staticmethod
    def build_graph(repo_dir: Path) -> CrossFileGraphReport:
        repo_dir = repo_dir.resolve()
        module_to_rel: Dict[str, str] = {}
        defined_funcs: Dict[str, Set[str]] = {}
        trees: Dict[str, ast.AST] = {}

        for py_file in sorted(repo_dir.rglob("*.py")):
            rel = py_file.relative_to(repo_dir).as_posix()
            if rel.startswith(".") or "__pycache__" in rel:
                continue
            try:
                src = py_file.read_text(encoding="utf-8")
                tree = ast.parse(src, filename=rel)
            except SyntaxError:
                continue
            trees[rel] = tree

            stem_parts = list(py_file.relative_to(repo_dir).with_suffix("").parts)
            if stem_parts and stem_parts[0] == "src":
                mod_dotted = ".".join(stem_parts[1:])
            else:
                mod_dotted = ".".join(stem_parts)
            if mod_dotted.endswith(".__init__"):
                mod_dotted = mod_dotted[: -len(".__init__")]
            if mod_dotted:
                module_to_rel[mod_dotted] = rel
                module_to_rel[stem_parts[-1]] = rel

            fns: Set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    fns.add(node.name)
            defined_funcs[rel] = fns

        file_imports: Dict[str, List[str]] = {rel: [] for rel in trees}
        imported_symbols: Dict[str, Dict[str, str]] = {rel: {} for rel in trees}  # rel -> {local_alias: target_rel}

        for rel, tree in trees.items():
            imp_set: Set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        target_rel = module_to_rel.get(alias.name) or module_to_rel.get(alias.name.split(".")[-1])
                        if target_rel and target_rel != rel:
                            imp_set.add(target_rel)
                            imported_symbols[rel][alias.asname or alias.name.split(".")[-1]] = target_rel
                elif isinstance(node, ast.ImportFrom):
                    mod_name = (node.module or "").lstrip(".")
                    target_rel = module_to_rel.get(mod_name) or module_to_rel.get(mod_name.split(".")[-1] if mod_name else "")
                    if target_rel and target_rel != rel:
                        imp_set.add(target_rel)
                        for alias in node.names:
                            imported_symbols[rel][alias.asname or alias.name] = target_rel
                    else:
                        for alias in node.names:
                            cand_rel = module_to_rel.get(alias.name)
                            if cand_rel and cand_rel != rel:
                                imp_set.add(cand_rel)
                                imported_symbols[rel][alias.asname or alias.name] = cand_rel
            file_imports[rel] = sorted(imp_set)

        edges: Set[Tuple[str, str]] = set()
        for rel, tree in trees.items():
            if rel.startswith("tests/") or "/tests/" in rel:
                continue
            sym_map = imported_symbols.get(rel, {})
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    caller_id = f"{rel}::{node.name}"
                    for sub in ast.walk(node):
                        if isinstance(sub, ast.Call):
                            if isinstance(sub.func, ast.Name) and sub.func.id in sym_map:
                                tgt_rel = sym_map[sub.func.id]
                                edges.add((caller_id, f"{tgt_rel}::{sub.func.id}"))
                            elif isinstance(sub.func, ast.Attribute) and isinstance(sub.func.value, ast.Name):
                                base_alias = sub.func.value.id
                                if base_alias in sym_map:
                                    tgt_rel = sym_map[base_alias]
                                    if sub.func.attr in defined_funcs.get(tgt_rel, set()):
                                        edges.add((caller_id, f"{tgt_rel}::{sub.func.attr}"))

        return CrossFileGraphReport(
            module_to_relpath=module_to_rel,
            file_imports=file_imports,
            symbol_edges=sorted(edges),
        )
