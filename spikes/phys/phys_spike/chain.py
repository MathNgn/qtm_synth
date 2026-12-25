"""qtm_synth physical-layer spike: intent -> device params -> GDS -> extracted params -> Hamiltonian -> check.

Provenance tags on every number:
  "solved"     : numerical solve (scqubits diagonalisation / root finding)
  "fem-lookup" : interpolation in qpdk's shipped Palace electrostatic FEM datasets (not run here)
  "analytic"   : closed-form CPW conformal-mapping formulas (qpdk / sax)
  "fem-local"  : our own gmsh + scikit-fem 2D cross-section solve (run here)
  "circuit"    : qpdk SAX S-parameter model built on the FEM-lookup capacitances
"""
from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass, field

import numpy as np
from scipy.optimize import brentq, least_squares

E = 1.602176634e-19
H = 6.62607015e-34
HBAR = H / (2 * math.pi)
PHI0 = H / (2 * E)

TOL = {"f01_MHz": 20.0, "anharmonicity_MHz": 25.0, "resonator_MHz": 20.0, "g_frac": 0.15}


def ec_from_c(c_farad):  # GHz
    return E**2 / (2 * c_farad) / H / 1e9


def c_from_ec(ec_ghz):
    return E**2 / (2 * ec_ghz * 1e9 * H)


def lj_from_ej(ej_ghz):
    return (PHI0 / (2 * math.pi)) ** 2 / (ej_ghz * 1e9 * H)


def ej_from_lj(lj):
    return (PHI0 / (2 * math.pi)) ** 2 / lj / H / 1e9


# ------------------------------------------------------------------ 1. targets (scqubits)
def transmon_levels(ej, ec, ncut=31):
    import scqubits as scq
    ev = scq.Transmon(EJ=ej, EC=ec, ng=0.0, ncut=ncut, truncated_dim=4).eigenvals(evals_count=3)
    return ev[1] - ev[0], (ev[2] - ev[1]) - (ev[1] - ev[0])  # f01, alpha (GHz)


def solve_targets(intent: dict) -> dict:
    f01, alpha = intent["f01_GHz"], intent["anharmonicity_MHz"] / 1e3
    def res(x):
        f, a = transmon_levels(*x)
        return [f - f01, a - alpha]
    x0 = [(f01 - alpha) ** 2 / (8 * -alpha), -alpha]  # transmon asymptotics
    sol = least_squares(res, x0, xtol=1e-12, ftol=1e-12)
    ej, ec = sol.x
    f, a = transmon_levels(ej, ec)
    return {"EJ_GHz": ej, "EC_GHz": ec, "EJ_over_EC": ej / ec, "C_sigma_fF": c_from_ec(ec) * 1e15,
            "LJ_nH": lj_from_ej(ej) * 1e9, "f01_GHz": f, "alpha_MHz": a * 1e3,
            "err_f01_kHz": (f - f01) * 1e6, "err_alpha_kHz": (a - alpha) * 1e6, "provenance": "solved"}


# ------------------------------------------------------------------ 3. extraction
_CAP_CACHE: dict = {}
PLATE_FEM_RANGE = (300.0, 394.0)  # pad_length grid points in qpdk's transmon_readout_coupon_palace


def _coupon_at(plate_len):
    from qpdk import PDK
    PDK.activate()
    import jax.numpy as jnp
    import qpdk.models.readout_assembly as ra
    from qpdk.models.datasets import Dataset, GridInterpolator, maxwell_to_mutual
    cp = ra._DOUBLE_PAD_COUPON
    grid = Dataset(cp.dataset).grid("maxwell_capacitance", allow_missing=False)
    m = GridInterpolator(grid)(pad_length=plate_len, pad_offset=cp.pad_offset, feedline_gap=16.0,
                               coupling_length=800.0)
    conn = jnp.asarray([[float(n in g) for g in cp.groups] for n in grid.terminals])
    mu = np.asarray(maxwell_to_mutual(conn.T @ m @ conn))
    return {"c_ag": mu[0, 0], "c_bg": mu[1, 1], "c_ab": mu[0, 1], "c_ar": mu[0, 2], "c_br": mu[1, 2]}


