"""Reproducible CPU/GL translation, numerical agreement and scheduling study."""
from core import *
import subprocess,statistics
def thermal():
    shader=(BUILD/'thermal.glsl').read_bytes()+b"""
layout(binding=3) uniform sampler2D tableA;
vec3 pixel(int x,int y){
    float t=1000.0+float((y*256+x)%20000);
    if(p[2]<0.5)return eventSpectrum(t,1.0);
    return textureLod(tableA,vec2(((t-500.)*(4096./47500.)+0.5)/4097.,0.5),0.).rgb;
}
"""
    d=Bridge(defines='',shader=shader)
    print('GL cold init including field upload ms',d.compile*1000)
    d.probe(Scene().params(30,8,8),0,0)
    data=np.loadtxt(SRC/'CIE_xyz_1931_2deg.csv',delimiter=',')[20:421:10]
    w=data[:,0]
    q=(550/w)**5
    beta=14387768.77/w
    weight=np.column_stack((beta,data[:,1:]*(q/np.sum(data[:,2]*q/np.expm1(beta/6000)))[:,None]))
    n=32768
    for m,label in enumerate(['direct expm1','raw AOT','optimized AOT','table CPU','Mesa GLSL','table GL']):
        a=np.empty((n,3))
        p=np.array([256,128,m-4]+[0.]*21)
        samples=[]
        for _ in range(8):
            t=time.perf_counter_ns()
            if m<4:d.lib.bench4(m,n,ptr(weight),ptr(a))
            else:a=d.image(p).reshape(-1,3)
            samples.append((time.perf_counter_ns()-t)/n)
        if m==0:ref=a.copy()
        err=np.abs(np.log1p(a)-np.log1p(ref))
        print(label,'ns/RGB warmed median',round(statistics.median(samples[1:]),2),'log1p max',err.max(),'Ychannel checksum',a[:,1].sum())
        assert err.max()<.0001
def trial(mode,shape,pose):
    j=Scene()
    d=Bridge(cpu=mode=='cpu',shape=int(shape),defines='#define POSE_BASIS' if int(pose) else '')
    images=[];ms=[]
    for k in range(4):
        for t in [30,81,165,221]:
            p=j.params(t,228,120)
            start=time.perf_counter()
            a=d.image(p,mode)
            if k:ms.append((time.perf_counter()-start)*1000)
            else:images.append(np.log1p(a))
    out=np.vstack(images)
    file=BUILD/'bench.npy'
    if mode=='cpu':np.save(file,out)
    err=np.abs(out-np.load(file))
    print(json.dumps(dict(backend=mode,shape=int(shape),basis=int(pose),init_ms=d.compile*1000,median_ms=float(np.median(ms)),mean_ms=float(np.mean(ms)),p95_ms=float(np.percentile(ms,95)),rms=float(np.sqrt((err**2).mean())),peakerror=float(err.max()),peakC=d.guard.peak,throttle=d.guard.th-d.guard.initial)))
def tune():
    results=[]
    for mode,shape,pose in [('cpu',2,0),('gpu',2,0),*[('gpu',i,1) for i in (3,1,0,2)],('split',2,1)]:
        obs=json.loads(subprocess.check_output([sys.executable,__file__,mode,str(shape),str(pose)]))
        print(obs,flush=True);results.append(obs)
    best=min([r for r in results if r['backend']=='gpu' and r['basis'] and r['rms']<.025 and r['throttle']==0],key=lambda r:r['mean_ms'])
    dest=OUT/'tuning.json'
    data=dict(cpu=next(l.split(':')[1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name')),shader=hashlib.sha256(kernel()).hexdigest(),library=(BUILD/'library').read_text(),trials=results,shape=best['shape'])
    tmp=dest.with_suffix('.tmp');tmp.write_text(json.dumps(data,indent=1));tmp.replace(dest)
    from frontier import retain
    retain(data)
    print('selected',best)
if __name__=='__main__':
    if len(sys.argv)==4:trial(*sys.argv[1:])
    elif 'thermal' in sys.argv:thermal()
    else:tune()
