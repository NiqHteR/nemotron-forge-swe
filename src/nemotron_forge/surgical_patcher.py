# Multi-Format Surgical Patch Applier (SEARCH/REPLACE Hunks + JSON Patch Hunks + Full-File Fallback).
from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Tuple


class SurgicalPatchError(RuntimeError):
    pass


class SurgicalPatchEngine:
    FENCED_FILE_BLOCK_RE = re.compile(
        r"###\s*FILE:\s*([^\r\n]+)\r?\n<<<<<<< SEARCH\r?\n(.*?)\r?\n=======\r?\n(.*?)\r?\n>>>>>>> REPLACE",
        flags=re.DOTALL,
    )

    @staticmethod
    def apply_hunks_to_text(original_text: str, hunks: List[Tuple[str, str]], rel_file: str = "") -> str:
        updated = original_text
        for idx, (search_block, replace_block) in enumerate(hunks, start=1):
            if search_block in updated:
                updated = updated.replace(search_block, replace_block, 1)
                continue
            # Whitespace-normalized line fallback if trailing spaces differed
            orig_lines = updated.splitlines()
            srch_lines = search_block.splitlines()
            matched_at = -1
            if srch_lines:
                for i in range(0, len(orig_lines) - len(srch_lines) + 1):
                    window = [ln.rstrip() for ln in orig_lines[i : i + len(srch_lines)]]
                    target_w = [ln.rstrip() for ln in srch_lines]
                    if window == target_w:
                        matched_at = i
                        break
            if matched_at >= 0:
                new_lines = (
                    orig_lines[:matched_at]
                    + replace_block.splitlines()
                    + orig_lines[matched_at + len(srch_lines) :]
                )
                updated = "\n".join(new_lines) + ("\n" if original_text.endswith("\n") else "")
            else:
                raise SurgicalPatchError(
                    f"Cerrahi SEARCH blogu eslesmedi ({rel_file} hunk #{idx})."
                )
        return updated

    @classmethod
    def parse_llm_patch_response(
        cls,
        raw_text: str,
        existing_sources: Dict[str, str],
    ) -> Optional[Dict[str, str]]:
        if not raw_text or not raw_text.strip():
            return None

        # Format A: ### FILE: path + <<<<<<< SEARCH / ======= / >>>>>>> REPLACE blocks
        matches = list(cls.FENCED_FILE_BLOCK_RE.finditer(raw_text))
        if matches:
            grouped: Dict[str, List[Tuple[str, str]]] = {}
            for m in matches:
                rel_path = m.group(1).strip().strip("`").strip()
                grouped.setdefault(rel_path, []).append((m.group(2), m.group(3)))
            patched: Dict[str, str] = {}
            try:
                for rel_path, hunks in grouped.items():
                    base_src = existing_sources.get(rel_path, "")
                    patched[rel_path] = cls.apply_hunks_to_text(base_src, hunks, rel_file=rel_path)
                if patched:
                    return patched
            except SurgicalPatchError:
                pass

        # Format B: JSON {"patches": [{"file": "...", "search": "...", "replace": "..."}]} or {"files": {...}}
        cleaned = raw_text.strip()
        fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
        if fence:
            cleaned = fence.group(1)
        else:
            b_start = cleaned.find("{")
            b_end = cleaned.rfind("}")
            if b_start != -1 and b_end > b_start:
                cleaned = cleaned[b_start : b_end + 1]

        try:
            obj = json.loads(cleaned)
        except Exception:
            return None

        if not isinstance(obj, dict):
            return None

        if isinstance(obj.get("patches"), list):
            grouped_j: Dict[str, List[Tuple[str, str]]] = {}
            for item in obj["patches"]:
                if isinstance(item, dict) and "file" in item and "search" in item and "replace" in item:
                    grouped_j.setdefault(str(item["file"]), []).append(
                        (str(item["search"]), str(item["replace"]))
                    )
            if grouped_j:
                try:
                    out_j: Dict[str, str] = {}
                    for rel_path, hunks in grouped_j.items():
                        base_src = existing_sources.get(rel_path, "")
                        out_j[rel_path] = cls.apply_hunks_to_text(base_src, hunks, rel_file=rel_path)
                    return out_j
                except SurgicalPatchError:
                    pass

        if isinstance(obj.get("files"), dict):
            return {str(k): str(v) for k, v in obj["files"].items()}

        return None
