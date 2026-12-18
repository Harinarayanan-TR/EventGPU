"""Test offline interpolation of the asymptotic sky transfer on a known path.
Never use predicted directions in the science or production renderer."""
from observer import Journey,ROOT,np
from backend import pixel,Guard
import time,csv
j=Journey()
guard=Guard()
def measure(t):
    p=j.params(t,190,100,'film')
    return np.array([pixel(p,x,y) for y in range(2,100,5) for x in range(2,190,5)])
def clean(a):
    return (a[:,4]==1)&(a[:,11]==0)&(a[:,0]>0)
def unit(x):return x/np.linalg.norm(x,axis=1,keepdims=True)
def report(g):
    out=[]
    for t in [5,18,30,44,55,60,70,82,j.cross,92,106,109,112,115,118]:
        guard.poll()
        b=measure(t)
        then=time.perf_counter()
        a,c=measure(t-g),measure(t+g)
        dt=time.perf_counter()-then
        # A modest displacement gate rejects the most violently lensed pixels.
        keep=clean(a)&clean(c)&(np.linalg.norm(a[:,8:11]-c[:,8:11],axis=1)<.06)
        good=keep&clean(b)
        pred=unit(a[good,8:11]+c[good,8:11])
        error=2*np.arcsin(.5*np.linalg.norm(b[good,8:11]-pred,axis=1))
        ge=np.abs(2*b[good,0]/(a[good,0]+c[good,0])-1)
        out.append(error)
        writer.writerow([t,g,len(b),keep.sum(),(keep&~good).sum(),dt,*(np.percentile(error,[50,95,100]) if len(error) else (None,)*3),np.max(ge,initial=0.)])
        summary.append((len(b),keep.sum(),(keep&~good).sum(),dt))
        time.sleep(.12)
    return np.concatenate(out)
with (ROOT/'evidence/descent/reuse.csv').open('w')as f:
    writer=csv.writer(f)
    writer.writerow(['edit_s','half_span_s','rays','candidate','fate_or_gas_miss','pair_s','p50_rad','p95_rad','max_rad','max_rel_shift'])
    for gap in [1/30,.2,.5]:
        summary=[]
        e=report(gap)
        total,hit,bad,cost=np.sum(summary,axis=0)
        print('half-gap',gap,'eligible',int(hit),'of',int(total),'wrong sky',int(bad),'pair trace s',round(cost,4),'errors rad',np.percentile(e,[50,95,99,100]),'over 1e-4',sum(e>1e-4),flush=True)
