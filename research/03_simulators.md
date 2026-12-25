# qtm_synth | Simulator selection, 24 December 2026

Ship **Aer CPU, Stim, Sinter and PyMatching** as the circuit bundle. Offer QuTiP as the first optional dynamics plugin. Keep the simulator interface independent of Qiskit: [Aer is in critical-fixes-only mode](https://github.com/Qiskit/qiskit-aer), despite a November upload, and [Qiskit Dynamics was archived in October 2025](https://github.com/Qiskit/qiskit-dynamics).

## Dispatch contract and memory

Require the caller to specify samples, observables, logical failure rate, state or channel, plus tolerances. Normalize OpenQASM 3 and supported QIR subsets upstream; preserve classical dependencies, reset, timing, channel location and basis ordering. Reject unsupported semantics rather than silently dropping instructions. Pick an eligible engine first, then optimize cost.

**Sizing estimate, not measured throughput.** Budget half of 32 GiB laptop RAM, 80 GiB GPU RAM or 1 TiB aggregate cluster memory for one complex128 array. From [Aer's 16 bytes per amplitude](https://qiskit.github.io/qiskit-aer/stubs/qiskit_aer.AerSimulator.html), vector V costs 16 × 2ⁿ bytes and density D costs 16 × 4ⁿ. Thus V fits **30/31/35** qubits and D **15/15/17** respectively, only where that execution mode exists. Reserve more for replicas, operators and solver workspace. For multilevel dynamics replace 2ⁿ by the product of local dimensions. For structured S methods, no portable triple is defensible: pilot on each target and cap peak memory, time and approximation error. Report the actual limiting variable below.

## Evidence and integration assessment

Links give latest observed package uploads (UTC, MM-DD in 2026 unless noted) or tagged releases. Recency is a maintenance signal, not a support promise. A = Apache-2.0, B = BSD-3-Clause. Python fit is our integration judgment: direct Python unless noted. M = intermediate measurement; F = feed-forward; ? = unverified, not absent. Noise and control claims are method-specific.

|Engine, version, date, license|Method, input and Python fit|Noise; control|
|---|---|---|
|[Aer 0.18.4, 11-17 A](https://pypi.org/pypi/qiskit-aer/json)|[Qiskit V/D, S matrix product states (MPS), approximate stabilizer rank](https://qiskit.github.io/qiskit-aer/stubs/qiskit_aer.AerSimulator.html)|NoiseModel; [M/F including if/else](https://raw.githubusercontent.com/Qiskit/qiskit-aer/main/qiskit_aer/backends/aer_compiler.py)|
|[qsimcirq 0.22.1, 08-31 A](https://pypi.org/pypi/qsimcirq/json)|Cirq V, hybrid Schrödinger-Feynman|[Channel trajectories](https://quantumai.google/qsim/tutorials/noisy_qsimcirq); ?|
|[Stim](https://pypi.org/pypi/stim/json) + [Sinter](https://pypi.org/pypi/sinter/json) 1.16.0, [PyMatching 2.4.0](https://pypi.org/pypi/pymatching/json), all 05-22 A|S tableau, native detector circuits; Sinter trials, matching decoder|[Pauli noise; M, single-control Pauli F](https://github.com/quantumlib/Stim)|
|[Tesseract 0.1.1.dev20261214041958, 12-14 A](https://pypi.org/pypi/tesseract-decoder/json)|Experimental search decoder, beam budget|Detector errors; not a circuit executor|
|[cuQuantum SDK](https://pypi.org/pypi/cuquantum-cu12/json) / [Python 26.12.0, 12-15 B](https://pypi.org/pypi/cuquantum-python-cu12/json)|[cuStateVec V, cuTensorNet S contraction width](https://docs.nvidia.com/cuda/cuquantum/latest/); low-level|Delegate noise/control to host; [separate NVIDIA SDK terms](https://docs.nvidia.com/cuda/cuquantum/26.03.1/license.html)|
|[CUDA-Q 0.17.0, 11-16 A](https://pypi.org/pypi/cudaq/json)|Kernel API, V/D/S|[CPU density, GPU trajectories; dynamic support target-dependent](https://nvidia.github.io/cuda-quantum/latest/using/backends/sims/noisy.html)|
|[QuEST 4.3.0, 09-24](https://zenodo.org/records/22943137) [MIT](https://raw.githubusercontent.com/QuEST-Kit/QuEST/main/LICENCE.txt)|[C/C++ bridge, GPU/MPI V/D](https://github.com/QuEST-Kit/QuEST)|[Decoherence](https://quest.qtechtheory.org/docs/decoherence/); M, host F|
|[Qulacs 0.6.14, 07-29 MIT](https://pypi.org/pypi/qulacs/json)|Native V/D|[Stochastic gates; M/F Adaptive](https://docs.qulacs.org/en/latest/guide/2.0_python_advanced.html)|
|[Lightning 0.45.0, 05-12 A](https://pypi.org/pypi/pennylane-lightning/json)|PennyLane device V, GPU/MPI options|Noise and M/F ? per device|
|[MQT DDSIM 2.7.0, 10-12 MIT](https://pypi.org/pypi/mqt.ddsim/json)|Qiskit S decision-diagram node count|Stochastic/deterministic; M/reset, F ?|
|[quimb 1.16.0, 11-10 A](https://pypi.org/pypi/quimb/json)|[Native S general networks/MPS](https://quimb.readthedocs.io/en/latest/tensor-circuit.html)|Noise and M/F ?|
|[TensorCircuit-NG 1.11.0, 11-25 A](https://pypi.org/pypi/tensorcircuit-ng/json)|[Native S tensor networks](https://arxiv.org/html/2602.14167); prefer over [legacy 0.12.0, 2024-03-15](https://pypi.org/pypi/tensorcircuit/json)|Gate/readout errors; M/F ?|
|[ITensorMPS.jl 0.4.4, 12-15](https://github.com/ITensor/ITensorMPS.jl/releases) [A](https://github.com/ITensor/ITensorMPS.jl)|Julia bridge, S bond dimension|Custom modeling; M/F ?|
|[IBM pauli-prop 0.2.1, 08-20](https://pypi.org/pypi/pauli-prop/json) [A](https://github.com/Qiskit/pauli-prop)|S observable term count, Python|Channels; no sampling contract proposed|
|[PauliPropagation.jl 0.9.2, 10-23](https://github.com/MSRudolph/PauliPropagation.jl/releases) [A](https://github.com/MSRudolph/PauliPropagation.jl)|S term count, Julia bridge|Pauli noise; observables only in adapter|
|[Clifft 0.15.0, 12-15 A](https://pypi.org/pypi/clifft/json)|S exact near-Clifford, Stim-like or restricted QASM 2|Noise, M; F ?|
|[QuTiP 5.4.0, 12-14 B](https://pypi.org/pypi/qutip/json)|[Hamiltonian V/D](https://qutip.readthedocs.io/en/stable/guide/dynamics/dynamics-master.html)|Lindblad; event splitting proposed|
|[Qiskit Dynamics 0.6.0, 2025-10-07 A](https://pypi.org/pypi/qiskit-dynamics/json)|Legacy Hamiltonian solver; avoid|M/F ?|
|[Dynamiqs 0.3.7, 10-15 Apache](https://pypi.org/pypi/dynamiqs/json)|[Differentiable](https://www.dynamiqs.org/) D|[Lindblad](https://www.dynamiqs.org/stable/documentation/basics/open-systems.html); M/F ?|
|[Pulser 1.10.3, 12-21 A](https://pypi.org/pypi/pulser/json)|Neutral-atom sequences, backend-sized|[Noise models](https://docs.pasqal.com/pulser/v1.1.1/tutorials/noisy_sim/); M/F ?|
|[Bloqade 0.39.0, 12-10 A + LLVM exceptions](https://pypi.org/pypi/bloqade/json)|[Analog 0.16.9, 03-02 A](https://pypi.org/pypi/bloqade-analog/json), Rydberg DSL|Analog noise and M/F ?|

## Automatic routes proposed

|Request|Primary|Fallback or refusal condition|
|---|---|---|
|Clifford memory, Pauli errors|Stim → Sinter → PyMatching for graphlike detectors|Test Tesseract on correlated cases; small Aer reference if incompatible.|
|20-qubit noisy samples|Aer trajectories, 16 MiB/vector; full D would need 16 TiB|qsim if Cirq channels match; increase shots until confidence target or budget.|
|40 qubits, low entanglement|Aer MPS, log peak bond and discarded weight|quimb contraction pilot; reject uncontrolled truncation.|
|60+ qubits, generic reversible logic|Resource report only by default|Validate small independent fixtures; never substitute estimates for samples.|
|Transmon pulse|QuTiP, explicit levels, couplings, drive and collapse operators|Dynamiqs cross-check; sweep timestep and level cutoff before reporting leakage.|

## Unverified / open questions

No hardware benchmarks or cross-version compatibility tests performed. Native QIR/OpenQASM 3 coverage, unmarked dynamic behavior, latest SDK redistribution terms and legacy TensorCircuit licensing require verification before enablement.

## Ranked adoption and three risks

1. Aer CPU first for breadth. **Maintenance risk:** keep golden tests and a Qulacs adapter boundary.
2. Stim bundle next for memory trials. **Semantic risk:** reject unsupported feedback and channels before translation.
3. QuTiP optional, then quimb and CUDA-Q by demand. **Cost risk:** stop on bond, memory or shot limits; defer other engines until measured wins justify packaging.
