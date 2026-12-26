# Direct Nebius Token Factory HTTPS Client + SHA-256 Hash-Chained Provenance Ledger (V4.2).
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .compliance import NebiusComplianceGuard


def extract_nemotron_thinking(raw_text: str) -> Tuple[str, str]:
    if not raw_text:
        return "", ""
    match = re.search(r"<think>(.*?)</think>", raw_text, flags=re.DOTALL | re.IGNORECASE)
    if match:
        thinking = match.group(1).strip()
        cleaned = (raw_text[: match.start()] + raw_text[match.end() :]).strip()
        return thinking, cleaned
    return "", raw_text.strip()


class ProvenanceLedger:
    def __init__(self, ledger_path: Path) -> None:
        self.ledger_path = ledger_path
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)

    def _last_hash(self) -> str:
        if not self.ledger_path.is_file():
            return "0" * 64
        lines = [ln.strip() for ln in self.ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        if not lines:
            return "0" * 64
        try:
            last_rec = json.loads(lines[-1])
            return str(last_rec.get("receipt_sha256", "0" * 64))
        except Exception:
            return "0" * 64

    def record(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        prev_hash = self._last_hash()
        entry = {
            "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "prev_receipt_sha256": prev_hash,
            **payload,
        }
        canonical = json.dumps(entry, sort_keys=True, ensure_ascii=False).encode("utf-8")
        entry["receipt_sha256"] = hashlib.sha256(canonical).hexdigest()
        with open(self.ledger_path, "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def recent_entries(self, limit: int = 15) -> List[Dict[str, Any]]:
        if not self.ledger_path.is_file():
            return []
        lines = [ln.strip() for ln in self.ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        out: List[Dict[str, Any]] = []
        for ln in lines[-limit:]:
            try:
                out.append(json.loads(ln))
            except Exception:
                continue
        return out

    def verify_chain(self) -> Tuple[bool, int]:
        if not self.ledger_path.is_file():
            return True, 0
        lines = [ln.strip() for ln in self.ledger_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        expected_prev = "0" * 64
        for idx, line in enumerate(lines, start=1):
            rec = json.loads(line)
            if rec.get("prev_receipt_sha256") != expected_prev:
                return False, idx
            stored_hash = rec.pop("receipt_sha256", "")
            canonical = json.dumps(rec, sort_keys=True, ensure_ascii=False).encode("utf-8")
            computed = hashlib.sha256(canonical).hexdigest()
            if stored_hash != computed:
                return False, idx
            expected_prev = stored_hash
        return True, len(lines)


class NebiusTokenFactoryClient:
    PRIMARY_ENDPOINTS = (
        "https://api.tokenfactory.nebius.com/v1",
        "https://api.studio.nebius.com/v1",
    )

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        scout_model: Optional[str] = None,
        architect_model: Optional[str] = None,
        ledger_path: Optional[Path] = None,
        timeout_sec: float = 45.0,
    ) -> None:
        cloud_vllm = os.environ.get("NEBIUS_CLOUD_VLLM_URL", "").strip()
        raw_base = (base_url or cloud_vllm or os.environ.get("NEBIUS_BASE_URL") or self.PRIMARY_ENDPOINTS[0]).strip()
        endpoint_meta = NebiusComplianceGuard.validate_endpoint(raw_base)
        self.base_url = endpoint_meta["normalized_base_url"]
        self.endpoint_mode = endpoint_meta["mode"]
        self.host = endpoint_meta["host"]

        if api_key is not None:
            self.api_key = api_key.strip()
        else:
            self.api_key = (
                os.environ.get("NEBIUS_API_KEY")
                or os.environ.get("NEBIUS_TOKEN_FACTORY_API_KEY")
                or ""
            ).strip()

        self.scout_model = scout_model or os.environ.get(
            "NEBIUS_SCOUT_MODEL", "nvidia/Llama-3_3-Nemotron-Super-49B-v1"
        )
        self.architect_model = architect_model or os.environ.get(
            "NEBIUS_ARCHITECT_MODEL", "nvidia/Llama-3_1-Nemotron-Ultra-253B-v1"
        )
        NebiusComplianceGuard.validate_model(self.scout_model)
        NebiusComplianceGuard.validate_model(self.architect_model)

        self.timeout_sec = timeout_sec
        self.ssl_ctx = ssl.create_default_context()
        self.ledger = ProvenanceLedger(
            ledger_path or (Path.cwd() / "receipts" / "nebius_provenance_ledger.jsonl")
        )

    def _http_json(
        self,
        method: str,
        path: str,
        body: Optional[Dict[str, Any]] = None,
        override_base_url: Optional[str] = None,
        timeout_override: Optional[float] = None,
    ) -> Tuple[int, Dict[str, Any], Dict[str, str], float]:
        active_base = override_base_url or self.base_url
        NebiusComplianceGuard.validate_endpoint(active_base)
        url = f"{active_base.rstrip('/')}/{path.lstrip('/')}"
        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "NemotronForge-SWE/4.2 (Direct-Nebius-TokenFactory; Apache-2.0)",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        data_bytes = json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(url=url, data=data_bytes, headers=headers, method=method)
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=timeout_override or self.timeout_sec, context=self.ssl_ctx) as resp:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            resp_headers = {k: v for k, v in resp.headers.items()}
            NebiusComplianceGuard.inspect_response_headers(resp_headers)
            raw = resp.read().decode("utf-8", errors="replace")
            parsed = json.loads(raw) if raw.strip() else {}
            return resp.status, parsed, resp_headers, elapsed_ms

    def verify_connection_and_discover(self) -> Dict[str, Any]:
        report: Dict[str, Any] = {
            "configured_base_url": self.base_url,
            "endpoint_mode": self.endpoint_mode,
            "api_key_present": bool(self.api_key),
            "scout_model": self.scout_model,
            "architect_model": self.architect_model,
            "third_party_router_blocked": True,
            "live_authenticated": False,
            "endpoint_reachable": False,
            "discovered_nvidia_models": [],
            "handshake_latency_ms": None,
            "status_code": None,
            "status_summary": "",
        }

        probe_urls = [self.base_url] + [u for u in self.PRIMARY_ENDPOINTS if u != self.base_url]

        if not self.api_key:
            for candidate_url in probe_urls:
                t0 = time.perf_counter()
                try:
                    status, _, _, _ = self._http_json(
                        "GET", "/models", override_base_url=candidate_url, timeout_override=6.0
                    )
                    report["endpoint_reachable"] = True
                    report["configured_base_url"] = candidate_url
                    report["status_code"] = status
                    report["handshake_latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                    break
                except urllib.error.HTTPError as exc:
                    if exc.code in {401, 403}:
                        report["endpoint_reachable"] = True
                        report["configured_base_url"] = candidate_url
                        report["status_code"] = exc.code
                        report["handshake_latency_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)
                        break
                except Exception:
                    continue

            report["status_summary"] = (
                "DIRECT_TLS_ENDPOINT_DOGRULANDI_API_KEY_BEKLENIYOR"
                if report["endpoint_reachable"]
                else "OFFLINE_SANDBOX_MODU_API_KEY_BEKLENIYOR"
            )
            self.ledger.record(
                {
                    "event": "token_factory_probe_v4_2",
                    "endpoint": report["configured_base_url"],
                    "endpoint_reachable": report["endpoint_reachable"],
                    "live_authenticated": False,
                    "status_summary": report["status_summary"],
                }
            )
            return report

        last_err = ""
        for candidate_url in probe_urls:
            try:
                status, payload, _, lat_ms = self._http_json(
                    "GET", "/models", override_base_url=candidate_url, timeout_override=15.0
                )
                self.base_url = candidate_url
                report["configured_base_url"] = candidate_url
                report["endpoint_reachable"] = True
                report["status_code"] = status
                report["handshake_latency_ms"] = round(lat_ms, 2)

                models_raw = payload.get("data", []) if isinstance(payload, dict) else []
                nvidia_ids: List[str] = []
                for item in models_raw:
                    mid = str(item.get("id", "")) if isinstance(item, dict) else ""
                    if mid and ("nvidia" in mid.lower() or "nemotron" in mid.lower()):
                        nvidia_ids.append(mid)

                report["discovered_nvidia_models"] = sorted(set(nvidia_ids))
                if nvidia_ids:
                    if self.scout_model not in nvidia_ids:
                        super_cands = [m for m in nvidia_ids if "49b" in m.lower() or "super" in m.lower() or "nano" in m.lower()]
                        self.scout_model = super_cands[0] if super_cands else nvidia_ids[0]
                    if self.architect_model not in nvidia_ids:
                        ultra_cands = [m for m in nvidia_ids if "253b" in m.lower() or "ultra" in m.lower() or "70b" in m.lower()]
                        self.architect_model = ultra_cands[0] if ultra_cands else nvidia_ids[0]
                    report["scout_model"] = self.scout_model
                    report["architect_model"] = self.architect_model

                ping = self.chat_completion(
                    prompt='Return exact JSON: {"engine":"nemotron-forge-v4_2","nebius_direct":true}',
                    tier="scout",
                    detailed_thinking=False,
                    max_tokens=64,
                    temperature=0.0,
                )
                report["live_authenticated"] = True
                report["handshake_response_preview"] = ping["content"][:140]
                report["status_summary"] = "CANLI_NEBIUS_TOKEN_FACTORY_VE_NEMOTRON_AKTIF"
                return report
            except urllib.error.HTTPError as exc:
                report["endpoint_reachable"] = True
                report["status_code"] = exc.code
                last_err = f"HTTP {exc.code}"
            except Exception as exc:
                last_err = str(exc)

        report["status_summary"] = f"API_BAGLANTI_UYARISI ({last_err})"
        return report

    def chat_completion(
        self,
        prompt: str,
        system_instruction: str = "You are Nemotron-Forge V4.2, an execution-verified autonomous software engineering agent.",
        tier: str = "architect",
        detailed_thinking: bool = True,
        max_tokens: int = 2048,
        temperature: float = 0.1,
    ) -> Dict[str, Any]:
        model_id = self.architect_model if tier == "architect" else self.scout_model
        NebiusComplianceGuard.validate_model(model_id)
        NebiusComplianceGuard.validate_endpoint(self.base_url)

        if not self.api_key:
            raise RuntimeError("NEBIUS_API_KEY tanimli degil; canli cikarim icin anahtar gerekli.")

        thinking_directive = "detailed thinking on" if detailed_thinking else "detailed thinking off"
        full_system = f"{thinking_directive}\n{system_instruction}".strip()

        body = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": full_system},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        status, resp, _, latency_ms = self._http_json("POST", "/chat/completions", body=body)
        choices = resp.get("choices") or []
        raw_content = ""
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or {}
            raw_content = str(msg.get("content") or "")

        thinking_trace, clean_content = extract_nemotron_thinking(raw_content)
        usage = resp.get("usage") or {}

        receipt = self.ledger.record(
            {
                "event": "nemotron_chat_completion_v4_2",
                "endpoint": self.base_url,
                "model": model_id,
                "tier": tier,
                "detailed_thinking": detailed_thinking,
                "http_status": status,
                "latency_ms": round(latency_ms, 2),
                "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest(),
                "thinking_sha256": hashlib.sha256(thinking_trace.encode("utf-8")).hexdigest(),
                "output_sha256": hashlib.sha256(clean_content.encode("utf-8")).hexdigest(),
                "usage": usage,
            }
        )
        return {
            "model": model_id,
            "thinking": thinking_trace,
            "content": clean_content,
            "latency_ms": round(latency_ms, 2),
            "usage": usage,
            "receipt_sha256": receipt["receipt_sha256"],
        }
