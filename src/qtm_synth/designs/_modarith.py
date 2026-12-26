"""Reversible modular arithmetic for the Shor design (pure Qiskit).

Construction: Beauregard, "Circuit for Shor's algorithm using 2n+3 qubits"
(https://arxiv.org/abs/quant-ph/0205095), built on Draper's Fourier-space adder.

Register conventions (all little-endian, qubit 0 of a register is the least significant bit):

* ``x``   n qubits, the multiplied register (n = N.bit_length()).
* ``b``   n+1 qubits, scratch accumulator; it must start and end in |0>.
* ``anc`` 1 qubit, the modular-adder overflow flag; starts and ends in |0>.

Inside Fourier space the ``b`` register is held *without* the final QFT swaps, so Fourier
qubit j carries the phase for weight 2**(m-1-j) (m = n+1).  Only basis inputs x < N are
specified; inputs x >= N are outside the contract (as in Beauregard's paper).
"""

from __future__ import annotations

import math

from qiskit import QuantumCircuit, QuantumRegister
from qiskit.circuit import Qubit
from qiskit.circuit.library import MCPhaseGate, PhaseGate
from qiskit.synthesis import synth_qft_full


def nbits(N: int) -> int:
    return N.bit_length()


def _qft(m: int, inverse: bool = False) -> QuantumCircuit:
    """Exact QFT on m qubits without the trailing swaps (Fourier bits come out reversed)."""
    return synth_qft_full(m, do_swaps=False, inverse=inverse)


def _phi_add(qc: QuantumCircuit, b: list[Qubit], const: int, ctrls: list[Qubit], sign: int = 1) -> None:
    """Add sign*const to the Fourier-space register b, controlled on ctrls (0, 1 or 2 qubits)."""
    m = len(b)
    for j, q in enumerate(b):
        theta = sign * 2 * math.pi * const * 2 ** (m - 1 - j) / 2**m
        theta = math.remainder(theta, 2 * math.pi)
        if abs(theta) < 1e-15:
            continue
        if not ctrls:
            qc.append(PhaseGate(theta), [q])
        elif len(ctrls) == 1:
            qc.cp(theta, ctrls[0], q)
        else:
            qc.append(MCPhaseGate(theta, len(ctrls)), [*ctrls, q])


def _phi_add_mod(qc: QuantumCircuit, b: list[Qubit], anc: Qubit, a: int, N: int,
                 ctrls: list[Qubit], inverse: bool = False) -> None:
    """Beauregard's doubly controlled phi-ADD(a)-MOD(N) on Fourier-space b (b < N assumed)."""
    m = len(b)
    msb = b[m - 1]  # after the inverse QFT, b is back in computational order; MSB is b[m-1]
    qft, iqft = _qft(m), _qft(m, inverse=True)

    def body(sub: QuantumCircuit) -> None:
        _phi_add(sub, b, a, ctrls)
        _phi_add(sub, b, N, [], sign=-1)
        sub.compose(iqft, b, inplace=True)
        sub.cx(msb, anc)
        sub.compose(qft, b, inplace=True)
        _phi_add(sub, b, N, [anc])
        _phi_add(sub, b, a, ctrls, sign=-1)
        sub.compose(iqft, b, inplace=True)
        sub.x(msb)
        sub.cx(msb, anc)
        sub.x(msb)
        sub.compose(qft, b, inplace=True)
        _phi_add(sub, b, a, ctrls)

    if not inverse:
        body(qc)
    else:
        tmp = QuantumCircuit(*qc.qregs)
        body(tmp)
        qc.compose(tmp.inverse(), inplace=True)


