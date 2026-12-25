# 05 — LLM technology for quantum design (state as of 24 Dec 2026)

Assumptions: qtm_synth is open source (Apache-2.0 compatible), Python-first, must run with both hosted frontier APIs and local open weights, and treats correctness as more important than fluency.

## (a) Which models are best at quantum code

The most rigorous cross-benchmark study is ORNL's audit [Benchmarking the Quantum Leap (arXiv 2610.28678, Oct 2026)](https://arxiv.org/html/2610.28678). It tested 15 models on 530 tasks with bootstrap confidence intervals.

| Model (type) | QHE Std | QHE Hard | QuanBench-44‡ | QuanBench-117‡ | QCoder† |
|--|--|--|--|--|--|
| GPT-6 Astra (hosted) | 98.7 | 63.8 | 54.5 | 84.6 | 32.8 |
| Gemini 3.1 Pro Preview (hosted) | 97.6 | 58.1 | 57.3 | 83.1 | 22.1 |
| Claude Fable 5.1 (hosted) | 70.7 | 56.0 | 60.0 | 84.6 | 43.0 |
| Claude Opus 4.6 (hosted) | 71.7 | 44.1 | 52.3 | 84.4 | – |
| Muse-Glimmer-30B (open) | 95.1 | 28.3 | 45.9 | 81.9 | – |
| Mistral-Small-3.2-24B-Qiskit (IBM, open) | 67.2 | 23.4 | 25.9 | 79.8 | 4.5 |
| Qwen2.5-Coder-14B-Qiskit (IBM, open) | 53.8 | 22.3 | 27.7 | 74.5 | 4.8 |
| Quantum RAG (retrieval system) | 41.3 | 8.5 | 15.9 | 42.1 | 9.3 |

