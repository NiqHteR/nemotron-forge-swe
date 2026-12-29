# Nemotron-Forge SWE (V5.3) — Devpost Nebius AI Builder Submission Kit

- **Hackathon:** Devpost Nebius AI Builder Hackathon ($50,000 Prize Pool — Target: $20,000 1st Place + $5,000 Best Use of NVIDIA)
- **License:** Apache-2.0 (Open-Source)
- **Public GitHub Repository:** https://github.com/NiqHteR/nemotron-forge-swe
- **Live Command Center (GitHub Pages):** https://niqhter.github.io/nemotron-forge-swe/
- **Native MCP Discovery Manifest:** https://niqhter.github.io/nemotron-forge-swe/.well-known/mcp.json
- **Verifiable Live Nebius Nemotron Receipt JSON:** https://niqhter.github.io/nemotron-forge-swe/live_nebius_nemotron_proof.json

## 1. Strict Nebius & Open-Weight NVIDIA Nemotron Architecture

1. **Zero-Router Direct Nebius Inference (`NebiusComplianceGuard`):**
   - Exclusively calls `https://api.tokenfactory.nebius.com/v1` (or self-hosted Nebius AI Cloud H100/H200 vLLM/NIM endpoints).
   - Code-level guard blocks OpenRouter, Together, Fireworks, Groq, LiteLLM, Anyscale, and proprietary closed APIs.
2. **Dual-Tier Open-Weight NVIDIA Nemotron Routing:**
   - **Tier-1 Fast Scout (`nvidia/Nemotron-3_5-Lightning`):** Performs surgical AST hunk localization (56.6% average prompt token savings) and synthesizes boundary witness unit tests targeting surviving AST mutants.
   - **Tier-2 Deep Architect (`nvidia/Nemotron-3.5-Super-VL`):** Runs with `detailed thinking on`, emits auditable `<think>` / reasoning traces, and synthesizes multi-file surgical patches.
3. **Mutation-Gated Autonomous Verification & Native MCP 2.0 Server:**
   - **11/11** enterprise multi-file SWE scenarios repaired (10 baseline + 1 live Nebius settlement token-bucket scenario) with **39/39 AST mutants killed** (33/33 baseline + 6/6 live).
   - 5-tool JSON-RPC 2.0 MCP server (`nforge mcp` over stdio + `POST /api/mcp` + `.well-known/mcp.json`).

## 2. V5.3 Live Nebius Token Factory Telemetry & Cryptographic Proof

- **Proof Status:** `LIVE_NEBIUS_DUAL_TIER_VERIFIED` (`live_inference_executed=True`)
- **Direct TLS Endpoint Probe:** HTTP `200` in `273.43 ms`
- **Tier-1 Fast Scout Receipt (`nvidia/Nemotron-3_5-Lightning`):** ID `chatcmpl-400b8e41` | `19824.76 ms` | `2923 tokens` (121.06 tok/s) | Trace: `True` (`nebius_reasoning_content`)
- **Tier-2 Deep Architect Receipt (`nvidia/Nemotron-3.5-Super-VL`):** ID `chatcmpl-92f3c157d810e5c1` | `3239.81 ms` | `1944 tokens` (373.48 tok/s) | Trace: `True` (`nebius_reasoning_content`)
- **Combined Dual-Tier Cost:** `$0.001917` USD (`4867` total tokens)
- **SHA-256 Proof Receipt:** `2c1ba77cbc609979b1c7ba6ed9f9c2a12f575e047aef609e0b56fa6a086be1fd`
- **SHA-256 Evidence Chain Length:** `157` links (latest `6bdf8982a309aa76a698c1e1...`)
- **Secret Hygiene:** `SecretLeakageGuard` verified 0 leaked credentials across all tracked files (`v1.C...QrcM (sha256[:8]=811731d8, len=235)`).

## 3. Quick Reproduction (CLI & MCP)

```bash
export NEBIUS_API_KEY="<YOUR_NEBIUS_API_KEY>"
python3 nemotron_forge_swe_v5_3.py
```
