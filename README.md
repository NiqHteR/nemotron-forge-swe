# Nemotron-Forge SWE V4.2 (`nemotron-forge-swe`)

[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Inference](https://img.shields.io/badge/Nebius-Token_Factory_Direct-38bdf8.svg)](https://api.tokenfactory.nebius.com/v1)
[![Models](https://img.shields.io/badge/NVIDIA-Nemotron_Ultra_253B_%2B_Super_49B-76b900.svg)](https://tokenfactory.nebius.com/)
[![MCP](https://img.shields.io/badge/MCP-JSON--RPC_2.0_Native-8b5cf6.svg)](src/nemotron_forge/mcp_server.py)
[![Tests](https://img.shields.io/badge/Tests-54_Passed-brightgreen.svg)](tests/test_nemotron_forge.py)
[![Benchmark](https://img.shields.io/badge/Enterprise_SWE_Benchmark-10%2F10_Healed_%7C_33%2F33_Mutants_Killed-success.svg)](src/nemotron_forge/benchmark_suite.py)

**Nemotron-Forge SWE V4.2** is an open-source, MCP-native, cross-file AST and mutation-hardened **Autonomous Software Engineering & Repository Self-Healing Agent** powered directly by **Nebius Token Factory API** and open-weight **NVIDIA Nemotron** models.

## Key Engineering Innovations (V4.2)

1. **Direct Nebius Token Factory & Nebius AI Cloud Inference (`NebiusComplianceGuard`)**
   - Direct HTTPS/TLS connection to `https://api.tokenfactory.nebius.com/v1` (plus dedicated Nebius AI Cloud H100/H200 vLLM/NIM Kubernetes deployment spec in `deploy/nebius_ai_cloud_nim_vllm.yaml`).
   - Strict programmatic block against third-party routers (`openrouter.ai`, `together.xyz`, `fireworks.ai`, `groq.com`, `litellm`, `portkey`, `helicone`) and automated repository secret-leak scanning.
2. **Complexity-Aware Dual-Tier Open-Weight NVIDIA Nemotron Router (`NemotronComplexityRouter`)**
   - **Fast Scout & Witness Test Tier (`nvidia/Llama-3_3-Nemotron-Super-49B-v1`)**: Handles single-file localized faults and differential unit-test synthesis with low latency.
   - **Deep Architect Tier (`nvidia/Llama-3_1-Nemotron-Ultra-253B-v1`, `detailed thinking on`)**: Handles multi-file cross-module dependency faults and security patches (`SQLi`, `HMAC`, `MCP JSON-RPC`) with `<think>...</think>` trace extraction and surgical `SEARCH/REPLACE` hunk compression.
3. **Native Model Context Protocol (MCP) JSON-RPC 2.0 IDE Server (`nforge mcp` + `POST /api/mcp`)**
   - Zero-dependency stdio & HTTP MCP server (`mcp_config.example.json`) compatible with **Cursor**, **Claude Code**, **VS Code**, **Windsurf**, and **JetBrains**, exposing 5 tools: `nebius_compliance_check`, `crossfile_fault_localize`, `autonomous_repo_heal`, `mutation_resilience_audit`, and `verify_provenance_ledger`.
4. **10-Scenario Enterprise Cross-File SWE Benchmark & Autonomous Mutation Witness Synthesis**
   - Propagates Ochiai spectrum suspiciousness across inter-module call edges (`CrossFileDependencyAnalyzer`) to heal **10/10** scenarios (including Radix KV-Cache eviction, JWT HMAC clock-skew auth, LoRA tensor router, RAG chunk deduplication, Circuit Breaker, SQLi parameterization, **Enterprise vLLM Continuous Batch Scheduler**, and **Cross-File MCP JSON-RPC `-32602` Tool Dispatcher**).
   - Attacks its own patches with **AST Mutation Testing** (`ASTMutationVerifier`) and autonomously synthesizes differential witness unit tests (`tests/test_autogen_mutation_witness.py`) under a double safety gate (`29/33 -> 33/33` mutants killed).

## Quickstart

```bash
pip install -e .
export NEBIUS_API_KEY="your_nebius_token_factory_key"

nforge doctor             # Verify direct Nebius Token Factory TLS & active NVIDIA Nemotron catalog
nforge audit              # Verify Apache-2.0 license, anti-router & secret-hygiene compliance
nforge bench              # Run 10-scenario enterprise SWE + autonomous mutation-hardening benchmark
nforge mcp --list-tools   # Inspect exposed MCP JSON-RPC 2.0 IDE tools (run 'nforge mcp' for stdio)
nforge live-verify        # Record live Nebius Token Factory Nemotron proof dossier
nforge heal --repo /path/to/your/python_repo
nforge serve --port 8765  # Launch full-stack REST + MCP + Web Command Center
```

## License

Released under the OSI-approved **Apache License 2.0** (see [`LICENSE`](LICENSE)).