def coupon_caps(plate_len: float = 394.0) -> dict:
    """Double-pad transmon readout coupon caps (F) vs coupling-plate length (um).
    Inside [300, 394] um: qpdk Palace FEM dataset ('fem-lookup'). Outside: linear extrapolation
    through the two grid points ('extrapolated', NOT FEM-verified)."""
    if not _CAP_CACHE:
        _CAP_CACHE.update({L: _coupon_at(L) for L in PLATE_FEM_RANGE})
    lo, hi = PLATE_FEM_RANGE
    a, b = _CAP_CACHE[lo], _CAP_CACHE[hi]
    t = (plate_len - lo) / (hi - lo)
    out = {k: float(a[k] + t * (b[k] - a[k])) for k in a}
    if lo <= plate_len <= hi:
        out = {k: float(v) for k, v in _coupon_at(plate_len).items()}
    out["provenance"] = "fem-lookup" if lo <= plate_len <= hi else "extrapolated"
    out["plate_len_um"] = plate_len
    return out


def cpw_analytic() -> dict:
    from qpdk.models.cpw import cpw_parameters, get_cpw_dimensions, get_cpw_substrate_params
    w, s = get_cpw_dimensions("cpw")
    h_um, t_um, eps_r, _ = get_cpw_substrate_params()
    ep, z0 = cpw_parameters(w, s)
    return {"w_um": w, "s_um": s, "h_um": h_um, "t_um": t_um, "eps_r": eps_r,
            "eps_eff": float(np.real(ep)), "Z0": float(z0), "provenance": "analytic"}


@dataclass
class Design:
    resonator_length_um: float
    LJ_nH: float
    plate_len_um: float = 394.0
    geometry: str = "qpdk double_pad_transmon_with_bbox 250x400 gap15 + plate 20xL, shorted lambda/4 CPW"
    junction_C_fF: float = 0.0
    caps: dict = field(default_factory=dict)
    cpw: dict = field(default_factory=dict)


def _kmatrix(c, c_r, cj=0.0):
    Cm = np.array([[c["c_ag"] + c["c_ab"] + c["c_ar"] + cj, -c["c_ab"] - cj, -c["c_ar"]],
                   [-c["c_ab"] - cj, c["c_bg"] + c["c_ab"] + c["c_br"] + cj, -c["c_br"]],
                   [-c["c_ar"], -c["c_br"], c_r + c["c_ar"] + c["c_br"]]])
    T = np.array([[0.5, 1, 0], [-0.5, 1, 0], [0, 0, 1]])  # (phi_q, phi_+, phi_r) -> (a, b, r)
    return np.linalg.inv(T.T @ Cm @ T)


_FR_CACHE: dict = {}


def resonator_f_circuit(length_um: float) -> float:
    """qpdk SAX distributed model (FEM-lookup coupon caps, nominal 394 um plate, qubit junction
    opened with LJ = 1 H so only capacitive loading remains): |S21| dip of the shorted lambda/4, Hz."""
    key = round(length_um, 4)
    if key in _FR_CACHE:
        return _FR_CACHE[key]
    from qpdk import PDK
    PDK.activate()
    from qpdk.models.readout_assembly import transmon_with_resonator_and_probeline as model
    f0 = 299792458.0 / math.sqrt(6.07) / (4 * length_um * 1e-6)
    for span, n in ((0.08, 8001), (0.0006, 1201)):
        f = np.linspace(f0 * (1 - span), f0 * (1 + span), n)
        s21 = np.abs(np.asarray(model(f=f, resonator_length=length_um, qubit_inductance=1.0,
                                      resonator_open_end=False)[("coupling_o1", "coupling_o2")]))
        f0 = float(f[int(np.nanargmin(s21))])
    _FR_CACHE[key] = f0
    return f0


