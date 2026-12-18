from observer import ROOT,np
from pathlib import Path
import ctypes as C
import time
lib=C.CDLL(str(ROOT/'target/journey.so'))
D=C.POINTER(C.c_double)
ptr=lambda a:a.ctypes.data_as(D)
lib.film_ray.argtypes=[D,C.c_double,C.c_double,C.c_double,D]
lib.film_ray.restype=None
lib.film_pixel.argtypes=[D,C.c_int,C.c_int,D]
lib.film_pixel.restype=None
lib.film_start.argtypes=[C.c_char_p]
lib.er_strip.argtypes=[D,C.c_void_p,C.c_int,C.c_int]
def ray(p,v):
    out=np.zeros(17)
    lib.film_ray(ptr(p),*v,ptr(out))
    return out
def pixel(p,x,y):
    out=np.zeros(17)
    lib.film_pixel(ptr(p),x,y,ptr(out))
    return out
def kernel():
    return ('#define pixel exteriorPixel\n'+(ROOT/'native/ray.glsl').read_text()+'\n#undef pixel\n'+(ROOT/'cinematic/doran.glsl').read_text()+'\n#define pixel framePixel\n').encode()
def number(path):
    try:return int(path.read_text())
    except (OSError,ValueError):return 0
class Guard:
    def __init__(self):
        self.temp_path=next((f.with_name('temp') for f in Path('/sys/class/thermal').glob('thermal_zone*/type') if f.read_text().strip()=='x86_pkg_temp'),Path('/nonexistent'))
        self.thr=Path('/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count')
        self.base=self.last=number(self.thr)
        self.peak=self.waits=self.cool_time=0
        self.brake=0.
    def temp(self):return number(self.temp_path)//1000
    def poll(self):
        n=number(self.thr);t=self.temp()
        self.peak=max(t,self.peak)
        if n>self.last or t>=82:
            self.waits+=1
            start=time.monotonic()
            if n>self.last:
                self.brake=min(.042,self.brake+.009)
                time.sleep(3.)
            while self.temp()>78:time.sleep(.25)
            self.cool_time+=time.monotonic()-start
        else:
            if t<76:self.brake*=.99
            pause=self.brake+max(0,t-78)*.004
            if pause>0:
                time.sleep(pause)
                self.cool_time+=pause
        self.last=n
    def memory(self,required=0):
        mem=int(Path('/proc/meminfo').read_text().split('MemAvailable:')[1].split()[0])*1024
        if required>2500*(1<<20) or mem<required+(1280<<20):
            raise RuntimeError('Insufficient headroom. Resume the queue after memory becomes available.')
        return mem>>20
class Device:
    def __init__(self):
        self.guard=Guard()
        self.guard.poll()
        if lib.film_start(kernel())!=1:raise RuntimeError('EventRay GL unavailable')
    def image(self,p):
        assert p.dtype==np.float64 and p.shape==(24,) and p.flags.c_contiguous
        w,h=map(int,p[:2])
        assert 0<w<=8192 and 0<h<=4320
        buf=np.empty((h,w,3),np.float32)
        rows=max(8,65536//w//8*8)
        for i in range(0,h,rows):
            self.guard.poll()
            if not lib.er_strip(ptr(p),buf[i:].ctypes.data,i,min(h-i,rows)):raise RuntimeError('GPU pass failed')
        if not np.isfinite(buf).all() or buf.min()<0:raise RuntimeError('Invalid HDR')
        return buf
