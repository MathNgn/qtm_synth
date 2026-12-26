"""Two-level Boolean cover minimization with an independent re-check.

Conventions (used everywhere in ``qtm_synth.optimize``):

* A function of ``n`` variables is given by its ON set, a set of minterm integers.
  Variable ``i`` of minterm ``m`` is ``(m >> i) & 1``, which is qubit ``i`` in Qiskit.
* A cube is a string of length ``n`` over ``'0'``, ``'1'``, ``'-'``; character ``i`` is
  variable ``i``.  So the cube string is the Qiskit bit string *reversed*: minterm 6
  (Qiskit ``"110"``) is the cube ``"011"``.

``minimize`` uses TopoSpine (Alan J. Coppola's MIT package, an optional dependency) when it
can be imported, and otherwise a small Quine-McCluskey + exact/greedy cover written here
and labelled ``"qm"``.  Whatever the minimizer says, the cover is re-verified against the
truth table here, and the minimum cube count is recomputed independently (exactly, for
small instances) before any optimality claim is passed on.
"""

from __future__ import annotations

import subprocess
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

# --------------------------------------------------------------------------- cube algebra


def minterm_cube(m: int, n: int) -> str:
    """The full cube (all literals fixed) for minterm ``m``."""
    return "".join("1" if (m >> i) & 1 else "0" for i in range(n))


def cube_minterms(c: str) -> list[int]:
    """All minterms inside cube ``c``."""
    out = [0]
    for i, ch in enumerate(c):
        if ch == "1":
            out = [m | (1 << i) for m in out]
        elif ch == "-":
            out = out + [m | (1 << i) for m in out]
    return out


def cube_contains(c: str, m: int) -> bool:
    for i, ch in enumerate(c):
        if ch != "-" and int(ch) != (m >> i) & 1:
            return False
    return True


def literals(c: str) -> int:
    """Number of fixed positions (the controls + target of its multi-controlled Z)."""
    return sum(ch != "-" for ch in c)


def intersect(a: str, b: str) -> str | None:
    """Cube intersection, or None if empty."""
    out = []
    for x, y in zip(a, b):
        if x == "-":
            out.append(y)
        elif y == "-" or x == y:
            out.append(x)
        else:
            return None
    return "".join(out)


def disjoint_sharp(a: str, b: str) -> list[str]:
    """``a`` minus ``b`` as a list of pairwise disjoint cubes."""
    if intersect(a, b) is None:
        return [a]
    pieces: list[str] = []
    cur = list(a)
    for j, (x, y) in enumerate(zip(a, b)):
        if x == "-" and y != "-":
            piece = cur.copy()
            piece[j] = "1" if y == "0" else "0"
            pieces.append("".join(piece))
            cur[j] = y
    return pieces


def truth_table_or(cubes: Iterable[str], n: int) -> list[int]:
    """SOP semantics: f(m) = OR of cubes."""
    tt = [0] * (1 << n)
    for c in cubes:
        for m in cube_minterms(c):
            tt[m] = 1
    return tt


def truth_table_xor(cubes: Iterable[str], n: int) -> list[int]:
    """ESOP semantics (what a product of multi-controlled Z gates computes)."""
    tt = [0] * (1 << n)
    for c in cubes:
        for m in cube_minterms(c):
            tt[m] ^= 1
    return tt


def verify_sop(cubes: Sequence[str], on_set: Iterable[int], n: int,
               dc_set: Iterable[int] = ()) -> dict[str, Any]:
    """Independent check: every ON minterm covered, no OFF minterm touched."""
    on, dc = set(on_set), set(dc_set)
    bad_len = [c for c in cubes if len(c) != n or set(c) - set("01-")]
    if bad_len:
        return {"ok": False, "detail": f"malformed cubes {bad_len[:3]}"}
    tt = truth_table_or(cubes, n)
    missed = sorted(m for m in on if not tt[m])
    touched = sorted(m for m in range(1 << n) if tt[m] and m not in on and m not in dc)
    ok = not missed and not touched
    return {"ok": ok, "missed_on": missed[:8], "touched_off": touched[:8],
            "detail": "cover is exact on the care set" if ok else
            f"missed ON {missed[:8]}, touched OFF {touched[:8]}"}


# --------------------------------------------------------------------------- QM fallback


def prime_implicants(on_set: Iterable[int], n: int, dc_set: Iterable[int] = ()) -> list[str]:
    """Quine-McCluskey prime implicants of ON + DC."""
    cur = {minterm_cube(m, n) for m in set(on_set) | set(dc_set)}
    primes: set[str] = set()
    while cur:
        merged: set[str] = set()
        used: set[str] = set()
        lst = sorted(cur)
        for i, a in enumerate(lst):
            for b in lst[i + 1:]:
                diff = [k for k in range(n) if a[k] != b[k]]
                if len(diff) == 1 and "-" not in (a[diff[0]], b[diff[0]]):
                    k = diff[0]
                    merged.add(a[:k] + "-" + a[k + 1:])
                    used.add(a)
                    used.add(b)
        primes |= cur - used
        cur = merged
    return sorted(primes)