def circuit_params(d: Design) -> dict:
    """Lumped transmon + lambda/4 mode; caps from FEM lookup, resonator from SAX circuit model,
    corrected for non-nominal coupler loading by the lumped K-matrix ratio."""
    c = d.caps
    eps_eff, z0 = d.cpw["eps_eff"], d.cpw["Z0"]
    f0 = 299792458.0 / math.sqrt(eps_eff) / (4 * d.resonator_length_um * 1e-6)  # bare lambda/4 (analytic)
    w0 = 2 * math.pi * f0
    c_r = math.pi / (4 * w0 * z0)  # lumped-equivalent capacitance of a lambda/4 line at its open end
    l_r = 1 / (w0**2 * c_r)
    K = _kmatrix(c, c_r, d.junction_C_fF * 1e-15)
    ec = E**2 / 2 * K[0, 0] / H / 1e9
    ej = ej_from_lj(d.LJ_nH * 1e-9)
    fr_lumped = 1 / (2 * math.pi * math.sqrt(l_r / K[2, 2]))  # lumped estimate (analytic + FEM caps)
    K_nom = _kmatrix(_CAP_CACHE[394.0] if _CAP_CACHE else coupon_caps(394.0), c_r)
    fr = resonator_f_circuit(d.resonator_length_um) * math.sqrt(K[2, 2] / K_nom[2, 2])
    qr_zpf = math.sqrt(HBAR * 2 * math.pi * fr / (2 * K[2, 2]))
    g_n = K[0, 2] * 2 * E * qr_zpf / H / 1e9  # GHz per unit n * (a + a^dag)
    n_zpf = (ej / (8 * ec)) ** 0.25 / math.sqrt(2)
    return {"EC_GHz": ec, "EJ_GHz": ej, "C_sigma_fF": 1 / K[0, 0] * 1e15, "f_r_bare_GHz": f0 / 1e9,
            "f_r_loaded_GHz": fr / 1e9, "f_r_lumped_GHz": fr_lumped / 1e9, "C_r_fF": c_r * 1e15, "g_n_GHz": g_n,
            "g_lin_MHz": abs(g_n) * n_zpf * 1e3, "beta": K[0, 2] / math.sqrt(K[0, 0] * K[2, 2])}


# ------------------------------------------------------------------ Hamiltonian
def hamiltonian(d: Design, ncut=31, n_osc=8) -> dict:
    import scqubits as scq
    cp = circuit_params(d)
    tmon = scq.Transmon(EJ=cp["EJ_GHz"], EC=cp["EC_GHz"], ng=0.0, ncut=ncut, truncated_dim=5)
    osc = scq.Oscillator(E_osc=cp["f_r_loaded_GHz"], truncated_dim=n_osc)
    hs = scq.HilbertSpace([tmon, osc])
    hs.add_interaction(g_strength=cp["g_n_GHz"], op1=tmon.n_operator, op2=osc.creation_operator, add_hc=True)
    hs.generate_lookup()
    e = lambda q, r: hs.energy_by_bare_index((q, r)) - hs.energy_by_bare_index((0, 0))
    f01, f12 = e(1, 0), e(2, 0) - e(1, 0)
    fr0, fr1 = e(0, 1), e(1, 1) - e(1, 0)
    chi = fr1 - fr0  # = 2 chi in the chi a^dag a sigma_z convention
    from qpdk.models.perturbation import dispersive_shift
    fq_b, a_b = transmon_levels(cp["EJ_GHz"], cp["EC_GHz"])
    chi_pt = float(dispersive_shift(fq_b, cp["f_r_loaded_GHz"], a_b, cp["g_lin_MHz"] / 1e3))
    return {**cp, "f01_GHz": f01, "alpha_MHz": (f12 - f01) * 1e3, "f_r_dressed_GHz": fr0,
            "chi_full_MHz": chi * 1e3, "chi_pert_MHz": chi_pt * 1e3, "f01_bare_GHz": fq_b,
            "alpha_bare_MHz": a_b * 1e3}


# ------------------------------------------------------------------ design (inverse problem)
def design_for(intent: dict, cpw=None, tune_coupler=True, passes=2) -> Design:
    """Knobs: LJ (f01), resonator length (f_r), coupling-plate length (g). Pads fixed at qpdk nominal."""
    cpw = cpw or cpw_analytic()
    d = Design(resonator_length_um=4200.0, LJ_nH=10.0, caps=coupon_caps(394.0), cpw=cpw)
    for _ in range(passes):
        _tune_lj_len(d, intent)
        if tune_coupler:
            def g_err(L):
                d.plate_len_um, d.caps = L, coupon_caps(L)
                return circuit_params(d)["g_lin_MHz"] - intent["g_MHz"]
            d.plate_len_um = brentq(g_err, 20.0, 394.0, xtol=0.05)
            d.caps = coupon_caps(d.plate_len_um)
    _tune_lj_len(d, intent)
    return d


