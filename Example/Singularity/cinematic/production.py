"""Resumable EventRay production. Run from the project directory."""
from observer import ROOT,Journey,np
from backend import Device,kernel,number
from pathlib import Path
import cv2,time,os,sys,json,hashlib,subprocess,shutil,resource,signal,argparse,zlib
cv2.setNumThreads(1)
parser=argparse.ArgumentParser()
parser.add_argument('version')
parser.add_argument('--height',type=int,default=160)
parser.add_argument('--fps',type=int,default=6)
parser.add_argument('--samples',type=int,default=1)
parser.add_argument('--mode',choices=['draft','film','fine','master'],default='draft')
parser.add_argument('--config',type=Path,default=ROOT/'cinematic/last-light.json')
parser.add_argument('--keys',type=float,nargs='+')
parser.add_argument('--start',type=int,default=0)
parser.add_argument('--end',type=int,default=100000)
parser.add_argument('--science',action='store_true')
parser.add_argument('--motion-budget',action='store_true')
parser.add_argument('--linear',action='store_true')
parser.add_argument('--shutter',type=float,default=.48)
args=parser.parse_args()
assert args.version.replace('-','').isalnum()
folder=ROOT/'renders/descent'/args.version
folder.mkdir(parents=True,exist_ok=True)
j=Journey(args.config)
h=args.height;w={2020:3840,4042:7680}.get(h,round(h*1.90/2)*2)
fps=args.fps
assert 64<=h<=4320 and not h%2 and 1<=fps<=60 and 1<=args.samples<=128
assert 0<=args.shutter<=1
assert args.keys is None or all(0<=t<120 for t in args.keys)
timeline=args.keys if args.keys else np.arange(fps*120)/fps
meta={'title':j.cfg['title'],'width':w,'height':h,'frames':len(timeline),'fps':fps,'spp':args.samples,'quality':args.mode,'config':j.cfg,'times':args.keys,'shutter':args.shutter,'linear':args.linear,'science':args.science}
meta['motion_budget']=args.motion_budget
meta['hash']=hashlib.sha256(kernel()+b''.join(Path(__file__).with_name(k).read_bytes()for k in ('observer.py','production.py','kernel.cpp','backend.py'))).hexdigest()
manifest=folder/'manifest.json'
if manifest.exists():
    if json.loads(manifest.read_text())!=meta:sys.exit('Settings or renderer changed. Use a new version name.')
else:manifest.write_text(json.dumps(meta,indent=2))
def checksum(path):
    with path.open('rb')as f:
        v=0
        while block:=f.read(1048576):v=zlib.crc32(block,v)
        return v
def valid(i):
    tag=folder/f'{i:05}.crc'
    if not tag.exists():return False
    try:
        pending=json.loads(tag.read_text())
        return all(checksum(folder/f'{i:05}.{suffix}')==pending[suffix] for suffix in (['png','pfm']if args.linear else ['png']))
    except (KeyError,ValueError,OSError):return False
def commit(path,data):
    tmp=path.with_suffix(path.suffix+'.part')
    tmp.write_bytes(data)
    tmp.replace(path)