def exact_cover(on_set: Iterable[int], candidates: Sequence[str], *,
                node_limit: int = 200_000) -> tuple[list[str], bool, int]:
    """Minimum-cardinality subset of ``candidates`` covering ``on_set``.

    Branch and bound on bit masks with essential extraction and a disjoint-rows lower
    bound.  Returns (cover, proven_optimal, lower_bound).  If the node budget runs out the
    best cover found so far is returned with ``proven_optimal=False``.
    """
    on = sorted(set(on_set))
    idx = {m: k for k, m in enumerate(on)}
    masks = []
    for c in candidates:
        mk = 0
        for m in cube_minterms(c):
            if m in idx:
                mk |= 1 << idx[m]
        masks.append(mk)
    full = (1 << len(on)) - 1
    if full == 0:
        return [], True, 0
    row_cols = [[j for j, mk in enumerate(masks) if (mk >> r) & 1] for r in range(len(on))]
    if any(not rc for rc in row_cols):
        raise ValueError("some ON minterm is covered by no candidate")

    def lower(rem: int) -> int:
        # greedy set of pairwise "independent" rows: no column covers two of them
        lb, blocked = 0, 0
        r = rem
        while r:
            low = r & -r
            k = low.bit_length() - 1
            r ^= low
            if not (blocked >> k) & 1:
                lb += 1
                for j in row_cols[k]:
                    blocked |= masks[j]
        return lb

    # greedy upper bound
    rem, greedy = full, []
    while rem:
        j = max(range(len(masks)), key=lambda j: bin(masks[j] & rem).count("1"))
        greedy.append(j)
        rem &= ~masks[j]
    best = [list(greedy)]
    nodes = [0]
    root_lb = lower(full)
    exhausted = [False]

    def bb(rem: int, chosen: list[int]) -> None:
        if nodes[0] >= node_limit:
            exhausted[0] = True
            return
        nodes[0] += 1
        if rem == 0:
            if len(chosen) < len(best[0]):
                best[0] = list(chosen)
            return
        if len(chosen) + lower(rem) >= len(best[0]):
            return
        # branch on the uncovered row with fewest covering columns
        r, k_best, n_best = rem, -1, 1 << 30
        while r:
            low = r & -r
            k = low.bit_length() - 1
            r ^= low
            if len(row_cols[k]) < n_best:
                k_best, n_best = k, len(row_cols[k])
        for j in sorted(row_cols[k_best], key=lambda j: -bin(masks[j] & rem).count("1")):
            chosen.append(j)
            bb(rem & ~masks[j], chosen)
            chosen.pop()

    bb(full, [])
    cover = [candidates[j] for j in best[0]]
    proven = not exhausted[0]
    return cover, proven, (len(cover) if proven else root_lb)


def qm_minimize(on_set: Iterable[int], n: int, dc_set: Iterable[int] = (), *,
                node_limit: int = 200_000) -> tuple[list[str], bool, int]:
    """Plain Quine-McCluskey primes + exact cover (greedy if the budget runs out)."""
    on = set(on_set)
    if not on:
        return [], True, 0
    primes = prime_implicants(on, n, dc_set)
    return exact_cover(on, primes, node_limit=node_limit)


# --------------------------------------------------------------------------- TopoSpine


def topospine_info() -> dict[str, Any] | None:
    """Version and git commit of TopoSpine, or None if it is not importable."""
    try:
        import topospine  # noqa: F401
        from topospine.cover import espresso_horn_minimize  # noqa: F401
    except Exception:  # optional dependency
        return None
    info: dict[str, Any] = {"version": getattr(topospine, "__version__", "unknown")}
    try:
        root = Path(topospine.__file__).resolve().parent
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        if out.returncode == 0:
            info["commit"] = out.stdout.strip()
    except Exception:
        pass
    return info


def _bits(c: Any) -> str:
    if isinstance(c, str):
        return c
    return "".join("-" if b is None else str(int(b)) for b in c.bits)


