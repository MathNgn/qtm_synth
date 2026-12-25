import time
from shor_spike.shor import *
qc=build({"algorithm":"shor","N":21,"a":2})
for tg,o in (("line",1),("line",3)):
    low=lower(qc,tg,o); t0=time.time(); print(tg,o,metrics(low)["twoq"],metrics(low)["depth"],verify(qc,low,timeout=240),flush=True)