def stats():
    cpu=list(map(int,Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    gpu=0
    for f in Path('/proc/self/fdinfo').glob('*'):
        try:
            for line in f.read_text().splitlines():
                if line.startswith('drm-engine-render:'):gpu=max(gpu,int(line.split()[1]))
        except OSError:pass
    return (time.monotonic(),sum(cpu),cpu[3]+cpu[4],gpu)
def develop(img,t):
    if args.science:
        return cv2.cvtColor(np.uint8(255*np.sqrt(img/(1+img))),cv2.COLOR_RGB2BGR)
    img*=2**j.state(t)[-1]
    # Linear highlight diffusion on successively larger angular scales.
    cur=np.minimum(img,6.)
    levels=[]
    for _ in range(5):
        cur=cv2.pyrDown(cur)
        levels.append(cur)
    base=levels.pop()
    while levels:
        lo=levels.pop()
        base=cv2.addWeighted(lo,1.,cv2.resize(base,(lo.shape[1],lo.shape[0])),.84,0.)
    img+=.056*cv2.resize(base,(w,h))
    y=img*(2.51*img+.03)/(img*(2.43*img+.59)+.14)
    t0=min(1.,max(0.,(120.-t)/4.8))
    fade=t0*t0*(3.-2.*t0)
    return cv2.cvtColor(np.uint8(.5+255*fade*np.sqrt(np.minimum(y,1.))),cv2.COLOR_RGB2BGR)
def halton(n,base):
    u=0.;k=1.
    while n:
        n,r=divmod(n,base);k/=base;u+=r*k
    return u
def render(i,t):
    device.guard.memory(w*h*68)
    if shutil.disk_usage(folder).free<2**31+w*h*16:raise RuntimeError('Low disk')
    start=time.monotonic()
    img=None
    # Spend a second ray on fast pans, with subframe and pixel offsets
    # approaching zero smoothly at the ends of each interval.
    strength=max(0.,min(1.,max(min(t-53.,65.-t),min(t-107.,118.-t))))
    extra=args.motion_budget and strength>0. and args.samples==1
    count=2 if extra else args.samples
    for n in range(count):
        offset=args.shutter*((n+.5)/args.samples-.5)/fps
        dx,dy=(.5,.5) if args.samples==1 else (halton(n+1,2),halton(n+1,3))
        if extra:
            sign=2*n-1
            dx,dy=.5+sign*.23*strength,.5-sign*.18*strength
            offset=sign*args.shutter*.25*strength/fps
        stamp=min(120,max(0,t+offset))
        p=j.params(stamp,w,h,args.mode,dx,dy,args.science)
        frame=device.image(p)
        if img is None:img=frame
        else:img+=(frame-img)/(n+1.)
        del frame
    trace=time.monotonic()-start
    crcs={}
    if args.linear:
        path=folder/f'{i:05}.pfm'
        tmp=path.with_suffix('.pfm.part')
        with tmp.open('wb')as f:
            f.write(f'PF\n{w} {h}\n-1.0\n'.encode())
            for row in img[::-1]:f.write(row.tobytes())
        tmp.replace(path)
        crcs['pfm']=checksum(path)
    bgr=develop(img,t)
    ok,data=cv2.imencode('.png',bgr,[cv2.IMWRITE_PNG_COMPRESSION,1])
    if not ok:raise RuntimeError('PNG')
    path=folder/f'{i:05}.png'
    commit(path,data)
    crcs['png']=zlib.crc32(data)
    if checksum(path)!=crcs['png']:raise IOError('CRC')
    commit(folder/f'{i:05}.crc',json.dumps(crcs).encode())
    return trace,float(bgr.mean()),count
device=Device()
logpath=folder/'timing.csv'
if not logpath.exists():logpath.write_text('frame,edit_s,r_M,proper_M,trace_s,elapsed_s,mean_BGR,temp_C,throttle_increase,RSS_MiB,CPU_pct,GPU_pct,cooling_s,spp\n')
start=time.monotonic()
done=0
jobs=[i for i in range(args.start,min(len(timeline),args.end)) if not valid(i)]
print('Queue',args.version,w,h,'remaining',len(jobs),'of',len(timeline),flush=True)
with logpath.open('a',buffering=1) as log:
    for i in jobs:
        t=float(timeline[i])
        before=stats()
        cooldown=device.guard.cool_time
        th=device.guard.last
        for attempt in range(2):
            try:
                trace,mean,count=render(i,t)
                break
            except (RuntimeError,IOError)as exc:
                if attempt:raise
                print('retrying',i,exc,flush=True)
                time.sleep(2)
        after=stats()
        elapsed=after[0]-before[0]
        cpu=100*(1-(after[2]-before[2])/max(1,after[1]-before[1]))
        gpu=(after[3]-before[3])*1e-7/elapsed
        done+=1
        mem=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
        r,T=j.state(t)[:2]
        log.write(f'{i},{t:.7f},{r:.9f},{T:.9f},{trace:.6f},{elapsed:.6f},{mean:.4f},{device.guard.temp()},{max(0,device.guard.last-th)},{mem:.1f},{cpu:.2f},{gpu:.2f},{device.guard.cool_time-cooldown:.4f},{count}\n')
        if done<=3 or done%30==0 or done==len(jobs) or args.keys:
            dt=time.monotonic()-start
            print(f'frame {i} at {t:.2f}s r {r:.3f} M {elapsed:.3f}s mean {mean:.1f} temp {device.guard.temp()} C peak {device.guard.peak} C THR +{device.guard.last-device.guard.base} elapsed {dt:.1f} s ETA {(len(jobs)-done)*dt/done:.1f} s',flush=True)
print('Complete range',args.start,min(len(timeline),args.end))
