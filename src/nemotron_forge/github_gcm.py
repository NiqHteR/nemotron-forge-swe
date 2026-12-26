# Windows Git Credential Manager (WSL2 Bridge) & Direct GitHub REST API Helper (V4.2).
from __future__ import annotations

import os
import pathlib
import subprocess
import urllib.parse
from typing import Dict, List, Optional, Tuple


def parse_git_credential_output(raw_text: str) -> Dict[str, str]:
    parsed: Dict[str, str] = {}
    for line in (raw_text or "").splitlines():
        s = line.strip()
        if not s or "=" not in s:
            continue
        k, v = s.split("=", 1)
        parsed[k.strip().lower()] = v.strip()
    return parsed


def query_windows_gcm_github_token(timeout_sec: float = 12.0) -> Tuple[Optional[str], Optional[str]]:
    """
    Safely queries Windows Git Credential Manager from WSL2 in non-interactive mode.
    Returns (token, username) in memory only — NEVER written to disk or logs.
    """
    gcm_bins: List[Tuple[List[str], str]] = [
        (["/mnt/c/Program Files/Git/mingw64/bin/git-credential-manager.exe", "get"], "WINDOWS_GCM_MINGW64"),
        (["/mnt/c/Program Files/Git/mingw64/libexec/git-core/git-credential-manager.exe", "get"], "WINDOWS_GCM_LIBEXEC"),
        (["/mnt/c/Program Files/Git/mingw64/bin/git-credential-manager-core.exe", "get"], "WINDOWS_GCM_CORE"),
        (["/mnt/c/Program Files/Git/cmd/git.exe", "credential", "fill"], "WINDOWS_GIT_CREDENTIAL_FILL"),
    ]
    env = dict(os.environ)
    env["GCM_INTERACTIVE"] = "never"
    env["GIT_TERMINAL_PROMPT"] = "0"
    req_payload = "protocol=https\nhost=github.com\n\n"

    for cmd, label in gcm_bins:
        exe = pathlib.Path(cmd[0])
        if not exe.is_file():
            continue
        try:
            proc = subprocess.run(
                cmd,
                input=req_payload,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                kv = parse_git_credential_output(proc.stdout)
                pw = kv.get("password", "").strip()
                if pw:
                    return pw, label
        except Exception:
            continue
    return None, None


def discover_github_token_multi_source(workspace_root: pathlib.Path) -> Tuple[Optional[str], str]:
    for ek in ("GITHUB_TOKEN", "GH_TOKEN", "GITHUB_PAT"):
        val = os.environ.get(ek, "").strip()
        if val:
            return val, f"ENV:{ek}"

    env_candidates = [
        workspace_root / ".env",
        pathlib.Path.home() / ".env",
        pathlib.Path.home() / ".github_env",
    ]
    cu = pathlib.Path("/mnt/c/Users")
    if cu.is_dir():
        for u in cu.iterdir():
            if u.is_dir() and u.name not in {"Public", "Default", "Default User", "All Users"}:
                env_candidates.append(u / ".env")
                env_candidates.append(u / ".github_env")

    for dp in env_candidates:
        try:
            if dp.is_file():
                for raw in dp.read_text(encoding="utf-8", errors="ignore").splitlines():
                    ln = raw.strip()
                    if not ln or ln.startswith("#") or "=" not in ln:
                        continue
                    if ln.startswith("export "):
                        ln = ln[7:].strip()
                    k, v = ln.split("=", 1)
                    if k.strip() in {"GITHUB_TOKEN", "GH_TOKEN", "GITHUB_PAT"} and v.strip():
                        return v.strip().strip('"').strip("'"), f"DOTENV:{dp.name}"
        except OSError:
            continue

    cred_files = [pathlib.Path.home() / ".git-credentials"]
    if cu.is_dir():
        for u in cu.iterdir():
            if u.is_dir() and u.name not in {"Public", "Default", "Default User", "All Users"}:
                cred_files.append(u / ".git-credentials")

    for gc in cred_files:
        try:
            if gc.is_file():
                for ln in gc.read_text(encoding="utf-8", errors="ignore").splitlines():
                    s = ln.strip()
                    if "github.com" in s and "://" in s and "@" in s:
                        parsed = urllib.parse.urlparse(s)
                        if parsed.password:
                            return urllib.parse.unquote(parsed.password), "GIT_CREDENTIALS_FILE"
        except OSError:
            continue

    gcm_tok, gcm_lbl = query_windows_gcm_github_token(timeout_sec=12.0)
    if gcm_tok and gcm_lbl:
        return gcm_tok, gcm_lbl

    return None, "BULUNAMADI"
