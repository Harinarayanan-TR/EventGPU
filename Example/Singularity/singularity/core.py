"""EventBridge 4. CPU, GPU and fixed-pose kernels for the new rain trajectory."""
from pathlib import Path
import os,sys,time,json,ctypes as C,math,hashlib,shutil,resource
ROOT=Path(__file__).resolve().parents[1]
SRC=ROOT/'singularity'
BUILD=ROOT/'target/v4'
OUT=ROOT/'renders/singularity'
EVID=ROOT/'evidence/v4'
sys.path.insert(0,str(ROOT/'cinematic'))
from observer import Journey,np,PchipInterpolator,brentq
import cv2
cv2.setNumThreads(1)
def read(f,default=0):
    try:return int(Path(f).read_text())
    except (ValueError,OSError):return default
def digest(f):
    h=hashlib.sha256()
    with Path(f).open('rb')as io:
        while data:=io.read(1048576):h.update(data)
    return h.hexdigest()
class Scene(Journey):
    def __init__(self,file=SRC/'edition.json'):
        super().__init__()
        c=self.cfg=json.loads(file.read_bytes())
        if (c['spin'],c['outer'])!=(self.a,29.):raise ValueError('regenerate and validate field for this metric')
        self.lat=math.radians(c['latitude']);self.unit=c['mass_solar']*4.92549095e-6
        r=np.asarray(c['time_radius'],float);lens=np.asarray(c['lens'],float)
        assert r[0,0]==lens[0,0]==0 and r[-1,0]==lens[-1,0]==240
        assert np.all(np.diff(r[:,1])<0) and self.rminus+.4<r[-1,1]<self.rplus and abs(math.sin(self.lat))>c['thickness']
        self.r0=r[0,1];self.radius=PchipInterpolator(*r.T)
        self.lens=PchipInterpolator(lens[:,0],lens[:,1:],axis=0)
        self.cross=brentq(lambda t:self.radius(t)-self.rplus,0,240)
        self.times=np.arange(7201)/30
        self.track=np.asarray([self.state(t) for t in self.times])
        assert np.diff(self.track[:,0]).max()<0 and np.diff(self.track[:,1]).min()>0
    def state(self,t):
        i=round(t*30)
        if hasattr(self,'track') and abs(t-i/30)<1e-10:return self.track[i]
        return super().state(t)
    def params(self,t,w,h,mode='film',dx=.5,dy=.5,science=False):
        p=super().params(t,w,h,mode,dx,dy,science)
        p[23]=1;p[18]=1.03
        if mode=='film':p[14]=.084
        return p
def basis(p):
    yaw,el,roll=p[5],p[6],p[4]
    sy,cy=math.sin(yaw),math.cos(yaw)
    se,ce=math.sin(el),math.cos(el)
    cr,sr=math.cos(roll),math.sin(roll)
    f=np.array([-cy*ce,sy*ce,se]);side=np.array([sy,cy,0.]);up=np.array([cy*se,-sy*se,ce])
    return np.array([f,cr*side+sr*up,cr*up-sr*side],np.float32)
class Safety:
    def __init__(self):
        self.sensor=next((f.with_name('temp')for f in Path('/sys/class/thermal').glob('thermal_zone*/type') if f.read_text().strip()=='x86_pkg_temp'),Path('/nonexistent'))
        self.counter=Path('/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count')
        self.th=self.initial=read(self.counter)
        self.peak=0;self.wait=0;self.brake=0
    def temp(self):return int(read(self.sensor)/1000)
    def poll(self):
        t=self.temp();self.peak=max(t,self.peak)
        n=read(self.counter)
        delay=max(0,t-78)*.002+self.brake
        if t>=83 or n>self.th:
            a=time.monotonic()
            if n>self.th:
                self.brake=min(.024,self.brake+.004);time.sleep(2)
            while self.temp()>77:time.sleep(.18)
            self.wait+=time.monotonic()-a
        elif delay:
            time.sleep(delay);self.wait+=delay
        if t<76:self.brake*=.96
        self.th=n
    def memory(self,pixels=0):
        mem=int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])/1024
        pressure=float(Path('/proc/pressure/memory').read_text().split()[1].split('=')[1])
        request=850+pixels*74/2**20
        if request>4600 or mem<request+1050 or pressure>4:raise RuntimeError('Memory pressure, retain checkpoint and retry later')
        if shutil.disk_usage(OUT).free<2**32+pixels*20:raise RuntimeError('Disk reserve reached')
        return mem
