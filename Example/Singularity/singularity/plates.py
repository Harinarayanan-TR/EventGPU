"""Direct native 16-bit stills. One complete ray grid per sample, bounded memory."""
from core import *
import argparse,fcntl,subprocess
from produce import battery, save
def render(t,tag,w,h,count,mode):
    dest=OUT/'plates'
    dest.mkdir(exist_ok=True)
    file=dest/(tag+'.png')
    stamp=file.with_suffix('.json')
    key=dict(t=t,w=w,h=h,spp=count,mode=mode,shape=shape,library=(BUILD/'library').read_text(),scene=digest(SRC/'edition.json'),grade=digest(SRC/'core.py'),shader=hashlib.sha256(kernel()).hexdigest())
    if stamp.exists() and file.exists():
        meta=json.loads(stamp.read_bytes())
        if meta['configuration']==key and digest(file)==meta['sha']:return
        raise RuntimeError('Existing plate changed. Choose a new name.')
    def ready():
        while True:
            state,q=battery()
            if state=='Discharging' and q<=26:raise SystemExit('waiting for AC')
            try:
                # The output is accumulated in strips. Only grade() needs a full-size temporary.
                return d.guard.memory(w*h)
            except RuntimeError:
                print('waiting for memory or disk',flush=True);time.sleep(15)
    free=ready()
    print('start',tag,t,w,h,mode,count,'available MiB',free,flush=True)
    start=time.monotonic()
    poses=[(.25,.63),(.75,.37)] if count==2 else [(.125,.375),(.375,.875),(.625,.125),(.875,.625)]
    assert len(poses)==count
    im=None
    for k,(dx,dy) in enumerate(poses):
        p=j.params(t,w,h,mode,dx,dy)
        a=d.image(p,budget=196608)
        if im is None:im=a
        else:
            for y in range(0,h,128):
                block=im[y:y+128]
                block+=(a[y:y+128]-block)/(k+1)
        del a
        print(tag,'sample',k+1,'elapsed',time.monotonic()-start,'peak',d.guard.peak,flush=True)
    if tag=='approach':
        # Scene-linear RGB in half precision with an unambiguous channel order.
        tmp=dest/'approach-linear.tmp'
        with tmp.open('wb')as f:
            for y in range(0,h,128):
                band=im[y:y+128].astype('<f2')
                if not np.isfinite(band).all():raise FloatingPointError()
                band.tofile(f)
        tmp.replace(dest/'approach-linear.f16')
    frame=grade(im,j,t,False,16)
    del im
    tmp=file.with_suffix('.part.png')
    assert cv2.imwrite(str(tmp),frame,[cv2.IMWRITE_PNG_COMPRESSION,0 if w>4096 else 1])
    a=cv2.imread(str(tmp),cv2.IMREAD_UNCHANGED)
    assert a.shape==(h,w,3) and a.dtype==np.uint16 and np.array_equal(a,frame)
    del a
    tmp.replace(file)
    preview=cv2.resize(frame,(1216,642),interpolation=cv2.INTER_AREA)
    assert cv2.imwrite(str(EVID/(tag+'.jpg')),(preview>>8).astype('B'),[cv2.IMWRITE_JPEG_QUALITY,96])
    meta=dict(configuration=key,sha=digest(file),bytes=file.stat().st_size,seconds=time.monotonic()-start,peak=d.guard.peak,rssMiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,throttle=d.guard.th-d.guard.initial)
    print(tag,meta,flush=True);save(stamp,meta)
chapters=[(15,'silence'),(43,'approach'),(87,'abyss'),(128,'last-view'),(165.20372214089602,'crossing'),(206,'beyond'),(228,'last-light')]
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('profile',choices=['chapters','wide','hero','test'])
    args=ap.parse_args()
    lock=(OUT/'plates.lock').open('w');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    shape=selected();j=Scene();d=Bridge(shape=shape)
    if args.profile=='chapters':
        for t,tag in chapters:render(t,tag,4096,2160,4 if tag=='approach' else 2,'master')
    if args.profile=='hero':render(48,'gargantua-8k',8192,4320,2,'fine')
    if args.profile=='wide':render(211,'interior-8k',8192,4320,2,'fine')
    if args.profile=='test':render(42,'test',1140,600,2,'fine')
