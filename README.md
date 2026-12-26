# Nemotron-Forge SWE V3.0 (`nemotron-forge-swe`)

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Inference](https://img.shields.io/badge/Nebius-Token_Factory_Direct-38bdf8.svg)](https://api.tokenfactory.nebius.com/v1)
[![Models](https://img.shields.io/badge/NVIDIA-Nemotron_Ultra_253B_%2B_Super_49B-76b900.svg)](https://tokenfactory.nebius.com/)
[![Tests](https://img.shields.io/badge/Tests-44_Passed-brightgreen.svg)](tests/test_nemotron_forge.py)
[![Mutants](https://img.shields.io/badge/AST_Mutants_Killed-26%2F26-success.svg)](src/nemotron_forge/mutation_test_synthesizer.py)

**Nemotron-Forge SWE V3.0** is an open-source, cross-file AST and mutation-hardened **Autonomous Software Engineering & Repository Self-Healing Agent** powered directly by **Nebius Token Factory API** and open-weight **NVIDIA Nemotron** models.

## Key Engineering Innovations (V3.0)

1. **Direct Nebius Token Factory & Nebius AI Cloud Inference (`NebiusComplianceGuard`)**
   - Direct HTTPS/TLS connection to `https://api.tokenfactory.nebius.com/v1` (plus dedicated Nebius AI Cloud H100/H200 vLLM/NIM Kubernetes deployment spec in `deploy/nebius_ai_cloud_nim_vllm.yaml`).
   - Strict programmatic block against third-party routers (`openrouter.ai`, `together.xyz`, `fireworks.ai`, `groq.com`, `litellm`, `portkey`, `helicone`) and automated repository secret-leak scanning.
2. **Complexity-Aware Dual-Tier Open-Weight NVIDIA Nemotron Router (`NemotronComplexityRouter`)**
   - **Fast Scout & Witness Test Tier (`nvidia/Llama-3_3-Nemotron-Super-49B-v1`)**: Handles single-file localized faults and differential unit-test synthesis with low latency.
   - **Deep Architect Tier (`nvidia/Llama-3_1-Nemotron-Ultra-253B-v1`, `detailed thinking on`)**: Handles multi-file cross-module dependency faults and security patches (`SQLi`, `HMAC`) with `<think>...</think>` trace extraction and surgical `SEARCH/REPLACE` hunk compression.
3. **Cross-File AST Import & Call-Graph Fault Localization (`CrossFileDependencyAnalyzer` + Ochiai SBFL)**
   - Propagates Ochiai spectrum suspiciousness across inter-module call edges (`auth_guard.py <-> token_codec.py`, `adapter_merger.py <-> lora_config.py`, `index_store.py <-> chunker.py`, `rpc_client.py <-> breaker_state.py`, `user_repo.py <-> query_builder.py`).
4. **Closed-Loop Autonomous Mutation-Guided Test Synthesis (`MutationGuidedTestSynthesizer`)**
   - After healing failing repositories (`8/8` scenarios), Nemotron-Forge attacks its own patch with **AST Mutation Testing**. When surviving boundary/contract mutants reveal blind spots in the original test suite (`23/26` initially killed), V3.0 autonomously synthesizes verified differential witness tests (`tests/test_autogen_mutation_witness.py`) under a double safety gate—raising killed mutants from **`23/26` to `26/26`** (`26` total verified assertions).
5. **Hybrid Full-Stack JSON REST API & GitHub Pages Command Center (`nforge serve`)**
   - Interactive telemetry dashboard (`docs/index.html`) backed by `/api/health`, `/api/router-profile`, `/api/doctor`, `/api/audit`, `/api/set-key`, `/api/run-benchmark`, `/api/heal-snippet`, and `/api/ledger`.

## Quickstart

```bash
pip install -e .
export NEBIUS_API_KEY="your_nebius_token_factory_key"

nforge doctor        # Verify direct Nebius Token Factory TLS & active NVIDIA Nemotron catalog
nforge audit         # Verify Apache-2.0 license, anti-router & secret-hygiene compliance
nforge bench         # Run 8-scenario multi-file SWE + autonomous mutation-hardening benchmark
nforge live-verify   # Record live Nebius Token Factory Nemotron proof dossier
nforge heal --repo /path/to/your/python_repo
nforge serve --port 8765
```

## License

Released under the OSI-approved **Apache License 2.0** (see [`LICENSE`](LICENSE)).
