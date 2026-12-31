"""Certificates: a JSON record of what was checked, by which engine, with what verdict.

A certificate is evidence, not proof.  It says that a named checker, at a named
version and configuration, returned a positive verdict on two circuits whose
hashes are recorded.  It does not say the checker is correct, and it does not
say the design is the one you wanted; the reference check covers that part.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SCHEMA = "qtm_synth.certificate/0.1"
CERTIFIED = "CERTIFIED"
# Measured with MQT QCEC 3.12.1 defaults (trace and fidelity thresholds 1e-8): an extra
# RZ(3e-8) on one wire was rejected and an extra RZ(2e-8) was accepted.
TOLERANCE_NOTE = ("QCEC trace and fidelity thresholds of 1e-8; in tests an extra rotation of 3e-8 rad was "
                  "rejected and one of 2e-8 rad was accepted")
REJECTED = "REJECTED"


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def digest(obj: Any) -> str:
    return hashlib.sha256(canonical(obj).encode()).hexdigest()


def make_certificate(*, intent: dict[str, Any], reference: dict[str, Any], lowering: dict[str, Any],
                     simulation: dict[str, Any] | None, versions: dict[str, str],
                     files: dict[str, str] | None = None) -> dict[str, Any]:
    failures: list[str] = []
    if not reference.get("ok"):
        failures.append("reference check failed: the logical circuit does not match its classical reference")
    failures += list(lowering.get("failures", []))
    if not lowering.get("ok") and not lowering.get("failures"):
        failures.append("lowering did not complete")
    establishes = ["The logical circuit agrees with an independent classical reference computation "
                   "(reference_check), on the input the design specifies."]
    does_not = [
        "That the checker itself is free of bugs.",
        "That the intent is what the person meant.",
        "That the design beats a performance baseline. See quality_check separately.",
        "Anything about behaviour on real hardware; the simulation is noiseless.",
        "Equality of global phase: verdicts are up to one overall phase factor.",
        "Exact equality: the checker accepts differences below its numerical thresholds "
        f"({TOLERANCE_NOTE}).",
        "That the logical circuit is right as a full unitary: the reference check tests the design on its "
        "specified input, so a gate that does nothing on that input is not detected.",
        "That the measured answer is useful: the verdict covers the reference check and the lowering. "
        "The answer check on the simulated counts is recorded separately under answer_check.",
        "Tamper resistance: the hashes are integrity checksums and the certificate is not signed.",
    ]
    interp = (simulation or {}).get("interpretation")
    answer_check = ({"ran": True, "ok": bool(interp.get("ok")), "detail": interp.get("detail", "")}
                    if isinstance(interp, dict) else {"ran": False, "ok": None, "detail": "no answer check for this run"})
    if lowering.get("end_to_end", {}).get("mode") == "blocks":
        establishes += [
            "The circuit was cut into blocks; each block's lowering was reported equivalent to that block by the "
            "named checker, stage by stage, starting from the qubit placement where the previous block ended.",
            "The lowered circuit is the concatenation of the lowered blocks. Its equivalence to the logical circuit "
            "follows from the block verdicts by composition; that step is an argument, not a checker verdict.",
            "The whole logical and whole lowered circuit agree on a few random product-state inputs in simulation "
            "(evidence about the bookkeeping, not a proof).",
        ]
        does_not.insert(0, "A whole-circuit equivalence verdict: the checker never saw the whole circuit as one piece.")
    else:
        establishes += [
            "Each lowering stage output was reported equivalent to its input by the named checker.",
            "The final circuit was reported equivalent to the logical circuit by the named checker.",
        ]
    cert: dict[str, Any] = {
        "schema": SCHEMA,
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "verdict": CERTIFIED if not failures else REJECTED,
        "failures": failures,
        "intent": intent,
        "intent_sha256": digest(intent),
        "tool_versions": versions,
        "reference_check": reference,
        "lowering": lowering,
        "simulation": simulation,
        "quality_check": reference.get("quality_check", {
            "ran": False, "ok": None, "detail": "no performance comparison for this run"}),
        "answer_check": answer_check,
        "files": files or {},
        "what_this_establishes": establishes,
        "what_this_does_not_establish": does_not,
    }
    cert["certificate_sha256"] = digest(cert)
    return cert


def self_consistent(cert: dict[str, Any]) -> bool:
    body = {k: v for k, v in cert.items() if k != "certificate_sha256"}
    return cert.get("certificate_sha256") == digest(body)


def write(cert: dict[str, Any], path: str | Path) -> Path:
    p = Path(path)
    p.write_text(json.dumps(cert, indent=2, sort_keys=True, default=str) + "\n")
    return p
