"""Retain nondominated candidates with independent error and speed objectives."""
from pathlib import Path
import json,hashlib
root=Path(__file__).resolve().parents[1]
def retain(results):
    keys=['mean_ms','p95_ms','rms','peakerror','peakC','throttle']
    def dominates(x,y):
        return all(x[k]<=y[k] for k in keys) and any(x[k]<y[k] for k in keys)
    best=[row for row in results['trials'] if not any(dominates(other,row)for other in results['trials'])]
    obj=dict(objectives=keys,pareto=best,**results)
    text=json.dumps(obj,indent=2)
    folder=root/'evidence/v4/frontier'
    folder.mkdir(exist_ok=True)
    (folder/(hashlib.sha256(text.encode()).hexdigest()[:16]+'.json')).write_text(text)
    print('Pareto candidates (backend, shape, basis)',[(row['backend'],row['shape'],row['basis']) for row in best])
if __name__=='__main__':retain(json.loads((root/'renders/singularity/tuning.json').read_text()))
