"""Repeatable A/B tests on full master samples. Requires an idle producer."""
from core import *
from speed import FastMaster
import fcntl
def execute(scene,d,shape,i,rows):
    t=i/30
    d.guard.memory(4096*2160)
    t0=time.monotonic()
    d.guard.poll()
    if rows:
        fast=FastMaster(d,shape,rows)
    else:
        if not d.lib.er_config(shape,65536):raise RuntimeError('baseline config')
    stage=time.monotonic()
    before=d.guard.th
    for k,(dx,dy) in enumerate([(.125,.375),(.375,.875),(.625,.125),(.875,.625)]):
        u=max(0.,t+.58*((k+.5)/4-.5)/30)
        p=scene.params(u,4096,2160,'master',dx,dy,False)
        if rows:fast.add(p,k+1)
        else:
            a=d.image(p,'gpu')
            if not k:im=a
            else:im+=(a-im)/(k+1)
            del a
    finish=time.monotonic()
    bgr=fast.grade(scene,t) if rows else grade(im,scene,t,False,16)
    elapsed=time.monotonic()-t0
    checksum=hashlib.sha256(memoryview(bgr)).hexdigest()
    print(f'frame={i} rows={rows or 16} fast={bool(rows)} total={elapsed:.3f} trace+sum={finish-stage:.3f} grade={t0+elapsed-finish:.3f} delta_throttle={d.guard.th-before} temp={d.guard.temp()} sha={checksum}',flush=True)
    return bgr,checksum

def main():
    lock=(OUT/'queue/producer.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    folder=OUT/'queue/four'
    shape=json.loads((folder/'manifest.json').read_bytes())['shape']
    scene=Scene();d=Bridge(shape=shape)
    print('Config',shape,'library',digest(BUILD/'speed/filter.so'),flush=True)
    ref={}
    for arg in sys.argv[1:]:
        i,rows=map(int,arg.split(','))
        a,sha=execute(scene,d,shape,i,rows)
        meta=folder/'work'/f'{i:06}.json'
        if meta.exists():assert sha==json.loads(meta.read_text())['sha'], 'saved frame mismatch'
        elif (tag:=folder/f'{i//30*30:06}.json').exists():assert sha==json.loads(tag.read_text())['frames'][i%30]['sha']
        if i in ref:assert ref[i]==sha,'full frame mismatch'
        ref[i]=sha
        del a
    print('PASS',ref)
if __name__=='__main__':main()
