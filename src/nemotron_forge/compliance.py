# Strict Hackathon Compliance & Secret-Hygiene Enforcer (V3.0).
from __future__ import annotations

import pathlib
import re
import urllib.parse
from typing import Dict, List, Mapping


class ComplianceViolationError(RuntimeError):
    pass


OFFICIAL_NEBIUS_TOKEN_FACTORY_HOSTS = {
    "api.tokenfactory.nebius.com",
    "api.studio.nebius.com",
    "api.studio.nebius.ai",
}

FORBIDDEN_THIRD_PARTY_ROUTERS = (
    "openrouter.ai",
    "together.xyz",
    "together.ai",
    "fireworks.ai",
    "groq.com",
    "deepinfra.com",
    "anyscale.com",
    "replicate.com",
    "perplexity.ai",
    "helicone.ai",
    "portkey.ai",
    "litellm",
    "api-inference.huggingface.co",
    "router.huggingface.co",
    "openai.com",
    "anthropic.com",
)

FORBIDDEN_PROXY_HEADERS = (
    "x-openrouter-",
    "x-litellm-",
    "x-portkey-",
    "x-helicone-",
)

DEFAULT_NVIDIA_NEMOTRON_MODELS = (
    "nvidia/Llama-3_1-Nemotron-Ultra-253B-v1",
    "nvidia/Llama-3_3-Nemotron-Super-49B-v1",
    "nvidia/Llama-3.1-Nemotron-70B-Instruct-HF",
    "nvidia/Llama-3_1-Nemotron-Nano-8B-v1",
    "nvidia/Nemotron-4-340B-Instruct",
)

FORBIDDEN_CLOSED_MODEL_PREFIXES = (
    "gpt-3.5",
    "gpt-4",
    "o1-",
    "o3-",
    "claude-",
    "gemini-",
    "command-r",
)

SECRET_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9]{24,}"),
    re.compile(r"ghp_[A-Za-z0-9]{24,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{24,}"),
)


