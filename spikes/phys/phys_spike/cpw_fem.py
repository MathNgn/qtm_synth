"""2D electrostatic FEM of a CPW cross-section (gmsh mesh + scikit-fem P2 Laplace).

Zero-thickness conductors on the substrate surface y=0, substrate below (no backside metal),
air above. Returns capacitance per length C' (with dielectric) and C'_0 (vacuum), from which
eps_eff = C'/C'_0 and Z0 = 1/(c0 * sqrt(C' C'_0)).
"""
from __future__ import annotations

import time

import numpy as np

EPS0 = 8.8541878128e-12
C0 = 299792458.0


def _mesh(w, s, h_sub, half_width, h_air, lc_fine, lc_coarse):
    import gmsh
    gmsh.initialize()
    gmsh.option.setNumber("General.Terminal", 0)
    gmsh.model.add("cpw")
    occ = gmsh.model.occ
    sub = occ.addRectangle(-half_width, -h_sub, 0, 2 * half_width, h_sub)
    air = occ.addRectangle(-half_width, 0, 0, 2 * half_width, h_air)
    xs = [-half_width, -w / 2 - s, -w / 2, w / 2, w / 2 + s, half_width]
    pts = [occ.addPoint(x, 0, 0) for x in xs]
    segs = [occ.addLine(pts[i], pts[i + 1]) for i in range(5)]
    occ.fragment([(2, sub), (2, air)], [(1, l) for l in segs])
    occ.synchronize()
    # classify surfaces / interface lines by position
    surf = {}
    for _, tag in gmsh.model.getEntities(2):
        y = gmsh.model.occ.getCenterOfMass(2, tag)[1]
        surf["sub" if y < 0 else "air"] = tag
    center, ground = [], []
    for _, tag in gmsh.model.getEntities(1):
        x0, y0, _ = gmsh.model.occ.getCenterOfMass(1, tag)
        bb = gmsh.model.getBoundingBox(1, tag)
        if abs(y0) < 1e-6 and abs(bb[4] - bb[1]) < 1e-3 and abs(x0) < half_width * 0.999:  # on y=0
            if abs(x0) < w / 2:
                center.append(tag)
            elif abs(x0) > w / 2 + s:
                ground.append(tag)
    gmsh.model.addPhysicalGroup(2, [surf["sub"]], 1)
    gmsh.model.addPhysicalGroup(2, [surf["air"]], 2)
    gmsh.model.addPhysicalGroup(1, center, 10)
    gmsh.model.addPhysicalGroup(1, ground, 11)
    # refinement near the four conductor edges
    f = gmsh.model.mesh.field
    d = f.add("Distance"); f.setNumbers(d, "PointsList", pts[1:5])
    t = f.add("Threshold"); f.setNumber(t, "InField", d)
    f.setNumber(t, "SizeMin", lc_fine); f.setNumber(t, "SizeMax", lc_coarse)
    f.setNumber(t, "DistMin", 0.5); f.setNumber(t, "DistMax", 0.4 * half_width)
    f.setAsBackgroundMesh(t)
    gmsh.option.setNumber("Mesh.MeshSizeExtendFromBoundary", 0)
    gmsh.model.mesh.generate(2)
    node_tags, coords, _ = gmsh.model.mesh.getNodes()
    xy = coords.reshape(-1, 3)[:, :2]
    index = {t: i for i, t in enumerate(node_tags)}
    tris, mat = [], []
    for phys, label in ((1, 1), (2, 0)):
        for ent in gmsh.model.getEntitiesForPhysicalGroup(2, phys):
            _, _, en = gmsh.model.mesh.getElements(2, ent)
            tri = np.array([index[n] for n in en[0]]).reshape(-1, 3)
            tris.append(tri); mat.append(np.full(len(tri), label))
    bnodes = {}
    for phys in (10, 11):
        ns = set()
        for ent in gmsh.model.getEntitiesForPhysicalGroup(1, phys):
            _, _, en = gmsh.model.mesh.getElements(1, ent)
            ns.update(index[n] for n in en[0])
        bnodes[phys] = np.array(sorted(ns))
    gmsh.finalize()
    return xy, np.vstack(tris), np.concatenate(mat), bnodes


def cpw_fem(w=10.0, s=6.0, h_sub=500.0, eps_r=11.45, half_width=1500.0, h_air=1500.0,
            lc_fine=0.25, lc_coarse=60.0) -> dict:
    """All lengths in um. Outer boundary: Dirichlet 0 at top and sides (shield far away)."""
    from skfem import Basis, BilinearForm, ElementTriP2, MeshTri, condense, solve
    from skfem.helpers import dot, grad
    t0 = time.perf_counter()
    xy, tri, is_sub, bn = _mesh(w, s, h_sub, half_width, h_air, lc_fine, lc_coarse)
    used = np.unique(tri)
    remap = -np.ones(len(xy), int); remap[used] = np.arange(len(used))
    mesh = MeshTri(xy[used].T * 1e-6, remap[tri].T)
    t_mesh = time.perf_counter() - t0
    center_v = set(remap[bn[10]].tolist()); ground_v = set(remap[bn[11]].tolist())
    eps_elem_sub = is_sub.astype(float)
    out = {"nodes": mesh.p.shape[1], "elements": mesh.t.shape[1], "mesh_s": t_mesh}
    basis = Basis(mesh, ElementTriP2())
    # boundary dofs: outer box (top/sides) and the conductors
    outer = basis.get_dofs(lambda x: (np.abs(x[0]) > half_width * 1e-6 * 0.999999) | (x[1] > h_air * 1e-6 * 0.999999))
    # conductor dofs: vertex dofs at conductor nodes + edge dofs whose both ends are on that conductor
    def cond_dofs(vset):
        vd = [basis.nodal_dofs[0, v] for v in vset]
        ed = [basis.facet_dofs[0, f] for f in range(mesh.facets.shape[1])
              if mesh.facets[0, f] in vset and mesh.facets[1, f] in vset]
        return np.array(vd + ed, dtype=int)
    dc, dg = cond_dofs(center_v), cond_dofs(ground_v)
    for label, er in (("C_diel", eps_r), ("C_vac", 1.0)):
        eps = np.where(eps_elem_sub > 0, er, 1.0)
        epsq = basis.interpolate(basis.zeros()).value * 0 + eps[:, None]  # per-element constant
        @BilinearForm
        def a(u, v, wv):
            return wv["eps"] * dot(grad(u), grad(v))
        A = a.assemble(basis, eps=epsq)
        x = basis.zeros(); x[dc] = 1.0
        D = np.unique(np.concatenate([outer.flatten(), dc, dg]))
        x = solve(*condense(A, x=x, D=D))
        out[label] = float(EPS0 * x @ (A @ x))  # C' = eps0 * int eps |grad phi|^2  (V=1)
    out["eps_eff"] = out["C_diel"] / out["C_vac"]
    out["Z0"] = 1.0 / (C0 * np.sqrt(out["C_diel"] * out["C_vac"]))
    out["wall_s"] = time.perf_counter() - t0
    return out


if __name__ == "__main__":
    print(cpw_fem())
