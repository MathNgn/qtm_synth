#!/bin/bash
set -u
v="${1:-.venv}"
for p in qiskit qiskit-aer mqt.qcec pytest pytket bqskit mqt.ddsim pyzx stim pymatching qualtran qrisp; do
  log="$v/$p.log"
  start=$(python -c 'import time;print(time.monotonic_ns())')
  "$v/bin/pip" install --prefer-binary --retries 1 "$p" >"$log" 2>&1
  result=$?
  end=$(python -c 'import time;print(time.monotonic_ns())')
  echo "$p status=$result ms=$(((end-start)/1000000))"
  if ((result)); then tail -9 "$log"; else "$v/bin/pip" show "$p" | sed -n '1,2p'; fi
done
"$v/bin/pip" check
