"""Optional checks: FEM mesh convergence, quantum-metal headless, SQuADDS lookup. Writes out/extras.json"""
import json, time
from phys_spike.cpw_fem import cpw_fem
R = {"fem_convergence": []}
for kw in ({"lc_fine": 0.25}, {"lc_fine": 0.1}, {"lc_fine": 0.1, "half_width": 3000, "h_air": 3000},
           {"lc_fine": 0.05, "half_width": 3000, "h_air": 3000}):
    r = cpw_fem(**kw); R["fem_convergence"].append({**kw, "nodes": r["nodes"], "eps_eff": r["eps_eff"], "Z0": float(r["Z0"]), "wall_s": r["wall_s"]})
t = time.perf_counter()
import qiskit_metal; from qiskit_metal import designs
from qiskit_metal.qlibrary.qubits.transmon_cross import TransmonCross
d = designs.DesignPlanar(); TransmonCross(d, "Q1"); d.rebuild()
R["qiskit_metal"] = {"version": qiskit_metal.__version__, "poly_rows": int(d.qgeometry.tables["poly"].shape[0]), "wall_s": time.perf_counter() - t}
t = time.perf_counter()
from squadds import SQuADDS_DB, Analyzer
db = SQuADDS_DB(); db.select_system(["qubit", "cavity_claw"]); db.select_qubit("TransmonCross")
db.select_cavity_claw("RouteMeander"); db.select_resonator_type("quarter"); df = db.create_system_df()
tgt = {"qubit_frequency_GHz": 5.0, "cavity_frequency_GHz": 7.0, "kappa_kHz": 120, "resonator_type": "quarter", "anharmonicity_MHz": -250, "g_MHz": 80}
row = Analyzer(db).find_closest(target_params=tgt, num_top=1, metric="Euclidean", display=False).iloc[0]
keep = ["qubit_frequency_GHz", "anharmonicity_MHz", "g_MHz", "cavity_frequency_GHz", "kappa_kHz", "EC", "EJ", "cross_to_ground", "cross_to_claw", "simulator_qubit", "simulator_cavity_claw", "group_qubit", "date_created_qubit"]
R["squadds"] = {"rows": int(df.shape[0]), "target": tgt, "closest": {k: (row[k] if isinstance(row[k], str) else float(row[k])) for k in keep},
                "cross_length": row["design_options_qubit"]["cross_length"], "cavity_total_length": row["design_options_cavity_claw"]["cpw_opts"]["total_length"],
                "wall_s": time.perf_counter() - t}
json.dump(R, open("out/extras.json", "w"), indent=1, default=str); print(json.dumps(R, indent=1, default=str))
