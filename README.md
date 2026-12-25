# Nemotron-Forge SWE (`nemotron-forge-swe`)

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Inference](https://img.shields.io/badge/Nebius-Token_Factory_Direct-38bdf8.svg)](https://api.tokenfactory.nebius.com/v1)
[![Models](https://img.shields.io/badge/NVIDIA-Nemotron_Ultra_253B_%2F_Super_49B-76b900.svg)](https://tokenfactory.nebius.com/)

**Nemotron-Forge SWE** is an open-source, execution-verified **Autonomous Software Engineering & Repository Self-Healing Agent** built for the **Nebius AI Builder Hackathon** ($50,000 prize pool — targeting **1st Place** & **Best Use of NVIDIA**).

## Core Architectural Differentiators

1. **100% Direct Nebius Token Factory & Nebius AI Cloud Inference (`NebiusComplianceGuard`)**
   - Connects directly over TLS to `https://api.tokenfactory.nebius.com/v1` (or dedicated Nebius AI Cloud H100/H200 vLLM/NIM nodes via `deploy/nebius_ai_cloud_nim_vllm.yaml`).
   - Programmatically **blocks all third-party routers** (`openrouter.ai`, `together.xyz`, `fireworks.ai`, `groq.com`, `litellm`, `portkey`, `helicone`) at both request URL and response-header layers.
2. **Multi-Tier Open-Weight NVIDIA Nemotron Reasoning**
   - **Scout Tier (`nvidia/Llama-3_3-Nemotron-Super-49B-v1`, `detailed thinking off`)**: Fast triage combined with **Ochiai Spectrum-Based Fault Localization (SBFL)** over Python AST spans.
   - **Architect Tier (`nvidia/Llama-3_1-Nemotron-Ultra-253B-v1`, `detailed thinking on`)**: Synthesizes minimal, root-cause patches with full `<think>...</think>` trace extraction.
3. **Closed-Loop Atomic Sandbox Verification & SHA-256 Provenance Ledger**
   - Every candidate patch passes an **AST Static Security Gate** (blocking unsafe `eval`/`exec`/`os.system` injections), executes the full `unittest`/`pytest` suite in an atomic rollback guard, and appends a hash-chained SHA-256 receipt to `receipts/nebius_provenance_ledger.jsonl`.

## Quickstart (CLI & Live Web Command Center)

```bash
pip install -e .
export NEBIUS_API_KEY="your_nebius_token_factory_key"

nforge doctor
nforge audit
nforge bench
nforge heal --repo /path/to/your/python_repo
nforge serve --port 8765
```

## License

Released under the OSI-approved **Apache License 2.0** (see root [`LICENSE`](LICENSE)).