All figures are pass@1 in percent, taken from [arXiv 2610.28678 Table 2](https://arxiv.org/html/2610.28678). ‡ marks QuanBench scores the authors say need revalidation because of evaluator defects. † marks QCoder, which is graded by an LLM judge using a sequential protocol.

Key findings:
- QiskitHumanEval Standard is close to saturated. Hard still has headroom: 31 of its 151 tasks went unsolved by every model. None of the top-two gaps on any suite survives Holm correction ([arXiv 2610.28678](https://arxiv.org/html/2610.28678)). In practice, the top three hosted models are statistically tied. The ranking changes from one suite to the next.
- IBM's own model card puts mistral-small-3.2-24b-qiskit (Jan 2026, trained on Qiskit 2.2) at 47.02 on QHE and 32.45 on QHE-Hard ([IBM Qiskit Code Assistant guide](https://qiskit.qotlabs.org/docs/guides/qiskit-code-assistant)). IBM's GRPO "quantum verifiable rewards" post-training got a 14B model to 28.48% on QHE-hard, the best open result at the time ([arXiv 2508.20907](https://web3.arxiv.org/pdf/2508.20907)).
- IBM shut down the hosted Qiskit Code Assistant service, its IDE extensions and its MCP server on 29 May 2026 ([IBM changelog](https://qiskit.github.io/documentation/main/docs/guides/changelog-quantum-compute-service), [QDC-2026 cheatsheet](https://github.com/qiskit-community/qdc-challenges-2026/blob/main/cheatsheet/reference/ai-tooling.md)). The weights remain on Hugging Face under Apache-2.0 and run locally ([cheatsheet](https://github.com/qiskit-community/qdc-challenges-2026/blob/main/cheatsheet/reference/ai-tooling.md)). IBM's strategy now is to ground general-purpose agents with skills plus MCP rather than ship a specialised model ([IBM QDC 2026 blog](https://www.ibm.com/quantum/blog/dev-tools-qdc-2026)).
- Other benchmarks: [QuanBench+ (ICLR 2026)](https://www.iclr.cc/virtual/2026/10014650) spans Qiskit, Cirq and PennyLane, with best pass@1 of 59.5, 54.8 and 42.9. [QCircuitBench (NeurIPS 2025)](https://papers.nips.cc/paper_files/paper/2025/file/3e343c7fa87656d7e88e9a83cb2a5d10-Paper-Datasets_and_Benchmarks_Track.pdf) has 120k instances across 25 algorithms with verification oracles, and found that "fine-tuning does not always outperform few-shot learning" ([ACM DL](https://dl.acm.org/doi/abs/10.52202/085713-1454)). [QEncodeBench](https://arxiv.org/pdf/2609.20319v1) checks full solution-set equivalence of oracles up to global phase. Quantum Arena is ORNL's living leaderboard ([QHE-Hard page](https://eseefried.github.io/quantum-arena/dataset-QiskitHumanEvalHard.html)).

## (b) Agentic and generative systems: measured results

- **QUASAR** (Qwen3-4B, SFT plus agentic RL using simulator verification): 99.31% validity at Pass@1 and 100% at Pass@10 on OpenQASM 3 for QAOA/VQE, beating GPT-4o, GPT-5 and DeepSeek-V3 ([author page](https://benyucong.github.io/publication/2025-10-01-QUASAR), [HF model](https://huggingface.co/Benyucong/rl_quantum_4b)).
- **Vista** (CAIS '26, from the same group): a verifier-in-the-loop RL system. It reports 1.13× executability at Pass@10, 1.10× semantic quality and 1.77× lower verifier cost compared with frontier agents ([ACM DL](https://dl.acm.org/doi/abs/10.1145/3786335.3813148)).
- **Agent-Q**: fine-tuned on 14k QAOA/VQE circuits and generates syntactically correct OpenQASM 3 ([arXiv 2504.11109](https://arxiv.org/abs/2504.11109)).
- **QAgent**: a multi-agent system (plan, synthesise, calibrate) with RAG over a frozen LLM. It improves Pass@1 by 47–70% on single kernels and exceeds 88% on multi-kernel workflows ([arXiv 2508.20134](https://arxiv.org/html/2508.20134), [code](https://github.com/fuzhenxiao/QAgent)).
- **Evaluator-guided LLM evolution**: Gu, Kemeny, Yelin and Lukin (Oct 2026) report circuits that beat the state of the art on Toffoli and qubit count in 7 of 8 tasks. They also found a new reversible modular-inversion architecture ([arXiv 2610.22367](https://arxiv.org/abs/2610.22367); [QuEra press release](https://www.quera.com/press-releases/harvard-anthropic-and-quera-breakthrough-research-uniquely-shows-ai-can-reduce-the-resources-quantum-applications-need-significantly-accelerating-the-era-of-useful-quantum-computing)).
- **Classiq**: its agent writes Qmod, a high-level intent language, and leaves "qubit indexing, uncomputation, and ancilla reuse" to the synthesis engine. It builds on a tested open function library ([Classiq blog](https://www.classiq.io/insights/classiqs-quantum-engineering-agents-now-in-your-ide-and-the-platform)). A Quantum Engineer plugin with an MCP server shipped in June 2026 ([Classiq docs](https://docs.classiq.io/release-news/recap-june-2026)). It is commercial and subscription-gated.
- **NVIDIA**: CUDA-Q is exposed as an agent skill that can "generate and test quantum programs" ([NVIDIA, Jun 2026](https://investor.nvidia.com/news/press-release-details/2026/Enterprise-Software-Leaders-Build-AI-Agents-With-NVIDIA/)).
- **Non-LLM ML synthesisers**:
  - genQC v2 is a multimodal diffusion model that generates gate structure and continuous parameters together ([IOP MLST 2026](https://beta.iopscience.iop.org/article/10.1088/2632-2153/ae5b21)). However, diffusion "struggles with exact equivalence" ([arXiv 2607.12780](https://arxiv.org/html/2607.12780v1)).
  - AlphaTensor-Quantum matches or beats the best methods for T-count reduction ([Nature MI](https://www.nature.com/articles/s42256-025-01001-1)). A follow-up generalises it across circuits without retraining ([reusability report](https://link.springer.com/article/10.1038/s42256-025-01166-9)).
  - AlphaQubit 2 decodes surface codes in real time (under 1 µs per cycle up to distance 11) and also handles colour codes ([arXiv 2512.07737](https://arxiv.org/html/2512.07737v1)).
  - qiskit-gym provides RL synthesis as an MCP server ([PyPI](https://pypi.org/project/qiskit-gym-mcp-server/)).

## (c) Tool-use infrastructure

- **Qiskit MCP servers** (Apache-2.0, IBM; alpha per the [QDC cheatsheet](https://github.com/qiskit-community/qdc-challenges-2026/blob/main/cheatsheet/README.md)): qiskit (circuits, transpilation, QASM3/QPY), ibm-runtime, ibm-transpiler (AI routing and Clifford/permutation synthesis), docs and gym ([repo README](https://raw.githubusercontent.com/Qiskit/mcp-servers/main/README.md)). They were last released on 23 Dec 2026 ([PyPI qiskit-mcp-server 0.3.3](https://pypi.org/project/qiskit-mcp-server/)).
- **Qiskit AI Skills** (Apache-2.0, Agent Skills spec; covers runtime migration, error-mitigation selection, SQD, fermions) ([Qiskit/skills](https://raw.githubusercontent.com/Qiskit/skills/main/README.md)).
- **Other MCP servers**:
  - Conductor Quantum's coda-mcp: cross-framework transpilation plus CPU and GPU simulation ([PyPI](https://pypi.org/project/coda-mcp/)).
  - DLR's qciconnect-mcp ([DLR](https://qci.dlr.de/en/release-v1-0-0-of-the-qci-connect-sdk/)).
  - Amazon Braket MCP and a CUDA-Q/Quantinuum execution MCP ([arXiv 2604.08318](https://arxiv.org/html/2604.08318)).
  - openquantum-mcp ([PyPI](https://pypi.org/project/openquantum-mcp/0.5.1/)).
- **RAG**: evidence is mixed. Retrieval helped a 7B model by 33 points but did nothing for stronger models ([Quantum Zeitgeist on QCE26](https://quantumzeitgeist.com/ai-quantum-software-ieee-quantum-week-2026/)). ORNL's Quantum RAG system scored 8.5% on QHE-Hard ([arXiv 2610.28678](https://arxiv.org/html/2610.28678)).

## (d) Failure modes and mitigations with evidence

1. **Deprecated or hallucinated APIs.** Most models called the removed `cu1` gate ([QuanBench](https://arxiv.org/html/2510.16779)). Grounded repair gave +50 points on API-migration defects ([LintRepair-RAG-Q, ICECCS 2026](https://lexuanbach.github.io/publication/ICECCS2026.pdf)). Mitigation: pin the SDK version, retrieve version-specific docs, and repair through compile-and-run.
2. **Silent semantic errors and qubit ordering.** Little-endian counts keys produce wrong results with no error raised. Grounding cut accuracy on silent semantic defects by 9 points ([ICECCS 2026](https://lexuanbach.github.io/publication/ICECCS2026.pdf)). Logic errors are the dominant failure: 43% of failures on Qiskit QuantumKatas ([arXiv 2605.27210](https://arxiv.org/html/2605.27210v1)). Mitigation: independent oracles, not more context.
3. **Weak tests.** Unit tests miss relative phase and ancilla garbage ([taxonomy review](https://arxiv.org/html/2603.16216)). Evaluator choices alone moved GPT-6 Astra from 0% to 94.1% on one topic ([arXiv 2610.28678](https://arxiv.org/html/2610.28678)). Mitigation: full equivalence checking (e.g. MQT QCEC, as used in [arXiv 2610.05012](https://arxiv.org/html/2610.05012v1)), with ZX and stabilizer backends for verified repair ([ACL Findings 2026](https://aclanthology.org/2026.findings-acl.1549/)).
4. **Gate-level bookkeeping errors.** The fix with evidence is to raise the abstraction: a typed intent IR plus a synthesis engine ([Classiq](https://www.classiq.io/insights/classiqs-quantum-engineering-agents-now-in-your-ide-and-the-platform)), or verifier-in-the-loop RL ([Vista](https://dl.acm.org/doi/abs/10.1145/3786335.3813148)).

## Recommendation for qtm_synth (ranked)

1. **Architecture.**
   - English or a DSL is turned into a typed **DesignIntent** JSON schema covering algorithm, register widths, oracle spec, target and error budget. It is produced by constrained or structured output.
   - The intent is matched against a library of **verified parameterised blocks**, each carrying a reference unitary or stabilizer spec.
   - The LLM composes blocks into an IR (OpenQASM 3 or a qtm_synth IR), not raw SDK Python.
   - A deterministic **verify/repair loop** follows: parse, then type and width checks, then simulation oracles, then QCEC/ZX equivalence against the spec. Counterexamples are fed back to the LLM. The pattern is QAgent's reviewer loop with Vista-style staged verifiers.
2. **Be model-agnostic.** Use MCP and the Agent Skills spec as the tool contract, so frontier models (GPT-6 Astra, Gemini 3.1 Pro, Claude Fable 5.1) and local open models (Mistral-24B-Qiskit, Muse-Glimmer-30B) can be swapped. Adopt the Qiskit MCP servers and Qiskit Skills directly. Ship qtm_synth's own MCP server and skills.
3. **Day-one evaluation suite.** Run QHE-Hard (not Standard), QuanBench+ (multi-framework), a QCircuitBench oracle subset and QEncodeBench, through ORNL's isolated harness with confidence intervals. Add an internal "spec-to-verified-circuit" suite scored by equivalence checking.
4. **Fine-tuning: defer.** Frontier models plus verification already lead, and IBM itself dropped its hosted specialised model. Log verifier traces from the start, so that GRPO/RL on verified rewards (QUASAR/Vista style) can later produce a small local model.
5. **Defer**: diffusion generators (genQC) and AlphaTensor-Quantum. Add them later as optional optimisation passes behind the equivalence checker. AlphaQubit belongs to the decoder slice.

**Top 3 risks**
1. Benchmark scores overstate real correctness: evaluator defects, contamination, and statistical ties at the top.
2. Rapid churn in SDKs and MCP: the Qiskit MCP servers are still alpha, and IBM already removed one server.
3. Verification does not scale: exact equivalence checking is exponential in general. Large designs will need stabilizer, ZX or compositional checks, plus resource estimates instead of full simulation.

## Unverified / open questions
- GPT-6 Astra, Claude Fable 5.1, Muse-Glimmer-30B and Gemini 3.6 Flash appear only in the ORNL paper; I did not check their vendor pages.
- GrayArea "GrayGate" claims 86.8% on QHE-Hard ([LinkedIn post](https://www.linkedin.com/posts/grayarea-labs_graygate-verified-qiskit-code-generation-activity-7429674003763568640-bhLY)). This is self-reported and has not been independently reproduced.
- I did not check the licenses or maintenance status of genQC, QAgent, QUASAR or AlphaTensor-Quantum code, because the GitHub API hit its rate limit.
- I found no dedicated 2026 Quantum Computing StackExchange-derived benchmark.
- I did not find specific details or benchmarks for a "GPT-QE" or KetGPT 2026 update.
