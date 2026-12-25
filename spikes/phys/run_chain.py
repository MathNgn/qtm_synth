"""End-to-end driver: writes out/report.json, out/transmon_readout.gds, out/transmon_readout.png."""
import json, time
from phys_spike import chain
from phys_spike.cpw_fem import cpw_fem

INTENT = {"device": "transmon_readout", "f01_GHz": 5.0, "anharmonicity_MHz": -250, "resonator_GHz": 7.0, "g_MHz": 80}
T = {}; R = {"intent": INTENT}
t = time.perf_counter(); R["targets"] = chain.solve_targets(INTENT); T["1_scqubits_targets"] = time.perf_counter() - t
t = time.perf_counter(); caps = chain.coupon_caps(394.0); T["3a_fem_lookup"] = time.perf_counter() - t
R["caps_fF"] = {k: (v * 1e15 if isinstance(v, float) and k.startswith("c_") else v) for k, v in caps.items()}
t = time.perf_counter(); cpw = chain.cpw_analytic(); T["3b_cpw_analytic"] = time.perf_counter() - t
R["cpw_analytic"] = cpw
t = time.perf_counter(); R["cpw_fem_local"] = cpw_fem(w=cpw["w_um"], s=cpw["s_um"], h_sub=cpw["h_um"], eps_r=cpw["eps_r"]); T["3c_cpw_fem_local"] = time.perf_counter() - t
t = time.perf_counter(); dn = chain.design_for(INTENT, cpw, tune_coupler=False); T["design_nominal"] = time.perf_counter() - t
R["design_nominal"] = {"resonator_length_um": dn.resonator_length_um, "LJ_nH": dn.LJ_nH, "plate_len_um": dn.plate_len_um}
R["check_nominal"] = chain.check(INTENT, dn)
t = time.perf_counter(); d = chain.design_for(INTENT, cpw); T["design_tuned"] = time.perf_counter() - t
R["design"] = {"resonator_length_um": d.resonator_length_um, "LJ_nH": d.LJ_nH, "plate_len_um": d.plate_len_um, "geometry": d.geometry}
t = time.perf_counter(); R["check"] = chain.check(INTENT, d); T["4_hamiltonian_check"] = time.perf_counter() - t
t = time.perf_counter(); R["layout"] = chain.layout(d, "out/transmon_readout.gds", "out/transmon_readout.png"); T["2_layout"] = time.perf_counter() - t
t = time.perf_counter(); R["sparam"] = chain.sparam_resonance(d); T["3d_sax_sparam"] = time.perf_counter() - t
R["sparam_nominal"] = chain.sparam_resonance(dn)
R["eps_eff_sensitivity"] = {"f_r_shift_if_fem_zero_thickness_eps_MHz": 7000 * ((cpw["eps_eff"] / R["cpw_fem_local"]["eps_eff"]) ** 0.5 - 1)}
# what geometry *would* be needed: required C_sigma vs achieved
R["required_vs_achieved"] = {"C_sigma_req_fF": R["targets"]["C_sigma_fF"], "C_sigma_ach_fF": R["check"]["achieved"]["C_sigma_fF"],
                             "LJ_req_nH": R["targets"]["LJ_nH"], "LJ_design_nH": d.LJ_nH}
R["wall_s"] = T
json.dump(R, open("out/report.json", "w"), indent=1, default=float)
print(json.dumps(R, indent=1, default=float))