def _tune_lj_len(d: Design, intent: dict) -> None:
    ec = circuit_params(d)["EC_GHz"]
    ej = brentq(lambda ej: transmon_levels(ej, ec)[0] - intent["f01_GHz"], 2 * ec, 400 * ec)
    d.LJ_nH = lj_from_ej(ej) * 1e9
    def fr_err(L):
        d.resonator_length_um = L
        return hamiltonian(d)["f_r_dressed_GHz"] - intent["resonator_GHz"]
    d.resonator_length_um = brentq(fr_err, 2500, 6500, xtol=0.01)
    # one refinement of LJ against the dressed (Lamb-shifted) qubit frequency
    df = hamiltonian(d)["f01_GHz"] - intent["f01_GHz"]
    ej = brentq(lambda ej: transmon_levels(ej, ec)[0] - (intent["f01_GHz"] - df), 2 * ec, 400 * ec)
    d.LJ_nH = lj_from_ej(ej) * 1e9


# ------------------------------------------------------------------ check
def check(intent: dict, design: Design, tol=TOL) -> dict:
    hm = hamiltonian(design)
    rows = {
        "f01_MHz": ((hm["f01_GHz"] - intent["f01_GHz"]) * 1e3, tol["f01_MHz"]),
        "anharmonicity_MHz": (hm["alpha_MHz"] - intent["anharmonicity_MHz"], tol["anharmonicity_MHz"]),
        "resonator_MHz": ((hm["f_r_dressed_GHz"] - intent["resonator_GHz"]) * 1e3, tol["resonator_MHz"]),
        "g_frac": (hm["g_lin_MHz"] / intent["g_MHz"] - 1, tol["g_frac"]),
    }
    items = {k: {"error": float(e), "tol": t, "pass": bool(abs(e) <= t)} for k, (e, t) in rows.items()}
    ok = all(v["pass"] for v in items.values())
    certified = ok and design.caps.get("provenance") == "fem-lookup"
    return {"pass": ok, "certified": certified, "cap_provenance": design.caps.get("provenance"),
            "items": items, "achieved": hm}


# ------------------------------------------------------------------ 2. layout
def layout(design: Design, gds_path: str, png_path: str | None = None) -> dict:
    t0 = time.perf_counter()
    from qpdk import PDK
    PDK.activate()
    import qpdk.cells as cells
    from functools import partial
    from qpdk.cells.capacitor import plate_capacitor_single
    comp = cells.transmon_with_resonator_and_probeline(
        resonator_length=design.resonator_length_um, resonator_open_end=False,
        coupler=partial(plate_capacitor_single, width=20, length=design.plate_len_um))
    comp.write_gds(gds_path)
    if png_path:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        comp.plot(); plt.savefig(png_path, dpi=150); plt.close("all")
    return {"cell": comp.name, "w_um": comp.size_info.width, "h_um": comp.size_info.height,
            "gds": gds_path, "png": png_path, "wall_s": time.perf_counter() - t0}


def sparam_resonance(design: Design, f_lo=4.0e9, f_hi=9.0e9, n=100001) -> dict:
    """Linear-circuit cross-check: |S21| minimum of qpdk's SAX readout-assembly model."""
    from qpdk import PDK
    PDK.activate()
    from qpdk.models.readout_assembly import transmon_with_resonator_and_probeline as model
    f = np.linspace(f_lo, f_hi, n)
    s = model(f=f, resonator_length=design.resonator_length_um, qubit_inductance=design.LJ_nH * 1e-9,
              resonator_open_end=False)
    s21 = np.abs(np.asarray(s[("coupling_o1", "coupling_o2")]))
    dips = [i for i in range(1, n - 1) if s21[i] < s21[i - 1] and s21[i] < s21[i + 1] and s21[i] < 0.999]
    return {"dips_GHz_dB": [(float(f[i] / 1e9), float(20 * np.log10(s21[i]))) for i in dips],
            "note": "linear circuit, nominal 394 um plate only, LJ as designed", "provenance": "circuit"}


def as_dict(d: Design) -> dict:
    return asdict(d)
