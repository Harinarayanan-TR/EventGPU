"""Same GPU program, workgroup, sample sequence, float32 arithmetic and OpenCV bloom.
Only the dispatch height and host memory traversal differ from the original master.
"""
from core import BUILD,C,cv2,np,ptr,basis,time
import math
LIBRARY=BUILD/'speed/filter.so'

class FastMaster:
    def __init__(self,device,shape,rows=64):
        self.d=device
        self.rows=rows
        if device.cpu or not device.pose or rows not in (16,32,64,96,128):
            raise ValueError('Expected GPU master with fixed pose')
        self.library=C.CDLL(str(LIBRARY))
        P=C.c_void_p;N=C.c_size_t;F=C.c_float
        self.library.combine.argtypes=[P,P,N,C.c_int]
        self.library.expose.argtypes=[P,P,N,C.c_double]
        self.library.expose.restype=None
        self.library.finish.argtypes=[P,P,P,N,F]
        self.configure(shape,rows)
        self.image=np.empty((2160,4096,3),np.float32)
        self.band=np.empty((rows,4096,3),np.float32)
        self.cap=np.empty_like(self.image)
        self.haze=np.empty_like(self.image)
        self.rgb=np.empty(self.image.shape,np.uint16)
        self.bgr=np.empty_like(self.rgb)
    def configure(self,shape,rows):
        if self.d.lib.er_config(shape,rows*4096)!=1:raise RuntimeError('GL dispatch config')
    def add(self,p,k):
        if tuple(p[:2])!=(4096,2160) or p.dtype!=np.float64 or not p.flags.c_contiguous or p.shape!=(24,):
            raise ValueError('Expected contiguous 4K settings')
        m=basis(p);self.d.lib.pose4(ptr(m))
        for y in range(0,2160,self.rows):
            self.d.guard.poll()
            count=min(self.rows,2160-y)
            if not self.d.lib.er_strip(ptr(p),ptr(self.band),y,count):raise RuntimeError('GL strip')
            if not self.library.combine(ptr(self.image[y]),ptr(self.band),count*4096*3,k):
                raise FloatingPointError('HDR validation')
    def grade(self,j,t):
        a=self.image
        self.d.guard.poll()
        self.library.expose(ptr(a),ptr(self.cap),a.size,2.**j.state(t)[-1])
        gl=cv2.pyrDown(self.cap)
        levels=[]
        for _ in range(4):
            levels.append(gl)
            gl=cv2.pyrDown(gl)
        for x in levels[::-1]:gl=cv2.addWeighted(x,1.,cv2.resize(gl,(x.shape[1],x.shape[0])),.87,0.)
        self.d.guard.poll()
        cv2.resize(gl,(4096,2160),dst=self.haze)
        fade=min(1.,t/6.,(240.-t)/7.)
        factor=65535.*fade*fade*(3.-2.*fade)
        if not self.library.finish(ptr(a),ptr(self.haze),ptr(self.rgb),a.size,factor):
            raise RuntimeError('postprocess')
        cv2.cvtColor(self.rgb,cv2.COLOR_RGB2BGR,dst=self.bgr)
        return self.bgr