@dataclass
class CoverResult:
    cubes: list[str]
    method: str  # "topospine" | "qm"
    cost: int  # number of cubes
    certified_optimal: bool | None
    lower_bound: int | None
    upper_bound: int | None
    seconds: float
    meta: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def minimize(on_set: Iterable[int], n: int, dc_set: Iterable[int] = (), *,
             use_topospine: bool = True, exact_check_max_n: int = 7) -> CoverResult:
    """Minimum (or near-minimum) SOP cover of ``on_set``, re-verified here.

    ``certified_optimal`` is True only if the returned cover passes the independent
    truth-table check AND its cube count equals a minimum proven by the independent exact
    solver in this module (run when ``n <= exact_check_max_n``).  When the exact check is not
    run, TopoSpine's own certificate is passed on and ``meta['lower_bound_source']`` says so.
    ``meta['topospine_findings']`` records any TopoSpine output that failed re-verification.
    """
    t0 = time.perf_counter()
    on = sorted(set(int(m) for m in on_set))
    dc = sorted(set(int(m) for m in dc_set) - set(on))
    if any(not 0 <= m < (1 << n) for m in on + dc):
        raise ValueError(f"minterms must be in [0, {1 << n})")
    meta: dict[str, Any] = {"n": n, "on": len(on), "dc": len(dc), "topospine_findings": []}

    # independent exact minimum (small n only)
    exact: tuple[list[str], bool, int] | None = None
    if n <= exact_check_max_n:
        exact = qm_minimize(on, n, dc)
        meta["independent_exact"] = {"cost": len(exact[0]), "proven": exact[1]}

    info = topospine_info() if use_topospine else None
    candidates: list[tuple[str, list[str], dict[str, Any]]] = []
    if info is not None:
        meta["topospine"] = info
        from topospine.cover import espresso_horn_minimize, minimize_cube_array

        on_c = [minterm_cube(m, n) for m in on]
        dc_c = [minterm_cube(m, n) for m in dc]
        if on_c:
            try:
                e = espresso_horn_minimize(on_c, dc_cubes=dc_c)
                cubes = [_bits(c) for c in e.cover]
                claim = {"solver": "espresso_horn_minimize", "cost": e.cost,
                         "lower_bound": e.lower_bound, "upper_bound": e.upper_bound,
                         "certified_optimal": bool(e.certified_optimal),
                         "seconds": e.wall_time_s}
                candidates.append(("espresso_horn", cubes, claim))
            except Exception as ex:  # report, do not hide
                meta["topospine_findings"].append(f"espresso_horn_minimize raised {ex!r}")
            if not dc_c:
                try:
                    r = minimize_cube_array(on_c)
                    candidates.append(("minimize_cube_array", [_bits(c) for c in r.cubes],
                                       {"solver": "minimize_cube_array", "cost": r.cost,
                                        "seconds": r.wall_time_s,
                                        "claim": "absolute minimum over Blake primes"}))
                except Exception as ex:
                    meta["topospine_findings"].append(f"minimize_cube_array raised {ex!r}")
        else:
            candidates.append(("empty", [], {"solver": "trivial"}))

    chosen: tuple[str, list[str], dict[str, Any]] | None = None
    for name, cubes, claim in candidates:
        chk = verify_sop(cubes, on, n, dc)
        claim["verified"] = chk["ok"]
        if not chk["ok"]:
            meta["topospine_findings"].append(f"{name} returned a wrong cover: {chk['detail']}")
            continue
        if exact is not None and exact[1] and claim.get("certified_optimal") \
                and len(cubes) != len(exact[0]):
            meta["topospine_findings"].append(
                f"{name} claimed certified optimal at cost {len(cubes)} but an exact "
                f"minimum of {len(exact[0])} exists")
            claim["certificate_contradicted"] = True
        if chosen is None or len(cubes) < len(chosen[1]):
            chosen = (name, cubes, claim)
    meta["topospine_claims"] = [c[2] for c in candidates]

    if chosen is not None:
        method, cubes, claim = "topospine", chosen[1], chosen[2]
        meta["solver"] = chosen[0]
        if exact is not None and exact[1]:
            certified: bool | None = len(cubes) == len(exact[0])
            lb, ub = len(exact[0]), len(cubes)
            meta["lower_bound_source"] = "independent exact solver (qtm_synth QM + B&B)"
            if len(exact[0]) < len(cubes):
                # TopoSpine verified but not minimum: keep it honest, use the smaller cover.
                meta["topospine_findings"].append(
                    f"{chosen[0]} cover has {len(cubes)} cubes; exact minimum is {len(exact[0])}")
                method, cubes = "qm", exact[0]
                certified = True
                meta["solver"] = "qm (TopoSpine cover was larger)"
        else:
            certified = bool(claim.get("certified_optimal")) if "certified_optimal" in claim else None
            lb = claim.get("lower_bound")
            ub = len(cubes)
            meta["lower_bound_source"] = "TopoSpine certificate (not independently re-proved)"
    else:
        if exact is None:
            exact = qm_minimize(on, n, dc)
        method, cubes = "qm", exact[0]
        certified = exact[1]
        lb, ub = exact[2], len(cubes)
        meta["solver"] = "qm"
        meta["lower_bound_source"] = "independent exact solver (qtm_synth QM + B&B)"

    final = verify_sop(cubes, on, n, dc)
    if not final["ok"]:  # should be impossible; never return an unverified cover
        raise RuntimeError(f"internal error: cover failed re-verification: {final['detail']}")
    meta["verified"] = final
    return CoverResult(cubes=sorted(cubes), method=method, cost=len(cubes),
                       certified_optimal=certified, lower_bound=lb, upper_bound=ub,
                       seconds=time.perf_counter() - t0, meta=meta)
