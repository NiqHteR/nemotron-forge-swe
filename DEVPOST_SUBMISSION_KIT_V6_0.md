# Nemotron-Forge SWE (V6.0 Final) — Devpost & YouTube Master Submission Kit

- **Elevator Pitch (183 chars):** Autonomous SWE & MCP 2.0 coding agent on direct Nebius Token Factory routing dual-tier NVIDIA Nemotron 3.5 (Lightning + Super-VL) with 56.6% hunk compression & 39/39 AST mutant kills.
- **GitHub Repository (Apache-2.0):** https://github.com/NiqHteR/nemotron-forge-swe
- **Live Command Center:** https://niqhter.github.io/nemotron-forge-swe/
- **Live Nebius Receipt JSON:** https://niqhter.github.io/nemotron-forge-swe/live_nebius_nemotron_proof.json
- **Native MCP 2.0 Manifest:** https://niqhter.github.io/nemotron-forge-swe/.well-known/mcp.json

## Inspiration
Autonomous coding agents frequently fail in enterprise repositories for three reasons: bloated whole-file prompts exhaust token budgets, unverified patches pass weak unit tests while introducing subtle boundary regressions, and opaque third-party routers obscure model provenance. We built **Nemotron-Forge SWE** to combine ultra-fast serverless **Nebius Token Factory** inference with open-weight **NVIDIA Nemotron** reasoning models and a deterministic **AST Mutation Testing Gate**.

## What it does
**Nemotron-Forge SWE** (`nforge`) is an Apache-2.0 open-source software engineering agent and 5-tool **Native MCP (Model Context Protocol) JSON-RPC 2.0** server:
- **Zero-Router Nebius Enforcement (`NebiusComplianceGuard`):** Strictly enforces direct TLS connections to `https://api.tokenfactory.nebius.com/v1` (or dedicated Nebius AI Cloud H100/H200 vLLM/NIM endpoints), blocking OpenRouter, Together, Fireworks, Groq, LiteLLM, and closed APIs at code level.
- **Dual-Tier Open-Weight NVIDIA Nemotron Routing:**
  - **Tier-1 Fast Scout (`nvidia/Nemotron-3_5-Lightning` — `121.06 tok/s`):** Extracts minimal AST call-graph hunks (**56.6% average prompt token reduction**) and synthesizes boundary witness unit tests targeting surviving code mutants.
  - **Tier-2 Deep Architect (`nvidia/Nemotron-3.5-Super-VL` — `373.48 tok/s`):** Operates with detailed reasoning traces (`nebius_reasoning_content` / `<think>`) to synthesize surgical multi-file code repairs.
- **Deterministic AST Mutation Gate & Cryptographic Audit Chain:** Every repair is verified in an isolated sandbox against AST-mutated variants (`>=` vs `>`, `min` vs `max`, operator inversions). Across **11/11 enterprise multi-file SWE scenarios**, Nemotron-Forge kills **39/39 AST mutants** (lifting baseline witness coverage from 29/33 to 33/33 plus 6/6 live Nebius settlement mutants) and seals every receipt into a **158-link SHA-256 evidence chain**.

## How we built it
- **Inference Backbone:** Direct HTTPS client against `https://api.tokenfactory.nebius.com/v1/chat/completions` and `/models` with automatic multi-region discovery, multimodal/text payload adaptation, and `SecretLeakageGuard` pre-commit credential scanning.
- **Live Verified Nebius Receipts:**
  - Tier-1 Scout (`nvidia/Nemotron-3_5-Lightning`): Receipt `chatcmpl-400b8e41` (`19824.76 ms`, `2923 tokens`, `121.06 tok/s`).
  - Tier-2 Architect (`nvidia/Nemotron-3.5-Super-VL`): Receipt `chatcmpl-92f3c157d810e5c1` (`3239.81 ms`, `1944 tokens`, `373.48 tok/s`).
  - Combined dual-tier repair & witness synthesis cost: **$0.001917 USD** (`SHA-256: 2c1ba77cbc609979b1c7ba6ed9f9c2a12f575e047aef609e0b56fa6a086be1fd`).
- **IDE & Web Integration:** 5-tool MCP server (`nforge mcp` stdio + `POST /api/mcp` + `/.well-known/mcp.json`) and a live GitHub Pages Command Center (`https://niqhter.github.io/nemotron-forge-swe/`).

## Challenges we ran into
- Balancing reasoning depth with sub-second developer feedback: we solved this by pairing `nvidia/Nemotron-3_5-Lightning` for fast localization/test synthesis with `nvidia/Nemotron-3.5-Super-VL` for surgical multi-file patching, while capping reasoning verbosity and extracting `nebius_reasoning_content` cleanly.
- Eliminating false confidence from weak test suites: solved by automatically mutating AST comparison and arithmetic nodes in a sandbox and synthesizing witness assertions until surviving mutants drop to zero.

## Accomplishments that we're proud of
- **11/11** multi-file SWE scenarios repaired autonomously with **39/39 AST mutants killed** and **70/70** automated unit, MCP, compliance, and security tests passing.
- Sub-fifth-of-a-cent (**$0.001917**) end-to-end dual-tier repair on Nebius Token Factory with `373.48 tok/s` throughput on `nvidia/Nemotron-3.5-Super-VL`.
- Public cryptographic auditability via `https://niqhter.github.io/nemotron-forge-swe/live_nebius_nemotron_proof.json` and `https://niqhter.github.io/nemotron-forge-swe/.well-known/mcp.json` with zero credential leakage.

## What we learned
Open-weight NVIDIA Nemotron 3.5 models served directly on Nebius Token Factory deliver extraordinary reasoning-to-cost efficiency—especially when paired with deterministic AST hunk compression and mutation testing gates.

## What's next for Nemotron-Forge SWE
Scaling to dedicated Nebius AI Cloud H200 vLLM endpoints for repository-wide PR reviews, GitHub Actions self-healing CI runners, and multi-language AST mutation gates (Rust, TypeScript, Go).
