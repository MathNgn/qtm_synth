# Education, Outreach & Publishing Plan for `qtm_synth`

**Fixed project parameters:** Name `qtm_synth`, hub `mathngn.org/qtm_synth`, license Apache-2.0.

## 1. Existing Quantum & Hardware-Design Learning Landscape (Late 2026)

### General Quantum Computing Resources
- **IBM Quantum Learning** (active, free): Replaced the old **Qiskit Textbook**, which IBM archived on January 18, 2024 as unmaintained ([LaunchKudos](https://launchkudos.com/news/how-to-become-a-quantum-engineer-2026), [Quantum365](https://quantum365.io/learn-quantum-computing)). Lists 16 courses (including *Basics of Quantum Information* and *Foundations of Quantum Error Correction*) with Credly badges ([LaunchKudos](https://launchkudos.com/news/how-to-become-a-quantum-engineer-2026)). IBM also runs the free annual **Qiskit Global Summer School** (2026 ran July 13–24) ([Ignite Curiosity](https://ignitecuriosity.org/quantum/careers.html)).
- **PennyLane Codebook & Demos** (active, free): Xanadu’s 15-module in-browser interactive curriculum plus runnable QML/chemistry demo notebooks—widely cited as the cleanest browser-first entry point ([QuantumComputingCourses](https://quantumcomputingcourses.com/free-quantum-computing-courses), [RAGE Compendium](https://rage.pythai.net/quantum-machine-learning-code-compendium-2026/)).
- **Microsoft Quantum Katas** (active in QDK; legacy repo archived): The standalone `microsoft/QuantumKatas` repo was archived in August 2024 and migrated into the modern VS Code QDK extension (`microsoft/qsharp`) with Copilot Learning agent support ([RAGE Compendium](https://rage.pythai.net/quantum-machine-learning-code-compendium-2026/), [MS Learn](https://learn.microsoft.com/en-us/azure/quantum/qdk-learning-katas)).
- **Quantum Country** (static/free): Andy Matuschak and Michael Nielsen’s spaced-repetition essays; strong conceptual intro, no software or hardware stack ([Quantum Brief](https://quantumbrief.ca/learn/education/)).
- **QWorld** (active, free): Nonprofit running global Jupyter-based workshops (QBronze, QNickel) and the 50-hour EIT-funded ADEQUATE course ([QuantumComputingCourses](https://quantumcomputingcourses.com/courses), [Best Courses](https://quantumcomputingcourses.com/best-quantum-computing-courses)).
- **QuTech Academy / TU Delft on edX** (active, audit free / certificates paid $150–$333): Free QuTube lectures plus structured edX courses including *The Hardware of a Quantum Computer* and *Architecture, Algorithms, and Protocols* ([QuantumComputingCourses](https://quantumcomputingcourses.com/paid-quantum-computing-courses)).
- **University Open Courseware** (active, free): MIT OCW (18.06, 8.04/8.05), MITx 8.370.x (Chuang/Shor), UChicago’s *Quantum Computer Systems Design* on edX, and Purdue’s *Applied Quantum Computing* on edX ([LaunchKudos](https://launchkudos.com/news/how-to-become-a-quantum-engineer-2026), [QuantumComputingCourses](https://quantumcomputingcourses.com/quantum-finance-courses)).
- **Paywalled / Gated Commercial Platforms:** **Brilliant** (paid subscription, puzzle-based beginner intuition), **Q-CTRL Black Opal** (freemium; Pro $9.99–$19.99/mo) ([QuantumComputingCourses](https://quantumcomputingcourses.com/paid-quantum-computing-courses)), and **Classiq Tutorials** (MIT-licensed `classiq-library` notebooks are free to read, but executing synthesis on Classiq’s cloud is invite-only with no free non-commercial tier) ([Classiq Releases](https://github.com/Classiq/classiq-library/releases?page=1), [ShiniFrontiers](https://shinifrontiers.com/tools-talk/classiq-library)).
- **Community Programs:** **Unitary Foundation** runs rolling $4,000 microgrants, annual **unitaryHACK** bounties (June 3–17, 2026), and weekly talks ([UF](https://unitary.foundation/), [unitaryHACK26](https://unitary.foundation/posts/2026_unitaryhack_recap/)). **QOSF** runs a 3-month mentorship program, though its public cohort listing has lagged (last listed cohort: Oct 2024) ([Ignite Curiosity](https://ignitecuriosity.org/quantum/careers.html)).

### Hardware-Design & QEC Teaching Material
- **Quantum Metal** (formerly Qiskit Metal; active v0.10.2, updated Nov 25, 2026): Four-part notebook course with Colab/Binder badges on 90+ notebooks, ETH 17-qubit surface-code reference chip, open-source Gmsh/ElmerFEM paths alongside Ansys HFSS, and Dockerized QDW 2026 workshop notebooks ([Quantum Metal Docs](https://qiskit-community.github.io/qiskit-metal/tut/index.html), [Releases](https://github.com/qiskit-community/qiskit-metal/releases)).
- **SJSU Superconducting Chip Design Tutorial** (Nov 29, 2026): Hiu Yung Wong et al.’s end-to-end 3-qubit chip tutorial (`arXiv:2611.40118`) with YouTube walkthroughs and GitHub Quantum Metal/Ansys HFSS projects ([arXiv:2611.40118](https://arxiv.org/html/2611.40118)).
- **QPDK (`gdsfactory/quantum-rf-pdk`)** (active v0.4.4, Dec 5, 2026) & **`scqubits`**: Open-source superconducting PDK with worked notebooks connecting `scqubits` Hamiltonian/dispersive-shift calculations, `QuTiP` pulse simulation, and GDS layout/Palace EM modeling ([QPDK PyPI](https://pypi.org/project/qpdk/0.4.3/), [QPDK scqubits notebook](https://gdsfactory.github.io/quantum-rf-pdk/notebooks/scqubits_parameter_calculation.html)). Graduate labs like NYU’s **SuperLab2026** combine Qiskit Metal, HFSS, and `scqubits` ([NYU Shabani Lab](https://wp.nyu.edu/shabanilab/superlab2026/)).
- **Stim & QEC Tutorials** (active): Google’s Stim, Microsoft’s `qdk.stim` guide (Oct 2026), and comprehensive open tutorials such as `arXiv:2605.29137` (May 2026) ([MS Learn](https://learn.microsoft.com/en-us/azure/quantum/qdk-stim-overview), [arXiv:2605.29137](https://arxiv.org/pdf/2605.29137)).

### Gaps Across the Stack & Learner/Educator Pain Points
| Stack Layer | Current Open Teaching Coverage | Key Gap / Complaint |
|---|---|---|
| **Intent -> Functional Spec** | Almost none (Classiq is invite-only) | Learners jump straight to manual gate placement; no open curriculum for verified high-level synthesis. |
| **Logical Circuit** | Saturated (IBM, PennyLane, QWorld, Katas) | Severe SDK bit-rot (archived Qiskit Textbook; 0.x->2.x breaks) and a "toy-circuit ceiling" (4-qubit Grover). |
| **Fault-Tolerant / QEC** | Theory + isolated Stim code examples | Rare end-to-end walkthroughs compiling a real algorithm (QPE/Shor) into T-counts, magic states, and lattice surgery. |
| **Native Gates / Pulse** | Scattered vendor docs & QuTiP demos | Disconnected from upstream logical error budgets and downstream chip geometry. |
| **Physical Chip Layout** | Growing (Quantum Metal, QPDK, SJSU) | Heavy reliance on commercial Ansys HFSS licenses; no link from algorithm resource targets down to chip layout. |

---

## 2. Publication Venues, 2027 Conferences & Recurring Seminars

### Journals & Preprint Archives
- **arXiv** (`quant-ph`, cross-listed `cs.PL`, `cs.SE`, `cs.AR`): Immediate preprint home for every major release.
- **JOSS (Journal of Open Source Software):** Free ($0 APC), open GitHub peer review, short 250–1,000 word `paper.md` ([JOSS Submitting](https://joss.readthedocs.io/en/latest/submitting.html), [Paper Format](https://joss.readthedocs.io/en/pre-2026-submission/_sources/paper.md.txt)). **Critical gate:** requires **> 6 months of public Git history** with ongoing releases, issues, tests, and research use before submission ([JOSS](https://joss.readthedocs.io/en/latest/submitting.html)).
- **Quantum:** Open-access, no submission fee, accepts **Software showcase** papers submitted via arXiv `quant-ph` reference ([Quantum Authors](https://quantum-journal.org/instructions/authors/)).
- **ACM Transactions on Quantum Computing (TQC):** Quarterly; explicitly covers quantum design automation, PL/compilers, FT architecture, and reproducible software artifacts ([ACM TQC Charter](https://dl.acm.org/journal/tqc/charter), [Author Guidelines](https://dl.acm.org/journal/tqc/author-guidelines)).
- **IEEE Transactions on Quantum Engineering (TQE):** 100% Gold OA (JIF 4.6, Q1), ~13 weeks avg. review, publishes regular and tutorial papers; APC **$2,160** ($1,728 IEEE society members) ([IEEE TQE](http://ieeexplore.ieee.org/xpl/aboutJournal.jsp?punumber=8924785), [DOAJ](https://doaj.org/toc/2689-1808), [IEEE APC 2026](https://journals.ieeeauthorcenter.ieee.org/wp-content/uploads/sites/7/2026-07-30-IEEE-Article-Processing-Charges-List.pdf)).
- **SoftwareX (Elsevier):** Peer-reviewed research software journal (alternative to JOSS if an Elsevier index is needed) ([Publishing Research Software](https://geodynamics.org/resources/2046/download/Publishing_research_software.pdf)).

### 2027 Conferences & Workshops
- **IEEE Quantum Week 2027 (QCE27)** — **Oct 10–15, 2027, Raleigh, NC** (top 2027 target for `qtm_synth`):
  - Workshops: abstract **Mar 8**, full **Mar 15, 2027**
  - Tutorials: abstract **Apr 5**, full **Apr 12, 2027**
  - Technical Papers (QSYS track): abstract **Apr 19**, full **Apr 26, 2027**
  - Workshop Papers: abstract **Jun 26**, full **Jul 2, 2027**
  - Posters: Phase 1 **Jun 7**, Phase 2 **Jul 12, 2027**; BoFs **Jul 12, 2027** ([QCE27 Deadlines](https://qce.quantum.ieee.org/2027/submission-deadlines/)).
- **APS Global Physics Summit 2027** — **Apr 11–16, 2027, Atlanta, GA & online** (abstract deadline passed Oct 22, 2026; early-bird reg closes Feb 25, 2027) ([APS](https://www.aps.org/events/2027/summit), [Quantum Brief](https://quantumbrief.ca/data/events-upcoming.csv)).
- **QIP 2027** — **Feb 20–26, 2027, Singapore** (talk/poster deadlines passed Oct 5 / Dec 7, 2026; reg closes Jan 20, 2027) ([QIP 2027](https://qipconference.org/2027/)).
- **PLanQC 2027 (with POPL)** — **Jan 12, 2027, Mexico City** (submission passed Oct 30, 2026; target PLanQC 2028 ~Oct 2027) ([SIGPLAN](https://www.sigplan.org/announce/2026-08-12-planqc-2027/)).
- **DAC 2027** — **Jul 11–14, 2027, San Jose, CA** (main paper deadline passed Nov 18, 2026) ([CALAS Deadlines](https://cityuhk-calas.github.io/deadlines/)).
- **IEEE/ACM ICCAD 2027** — Dates and CFP **not yet published** as of Dec 2026 ([CALAS Deadlines](https://cityuhk-calas.github.io/deadlines/)).
- **FOSDEM 2027** — **Jan 30–31, 2027, Brussels** (CFPs closed Nov 2026; notably **no Quantum Computing devroom** in 2027—MLIR, LLVM, Open Hardware/CAD, and Open Research devrooms exist; target FOSDEM 2028 CFPs in Oct–Nov 2027) ([FOSDEM 2027 Schedule](https://fosdem.org/2027/schedule/), [Calendar](https://fosdem.org/2027/calendar/)).
- **unitaryHACK 2027** — 2027 dates **not yet published** (2026 ran June 3–17) ([unitaryHACK](https://unitaryhack.dev/)).

### Recurring Seminars Accepting Outside Speakers
- **Unitary Foundation "Quantum Wednesday":** Weekly Wednesdays 17:30 UTC on Discord with a public speaker sign-up form and YouTube archive ([UF Events](https://unitary.foundation/community/events/), [GitHub](https://github.com/unitaryfoundation/quantum-wednesday)).
- **openQSE Seminar Series:** Weekly Mondays (ORNL/openQSE), actively scheduling external speakers into Feb 2027+ with slides and recordings on GitHub ([openQSE Wiki](https://github.com/openQSE/openqse-admin/wiki/Seminar-Series)).
- **unitaryCON:** Annual Unitary Foundation community workshop (2026 ran Sept 17–19 in Toronto; 2027 dates TBD) ([unitaryCON 2026](https://unitary.foundation/community/2026/unitaryCON/)).

---

## 3. Publishing & Executable-Notebook Stack for `mathngn.org/qtm_synth`

| Option | Executable Notebooks | Blog + Slides + PDF | In-Browser Execution | Late-2026 Status & Verdict |
|---|---|---|---|---|
| **Quarto** | Native `.ipynb` & `.qmd` (Python/Julia/R) ([Docsio](https://docsio.co/blog/jupyter-book)) | Built-in blog/RSS, RevealJS slides, LaTeX/Typst PDF ([SciPy 2025](https://proceedings.scipy.org/articles/hwcj9957)) | Colab/Binder badges + Pyodide/WASM extensions | **Recommended.** Mature, single-repo hub for docs, tutorials, blog, talks, and preprints. |
| **Jupyter Book 2 (MyST)** | Native `.ipynb` & MyST `.md` with caching ([JB2 Docs](https://jupyter-book.readthedocs.io/stable/execution/)) | Books + Typst/LaTeX/JATS; no native blog/slides ([SciPy 2025](https://proceedings.scipy.org/articles/hwcj9957)) | Native Thebe + JupyterLite 0.8 (editable Thebe cells still WIP) ([JB2 FAQ](https://jupyter-book.readthedocs.io/stable/resources/faq/), [Jupyter Blog](https://jupyter.org/medium-archive/myst/)) | Strong runner-up for textbook-only sites; lacks native blog/slide/autodoc maturity. |
| **Material for MkDocs / Zensical** | Static Markdown only; `mkdocs-jupyter` unsupported in Zensical ([SciPy Guide](https://learn.scientific-python.org/development/guides/docs/)) | Blog plugin (MkDocs); no slides/PDF | Manual WASM embeds only | **Avoid.** Material for MkDocs hits **EOL May 5, 2027**; MkDocs 1.x is closed to PRs and Zensical 0.1.0 is early beta ([MkDocs Material](https://squidfunk.github.io/mkdocs-material/changelog/), [Zensical](https://zensical.org/upcoming-changes/)). |

**Recommendation:** Build `mathngn.org/qtm_synth` with **Quarto** deployed via GitHub Actions (zero server ops). Pair every tutorial notebook with **Colab + Binder badges** (matching Quantum Metal’s proven pattern) and embed **JupyterLite 0.8 (Pyodide)** for lightweight, zero-install pure-Python intro labs ([Quantum Metal Releases](https://github.com/qiskit-community/qiskit-metal/releases), [Jupyter Blog](https://jupyter.org/medium-archive/myst/)).

---

## 4. Ten-Loop Content Program (All Tutorials Laptop-Runnable)

| Loop | Blog Post Title | Laptop-Runnable Tutorial Notebook | Seminar / Talk Topic | Candidate Paper |
|---|---|---|---|---|
| **1. Walking skeleton (GHZ/QFT/QPE/Grover/Shor-15)** | *Why Quantum Compilers Need Certificates, Not Just Transpilers* | `01_certified_shor15.ipynb`: Lower Shor-15 & QPE to gates and verify unitary equivalence locally | UF Quantum Wednesday: *Certified Multi-Level Lowering in `qtm_synth`* | arXiv technical note (`quant-ph` / `cs.PL`) |
| **2. English front end + typed intent & repair** | *From Plain English to Typed Quantum Intent Without Hallucinated Gates* | `02_english_to_intent.ipynb`: Prompt -> typed IR -> automated verification repair loop on laptop CPU | QCE27 BoF / openQSE: *Typed Intent & Repair Loops for Agentic Quantum EDA* | QCE27 Workshop Paper (due Jul 2, 2027) |
| **3. Hierarchical blocks & certificates (Shor-21)** | *Composing Certified Quantum Blocks: Scaling from Shor-15 to Shor-21* | `03_block_certificates_shor21.ipynb`: Build reusable modular-adder blocks with `kickmix`-style fuzzing | UF Quantum Wednesday: *Composable Block Certificates for FT Algorithms* | arXiv preprint (feeds JOSS/QCE27) |
| **4. Synthesis & optimization plugins** | *Plugging In Optimal Synthesizers Without Vendor Lock-In* | `04_synthesis_plugins.ipynb`: Benchmark peephole/Clifford/T-count plugins on MQT Bench circuits | openQSE Seminar: *Plugin Architectures for Open Quantum Synthesis* | QCE27 Technical Paper (QSYS, due Apr 26, 2027) |
| **5. Resource estimation & RSA-2048 (v0.1)** | *Reproducing an RSA-2048 Resource Estimate on Your Laptop in 60 Seconds* | `05_rsa2048_resource_budget.ipynb`: Interactive T-count, logical-qubit, and runtime trade-off explorer | QCE27 Tutorial Proposal (due Apr 12, 2027): *End-to-End Quantum Design with `qtm_synth`* | **JOSS** paper (once >= 6 mo public history) |
| **6. Error-correction layer** | *Lowering Algorithms into Surface Codes: What Textbooks Leave Out* | `06_algorithm_to_surface_code.ipynb`: Compile a logical block to Stim circuits and decode syndrome shots locally | UF Quantum Wednesday: *Closing the Algorithm-to-QEC Teaching Gap* | *Quantum* Software Showcase |
| **7. Device targets & architecture sweeps** | *Hardware-Software Co-Design: Sweeping Qubit Topologies Before Fabrication* | `07_topology_architecture_sweep.ipynb`: Compare heavy-hex, grid, and all-to-all targets on one design | openQSE / DAC 2028: *Automated Architecture Sweeps in Open Quantum EDA* | ACM TQC / IEEE TQE |
| **8. Pulse & physics** | *From Abstract Gate Error Budgets to Transmon Pulses with QuTiP & `scqubits`* | `08_pulse_and_hamiltonian.ipynb`: Simulate a calibrated X/CZ pulse and extract leakage on laptop CPU | University guest lecture / QCE28 Workshop: *Bridging Compilers and cQED Physics* | IEEE TQE Tutorial Article |
| **9. Chip layout (superconducting first)** | *Closing the Loop: From English Spec to Open-Source Superconducting GDS* | `09_spec_to_superconducting_gds.ipynb`: Generate a 2-to-4-qubit parametric chip layout via QPDK/Quantum Metal (no HFSS) | FOSDEM 2028 Open Hardware/CAD Devroom: *Open-Source Quantum Chip Compilation* | ACM TQC / IEEE TQE |
| **10. Lean 4 certified blocks (v1.0)** | *Machine-Checked Quantum Hardware: Proving Core `qtm_synth` Blocks in Lean 4* | `10_lean4_verified_blocks.ipynb`: Inspect and verify a Lean 4 proof of a reversible adder + export to circuit | PLanQC 2028 (with POPL): *Lean 4 Certified Block Libraries in `qtm_synth`* | *Quantum* / ACM TQC (v1.0 flagship paper) |

---

## 5. Audience Tracks, Traction Signals & Risks

### Three Audience Tracks
1. **Learners:** Zero-install browser/Colab notebooks that break the "toy-circuit ceiling," walking smoothly from English intent -> Shor-15/21 -> QEC -> pulse -> GDS layout on a standard laptop.
2. **Educators:** Modular Quarto chapters, drop-in syllabus maps (1-week lab to full semester), auto-graded verification assertions, and RevealJS lecture slides under Apache-2.0 / CC-BY-4.0.
3. **Practitioners:** Reproducible RSA-2048/chemistry resource reports, plugin benchmarks against MQT Bench/Metriq, MCP/agent integration, and Lean 4 certified blocks usable in production research.

### Measurable Signals of Traction (First 12 Months)
1. **Executable engagement:** >= 500 monthly notebook launches/completions across Colab/Binder/JupyterLite and >= 300 GitHub stars.
2. **Educator adoption:** >= 3 university courses or workshops (e.g., QDW, QWorld, graduate seminars) adopting at least one `qtm_synth` lab.
3. **External contributions:** >= 10 merged external PRs (e.g., via unitaryHACK 2027) and >= 2 invited talks (UF Quantum Wednesday, openQSE).
4. **Scholarly footprint:** >= 1 accepted QCE27 contribution (tutorial/paper) + JOSS submission queued at month 6 + >= 5 external arXiv citations.

### Top Risks
1. **Notebook Bit-Rot:** Upstream changes in Qiskit, Qualtran, Stim, `scqubits`, or QPDK silently break tutorials; **mitigation:** run every tutorial notebook in weekly CI on pinned `uv` lockfiles before deploying `mathngn.org/qtm_synth`.
2. **Laptop Compute Ceiling (Loops 6–9):** Heavy QEC decoding, QuTiP master equations, and FEM solvers stall on student laptops; **mitigation:** enforce a strict < 60-second CPU budget per tutorial using small pedagogical instances (2–4 qubits, small code distance) and analytical/open-solver fallbacks (no Ansys HFSS required).
3. **Content-Code Drift:** Publishing ambitious blogs/talks faster than certified code ships erodes credibility; **mitigation:** couple each loop’s blog and tutorial to a tagged GitHub release where Quarto executes the real package live at build time.

## Unverified / Open Questions
- **IEEE/ACM ICCAD 2027** dates and CFP deadlines are not yet published as of December 25, 2026 ([CALAS Deadlines](https://cityuhk-calas.github.io/deadlines/)).
- **unitaryHACK 2027** and **unitaryCON 2027** dates have not yet been announced.
- **Qiskit Seminar Series** live 2026–2027 speaker submission process was not verified from current IBM pages; Unitary Foundation’s Quantum Wednesday and openQSE are verified active alternatives.
- **QOSF Mentorship** 2026/2027 cohort schedule was not published on checked pages ([Ignite Curiosity](https://ignitecuriosity.org/quantum/careers.html)).