def controlled_modmul_pieces(a: int, N: int) -> list[tuple[str, QuantumCircuit]]:
    """Controlled in-place multiplier |c>|x>|0>|0> -> |c>|(a^c) x mod N>|0>|0> for x < N, as a
    list of pieces (QFT on b, one controlled modular adder per bit of x, inverse QFT, controlled
    swaps, then the inverse multiply-add by a^-1).  Every piece acts on ctrl (1), x (n),
    b (n+1), anc (1); composing them in order gives the multiplier.  Width 2n+3.
    """
    if math.gcd(a, N) != 1:
        raise ValueError(f"multiplier {a} is not invertible mod {N}")
    n = nbits(N)
    regs = (QuantumRegister(1, "ctrl"), QuantumRegister(n, "x"), QuantumRegister(n + 1, "b"),
            QuantumRegister(1, "anc"))
    c, x, b, anc = regs
    m = n + 1

    def piece() -> QuantumCircuit:
        return QuantumCircuit(*regs)

    def qft(inv: bool) -> QuantumCircuit:
        q = piece()
        q.compose(_qft(m, inverse=inv), list(b), inplace=True)
        return q

    def modadd(const: int, i: int, inv: bool) -> QuantumCircuit:
        q = piece()
        _phi_add_mod(q, list(b), anc[0], const, N, [c[0], x[i]], inverse=inv)
        return q

    ainv = pow(a, -1, N)
    out = [("qft_b", qft(False))]
    out += [(f"add{(a * 2**i) % N}_x{i}", modadd((a * 2**i) % N, i, False)) for i in range(n)]
    out.append(("iqft_b", qft(True)))
    sw = piece()
    for i in range(n):
        sw.cswap(c[0], x[i], b[i])
    out.append(("cswap", sw))
    # inverse of [QFT, add(ainv 2^i) for i ascending, IQFT] is [QFT, add^-1 descending, IQFT]
    out.append(("qft_b", qft(False)))
    out += [(f"sub{(ainv * 2**i) % N}_x{i}", modadd((ainv * 2**i) % N, i, True)) for i in reversed(range(n))]
    out.append(("iqft_b", qft(True)))
    return out


def controlled_modmul(a: int, N: int) -> QuantumCircuit:
    """The pieces of controlled_modmul_pieces composed into one circuit (qubit order ctrl, x, b, anc)."""
    pieces = controlled_modmul_pieces(a, N)
    qc = QuantumCircuit(*pieces[0][1].qregs, name=f"cmul{a}mod{N}")
    for _, pc in pieces:
        qc.compose(pc, inplace=True)
    return qc


# ---------------------------------------------------------------------------------------------
# Second construction: transformation-based reversible synthesis (Miller, Maslov, Dueck,
# "A transformation based algorithm for reversible logic synthesis", DAC 2003) of the classical
# permutation f(x) = a x mod N for x < N, f(x) = x for N <= x < 2^n.  Output: X / MCX gates only,
# no ancillas, n qubits (+1 control).  Gate count grows like n 2^n, so this is for small N only.
# ---------------------------------------------------------------------------------------------
def mmd_gates(perm: list[int], n: int) -> list[tuple[tuple[int, ...], int]]:
    """Return MCX gates (controls, target), in circuit order, realising the permutation `perm`."""
    f = list(perm)
    found: list[tuple[tuple[int, ...], int]] = []

    def apply(ctrls: tuple[int, ...], tgt: int) -> None:
        mask = sum(1 << c for c in ctrls)
        for j in range(len(f)):
            if f[j] & mask == mask:
                f[j] ^= 1 << tgt
        found.append((ctrls, tgt))

    for i in range(2**n):
        if f[i] == i:
            continue
        for p in range(n):  # bits that must be set: control on the ones of the current value
            if (i >> p) & 1 and not (f[i] >> p) & 1:
                apply(tuple(q for q in range(n) if (f[i] >> q) & 1), p)
        for p in range(n):  # bits that must be cleared: control on the ones of i
            if not (i >> p) & 1 and (f[i] >> p) & 1:
                apply(tuple(q for q in range(n) if (i >> q) & 1), p)
        assert f[i] == i
    return found[::-1]


def mult_permutation(a: int, N: int) -> list[int]:
    n = nbits(N)
    return [(a * x) % N if x < N else x for x in range(2**n)]


def controlled_modmul_perm(a: int, N: int) -> QuantumCircuit:
    """Controlled |c>|x> -> |c>|(a^c) x mod N> (x < N; x >= N unchanged).  Qubit order: ctrl, x."""
    if math.gcd(a, N) != 1:
        raise ValueError(f"multiplier {a} is not invertible mod {N}")
    n = nbits(N)
    c, x = QuantumRegister(1, "ctrl"), QuantumRegister(n, "x")
    qc = QuantumCircuit(c, x, name=f"cmul{a}mod{N}_perm")
    for ctrls, tgt in mmd_gates(mult_permutation(a, N), n):
        qc.mcx([c[0], *(x[q] for q in ctrls)], x[tgt])
    return qc
