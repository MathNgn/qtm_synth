import time,json
from shor_spike.shor import *
t0=time.time(); qc=build({"algorithm":"shor","N":21,"a":2}); print("build",time.time()-t0, qc.num_qubits, qc.metadata["counting"], flush=True)
ref=reference(qc); print(metrics(ref), flush=True)
t0=time.time(); low=lower(qc,"line",3); print("lower",time.time()-t0, {k:v for k,v in metrics(low).items()}, flush=True)
t0=time.time(); print(postprocess(simulate(low,2048),qc), time.time()-t0, flush=True)
t0=time.time(); print(verify(qc,low,timeout=300), time.time()-t0, flush=True)