class NebiusComplianceGuard:
    @staticmethod
    def validate_endpoint(base_url: str, allow_nebius_cloud_self_hosted: bool = True) -> Dict[str, str]:
        if not base_url or not isinstance(base_url, str):
            raise ComplianceViolationError("Base URL bos olamaz.")

        parsed = urllib.parse.urlparse(base_url.strip())
        if parsed.scheme not in {"https", "http"}:
            raise ComplianceViolationError(f"Gecersiz protokol: {parsed.scheme}")

        host = (parsed.hostname or "").lower().strip()
        if not host:
            raise ComplianceViolationError(f"Gecersiz URL host: {base_url}")

        lowered_full = base_url.lower()
        for banned in FORBIDDEN_THIRD_PARTY_ROUTERS:
            if banned in host or banned in lowered_full:
                raise ComplianceViolationError(
                    f"YASAKLI UCUNCU PARTI ROUTER ENGELLENDI: '{banned}' ({base_url}). "
                    "Yalnizca dogrudan Nebius Token Factory API veya Nebius AI Cloud kullanilabilir."
                )

        if host in OFFICIAL_NEBIUS_TOKEN_FACTORY_HOSTS:
            if parsed.scheme != "https":
                raise ComplianceViolationError("Nebius Token Factory API HTTPS zorunludur.")
            return {
                "host": host,
                "mode": "DIRECT_NEBIUS_TOKEN_FACTORY",
                "normalized_base_url": f"https://{host}{parsed.path.rstrip('/') or '/v1'}",
            }

        if allow_nebius_cloud_self_hosted and (
            host.endswith(".nebius.cloud") or host.endswith(".nebius.com") or host.endswith(".nebius.ai")
        ):
            return {
                "host": host,
                "mode": "NEBIUS_AI_CLOUD_DEDICATED_GPU",
                "normalized_base_url": f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/') or '/v1'}",
            }

        raise ComplianceViolationError(
            f"Dogrulanmamis cikarim sunucusu: '{host}'. "
            f"Resmi Nebius Token Factory ({sorted(OFFICIAL_NEBIUS_TOKEN_FACTORY_HOSTS)}) "
            "veya *.nebius.cloud GPU ucu zorunludur."
        )

    @staticmethod
    def validate_model(model_id: str) -> Dict[str, str]:
        if not model_id or not isinstance(model_id, str):
            raise ComplianceViolationError("Model kimligi bos olamaz.")

        cleaned = model_id.strip()
        low = cleaned.lower()
        for closed in FORBIDDEN_CLOSED_MODEL_PREFIXES:
            if low.startswith(closed) or f"/{closed}" in low:
                raise ComplianceViolationError(
                    f"Kapali agirlikli model engellendi: '{cleaned}'. "
                    "Acik agirlikli NVIDIA / Nemotron modeli zorunludur."
                )

        is_nvidia_open = low.startswith("nvidia/") or "nemotron" in low or "openshell" in low
        if not is_nvidia_open:
            raise ComplianceViolationError(
                f"Best Use of NVIDIA & cekirdek kurali geregi acik agirlikli NVIDIA/Nemotron modeli secilmelidir: '{cleaned}'"
            )

        tier = "DEEP_ARCHITECT" if ("253b" in low or "340b" in low or "ultra" in low or "70b" in low) else "FAST_SCOUT"
        return {"model_id": cleaned, "family": "NVIDIA_NEMOTRON_OPEN_WEIGHTS", "tier": tier}

    @staticmethod
    def inspect_response_headers(headers: Mapping[str, str]) -> None:
        for k in headers.keys():
            lk = k.lower()
            for banned_hdr in FORBIDDEN_PROXY_HEADERS:
                if lk.startswith(banned_hdr):
                    raise ComplianceViolationError(
                        f"Yanit basliklarinda ucuncu parti router izi saptandi: {k}"
                    )

    @staticmethod
    def scan_for_leaked_secrets(repo_root: pathlib.Path) -> List[str]:
        leaks: List[str] = []
        for p in sorted(repo_root.rglob("*")):
            if p.is_dir():
                continue
            rel = p.relative_to(repo_root).as_posix()
            if rel.startswith(".git/") or "__pycache__" in rel or rel in {".env", ".nebius_env"}:
                continue
            if p.suffix.lower() in {".png", ".mp4", ".zip", ".pyc"}:
                continue
            try:
                txt = p.read_text(encoding="utf-8", errors="ignore")
                for pat in SECRET_PATTERNS:
                    if pat.search(txt):
                        leaks.append(rel)
                        break
            except OSError:
                continue
        return leaks

    @staticmethod
    def audit_repository(repo_root: pathlib.Path) -> Dict[str, object]:
        issues: List[str] = []
        license_file = repo_root / "LICENSE"
        osi_license = "MISSING"
        if not license_file.is_file():
            issues.append("Kok dizinde LICENSE dosyasi eksik.")
        else:
            txt = license_file.read_text(encoding="utf-8", errors="ignore")
            if "Apache License" in txt and "Version 2.0" in txt:
                osi_license = "Apache-2.0"
            elif "MIT License" in txt:
                osi_license = "MIT"
            else:
                issues.append("LICENSE dosyasi taninan OSI (Apache-2.0 / MIT) imzasi icermiyor.")

        required_rel = [
            "pyproject.toml",
            "README.md",
            ".gitignore",
            ".github/workflows/ci.yml",
            ".github/workflows/pages.yml",
            "src/nemotron_forge/compliance.py",
            "src/nemotron_forge/nemotron_router.py",
            "src/nemotron_forge/mutation_test_synthesizer.py",
            "src/nemotron_forge/token_factory_client.py",
            "src/nemotron_forge/crossfile_dependency_graph.py",
            "src/nemotron_forge/ast_fault_localizer.py",
            "src/nemotron_forge/surgical_patcher.py",
            "src/nemotron_forge/mutation_verifier.py",
            "src/nemotron_forge/autonomous_swe_agent.py",
            "src/nemotron_forge/live_server.py",
            "src/nemotron_forge/cli.py",
            "docs/index.html",
            "tests/test_nemotron_forge.py",
        ]
        missing = [r for r in required_rel if not (repo_root / r).is_file()]
        if missing:
            issues.append(f"Eksik zorunlu dosyalar: {missing}")

        leaks = NebiusComplianceGuard.scan_for_leaked_secrets(repo_root)
        if leaks:
            issues.append(f"Izlenen dosyalarda gizli anahtar izi saptandi: {leaks}")

        return {
            "passed": len(issues) == 0,
            "version": "3.0.0",
            "osi_license": osi_license,
            "secret_leaks": leaks,
            "missing_files": missing,
            "issues": issues,
        }
