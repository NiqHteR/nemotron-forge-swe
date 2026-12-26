# Nemotron-Forge SWE V2.0 (`nemotron-forge-swe`)

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Inference](https://img.shields.io/badge/Nebius-Token_Factory_Direct-38bdf8.svg)](https://api.tokenfactory.nebius.com/v1)
[![Models](https://img.shields.io/badge/NVIDIA-Nemotron_Ultra_253B_%2F_Super_49B-76b900.svg)](https://tokenfactory.nebius.com/)
[![Tests](https://img.shields.io/badge/Tests-36_Passed-brightgreen.svg)](tests/test_nemotron_forge.py)

**Nemotron-Forge SWE V2.0** is an open-source, cross-file AST and mutation-verified **Autonomous Software Engineering & Repository Self-Healing Agent** powered directly by **Nebius Token Factory API** and open-weight **NVIDIA Nemotron** models.

## V2.0 Engineering Capabilities

1. **Direct Nebius Token Factory & Nebius AI Cloud Inference (`NebiusComplianceGuard`)**
   - Direct TLS integration with `https://api.tokenfactory.nebius.com/v1` (plus dedicated Nebius AI Cloud H100/H200 vLLM/NIM Kubernetes specification in `deploy/nebius_ai_cloud_nim_vllm.yaml`).
   - Programmatically rejects third-party inference routers (`openrouter.ai`, `together.xyz`, `fireworks.ai`, `groq.com`, `litellm`, `portkey`, `helicone`) at both URL validation and HTTP response-header inspection stages.
2. **Cross-File AST Import & Call-Graph Fault Localization (`CrossFileDependencyAnalyzer` + Ochiai SBFL)**
   - Builds inter-module symbol call graphs and propagates Ochiai spectrum suspiciousness across multi-file boundaries (`token_codec.py <-> auth_guard.py`, `lora_config.py <-> adapter_merger.py`, `chunker.py <-> index_store.py`, `breaker_state.py <-> rpc_client.py`, `query_builder.py <-> user_repo.py`).
3. **Surgical `SEARCH/REPLACE` Hunk Patching & Multi-Tier NVIDIA Nemotron Reasoning**
   - **Scout Tier (`nvidia/Llama-3_3-Nemotron-Super-49B-v1`, `detailed thinking off`)** + **Architect Tier (`nvidia/Llama-3_1-Nemotron-Ultra-253B-v1`, `detailed thinking on`)** with `<think>...</think>` trace extraction and surgical hunk application (`SurgicalPatchEngine`).
4. **Automated Post-Patch AST Mutation Testing & SHA-256 Provenance Ledger**
   - Injects targeted AST operator/boundary mutants into healed functions (`ASTMutationVerifier`) to measure **Mutation Kill Rate**, enforcing atomic rollback on any test failure and logging hash-chained SHA-256 receipts in `receipts/nebius_provenance_ledger.jsonl`.
5. **Hybrid Live Full-Stack JSON REST API + GitHub Pages Command Center (`nforge serve`)**
   - Exposes `/api/health`, `/api/doctor`, `/api/audit`, `/api/set-key`, `/api/run-benchmark`, `/api/heal-snippet`, and `/api/ledger` alongside an interactive dashboard in `docs/index.html`.

## Quickstart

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

Released under the OSI-approved **Apache License 2.0** (see [`LICENSE`](LICENSE)).