def kernel(defines=''):
    return (defines+'\n#define pixel exteriorPixel\n'+(ROOT/'native/ray.glsl').read_text()+'\n#undef pixel\n'+(BUILD/'thermal.glsl').read_text()+(BUILD/'flight.glsl').read_text()+'\n#define pixel framePixel\n').encode()
ptr=lambda v:C.c_void_p(v.ctypes.data)
class Bridge:
    def __init__(self,cpu=False,shape=2,defines='#define POSE_BASIS',shader=None):
        t=time.monotonic()
        self.guard=Safety();self.guard.memory()
        self.lib=L=C.CDLL(str(BUILD/(BUILD/'library').read_text()))
        self.half=np.memmap(OUT/'field.f16',dtype='<f2',mode='r',shape=(289,128,384,4))
        self.lut=np.fromfile(BUILD/'planck.bin',dtype='<f4')
        assert self.lut.size==4097*3 and 0<=shape<=3
        self.cpu=cpu
        self.field=self.half.astype('f') if cpu else None
        if shader is None:shader=kernel(defines)
        self.pose='#define POSE_BASIS' in defines and not cpu
        self.loaded=time.monotonic()-t
        t=time.monotonic()
        if L.init4(None if cpu else shader,shape,ptr(self.field) if cpu else None,ptr(self.half),ptr(self.lut))!=1:raise RuntimeError('GL initialization failed')
        self.compile=time.monotonic()-t
    def probe(self,p,x,y):
        if self.field is None:
            self.field=self.half.astype('f')
            self.lib.init4(None,0,ptr(self.field),None,ptr(self.lut))
        out=np.empty(17)
        self.lib.probe4(ptr(p),x,y,ptr(out))
        return out
    def image(self,p,policy='gpu',budget=131072):
        assert p.dtype==np.float64 and p.shape==(24,) and p.flags.c_contiguous
        w,h=map(int,p[:2]);assert 0<w<=8192 and 0<h<=4320
        if self.cpu:policy='cpu'
        if self.pose:
            m=basis(p);self.lib.pose4(ptr(m))
        out=np.empty((h,w,3),'f')
        block=max(8,budget//w//8*8)
        end=h
        if policy!='gpu' and self.field is None:self.probe(p,0,0)
        if policy=='split':
            from concurrent.futures import ThreadPoolExecutor
            end=(h*15//16)//8*8
            pool=ThreadPoolExecutor(1)
            task=pool.submit(self.lib.trace4,ptr(p),ptr(out[end:]),end,h-end,2)
        for i in range(0,end,block):
            self.guard.poll()
            count=min(end-i,block)
            if policy=='cpu':self.lib.trace4(ptr(p),ptr(out[i:]),i,count,3)
            elif not self.lib.er_strip(ptr(p),ptr(out[i:]),i,count):raise RuntimeError('GL strip')
        if policy=='split':task.result();pool.shutdown()
        if not np.isfinite(out).all() or out.min()<0:raise FloatingPointError('HDR check')
        return out
def grade(a,scene,t,science=False,bits=8):
    h,w=a.shape[:2]
    if science:
        a/=1.+a
    else:
        a*=2.**scene.state(t)[-1]
        gl=cv2.pyrDown(np.minimum(a,6.))
        levels=[]
        for _ in range(4):levels.append(gl);gl=cv2.pyrDown(gl)
        for x in levels[::-1]:gl=cv2.addWeighted(x,1.,cv2.resize(gl,(x.shape[1],x.shape[0])),.87,0.)
        a+=.045*cv2.resize(gl,(w,h))
        a[:]=a*(2.51*a+.03)/(a*(2.43*a+.59)+.14)
    np.clip(a,0,1,out=a)
    fade=1. if science else min(1.,t/6.,(240.-t)/7.)
    a=np.sqrt(a)*(float(2**bits-1)*fade*fade*(3.-2.*fade))
    a+=.5
    return cv2.cvtColor(a.astype(np.uint16 if bits==16 else np.uint8),cv2.COLOR_RGB2BGR)

def selected():
    try:
        cfg=json.loads((OUT/'tuning.json').read_text())
        if (cfg['shader']==hashlib.sha256(kernel()).hexdigest() and cfg['library']==(BUILD/'library').read_text()
            and cfg['cpu'] in Path('/proc/cpuinfo').read_text() and cfg['shape'] in range(4)):return cfg['shape']
    except (KeyError,ValueError,OSError):pass
    return 2
