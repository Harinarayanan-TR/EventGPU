"""Offline Pareto selection over bounded, comparable trials. No background worker."""
import json
import math
from pathlib import Path

from .isa import require


def candidates():
    return ('reference','cpu')


def record(path, experiment, backend, *, exact, ns, max_error, peak_bytes, energy_uj, temp_c):
    """Use a different experiment ID for each host, build, precision and fixture."""
    require(type(experiment) is str and 1<=len(experiment)<=128,'missing trial identity')
    require(backend in candidates() and type(exact) is bool,'unknown candidate')
    metrics = [ns,max_error,peak_bytes,energy_uj,temp_c]
    require(all(type(x) in (float,int) and 0<=x<=1e18 and math.isfinite(x) for x in metrics)
            and ns>0 and peak_bytes>0 and energy_uj>0 and 0<temp_c<200,'invalid measurement')
    row = dict(experiment=experiment,backend=backend,exact=exact,cost=metrics)
    with Path(path).open('a',encoding='utf8') as f:
        print(json.dumps(row,allow_nan=False),file=f)


def frontier(path, experiment, *, max_error=0.0, max_temp=78):
    """Read a trusted, single-writer local trial log. No execution of saved data."""
    require(0<=max_error<=1e18 and 0<max_temp<200,'invalid limits')
    rows = []
    with Path(path).open('rb') as f:
        for idx in range(257):
            line = f.readline(1025)
            if not line:
                break
            require(len(line)<=1024 and idx<256,'rotate trial log')
            r = json.loads(line)
            if r['experiment']!=experiment:
                continue
            _,err,_,_,temp = r['cost']
            if r['exact'] and err<=max_error and temp<max_temp:
                rows.append(r)
    def dominates(a,b):
        return all(x<=y for x,y in zip(a,b)) and a!=b
    return [r for r in rows if not any(dominates(q['cost'],r['cost']) for q in rows)]
