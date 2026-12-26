OPENQASM 2.0;
include "qelib1.inc";
gate gate_MAJ q0,q1,q2 { cx q0,q1; cx q0,q2; ccx q2,q1,q0; }
gate gate_UMA q0,q1,q2 { ccx q2,q1,q0; cx q0,q2; cx q2,q1; }
qreg cin[1];
qreg a[5];
qreg b[5];
qreg cout[1];
creg result[6];
gate_MAJ a[0],b[0],cin[0];
gate_MAJ a[1],b[1],a[0];
gate_MAJ a[2],b[2],a[1];
gate_MAJ a[3],b[3],a[2];
gate_MAJ a[4],b[4],a[3];
cx a[4],cout[0];
gate_UMA a[4],b[4],a[3];
gate_UMA a[3],b[3],a[2];
gate_UMA a[2],b[2],a[1];
gate_UMA a[1],b[1],a[0];
gate_UMA a[0],b[0],cin[0];
barrier cin[0],a[0],a[1],a[2],a[3],a[4],b[0],b[1],b[2],b[3],b[4],cout[0];
measure b[0] -> result[0];
measure b[1] -> result[1];
measure b[2] -> result[2];
measure b[3] -> result[3];
measure b[4] -> result[4];
measure cout[0] -> result[5];
