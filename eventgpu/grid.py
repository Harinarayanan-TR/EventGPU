"""Trusted local compute on 2-D domains. Optional numpy + EGL/GL 4.3.
The GLSL input is application code, NEVER an untrusted EventIR wire program.
The context is owned by its calling thread for the life of this process.
"""
import ctypes as c
from threading import get_ident
import os
import numpy as np
from .device import memory, MiB, CapacityError
from .isa import require

I,U,P,S=c.c_int,c.c_uint,c.c_void_p,c.c_char_p
SSBO=0x90d2

class Grid:
    def __init__(self,cap=256*MiB,probe=memory):
        require(type(cap)==int and 0<cap<=2048*MiB,'bad cap')
        self.probe=probe
        self.ceiling=min(probe()[0]//2,cap)
        self.owner=os.getpid(),get_ident()
        self.sizes={}
        self.programs={}
        self.textures={}
        self.egl=c.CDLL('libEGL.so.1')
        self.gl=c.CDLL('libGL.so.1')
        for lib,name,ret,args in [
          (self.egl,'eglGetPlatformDisplay',P,[U,P,P]),(self.egl,'eglCreateContext',P,[P,P,P,P]),
          (self.gl,'glGetString',S,[U]),(self.gl,'glBufferData',None,[U,c.c_ssize_t,P,U]),
          (self.gl,'glGetBufferSubData',None,[U,c.c_ssize_t,c.c_ssize_t,P])]:
            fn=getattr(lib,name);fn.argtypes=args;fn.restype=ret
        e=self.egl
        self.display=d=P(e.eglGetPlatformDisplay(0x31dd,None,None))
        if not d or not e.eglInitialize(d,None,None) or not e.eglBindAPI(0x30a2):raise RuntimeError('EGL')
        self.context=P(e.eglCreateContext(d,None,None,None))
        if not self.context or not e.eglMakeCurrent(d,None,None,self.context):raise RuntimeError('no GL')
        self.info=' / '.join(self.gl.glGetString(n).decode() for n in (0x1f01,0x1f02))
        self.buffer=U()
        self.gl.glGenBuffers(1,c.byref(self.buffer))
        self.check()

    def check(self):
        if self.owner!=(os.getpid(),get_ident()):raise RuntimeError('wrong context owner')
        err=self.gl.glGetError()
        if err:raise RuntimeError(f'GL {err:x}')

    def budget(self,key,n):
        total,free=self.probe()
        charged=sum(self.sizes.values())
        growth=n-self.sizes.get(key,0)
        if charged+growth>min(self.ceiling,total//2) or free<max(0,growth)+768*MiB:
            raise CapacityError('shared memory reserve')
        return charged+growth

    def texture(self,unit,a):
        self.check()
        require(type(unit)==int and 0<=unit<8 and isinstance(a,np.ndarray) and
                a.dtype==np.uint8 and a.ndim==3 and a.shape[2]==4 and
                0<min(a.shape[:2])<=max(a.shape[:2])<=8192 and a.flags.c_contiguous,'RGBA8')
        self.budget(unit,a.nbytes)
        g=self.gl
        if unit not in self.textures:
            t=U();g.glGenTextures(1,c.byref(t));self.textures[unit]=t
        g.glActiveTexture(0x84c0+unit);g.glBindTexture(3553,self.textures[unit])
        for k in [10241,10240]:g.glTexParameteri(3553,k,9729)
        for k in [10242,10243]:g.glTexParameteri(3553,k,33071)
        g.glTexImage2D(3553,0,0x8058,a.shape[1],a.shape[0],0,0x1908,0x1401,P(a.ctypes.data))
        self.check();self.sizes[unit]=a.nbytes

    def compile(self,source,shape=(8,8),packed=True):
        self.check()
        require(shape in ((8,8),(16,4),(16,8),(8,4)) and type(source)==str and
                len(source)<131072 and '\0' not in source and type(packed)==bool,'grid signature')
        key=source,shape,packed
        if key in self.programs:return self.programs[key]
        gx,gy=shape
        head=f"""#version 430
layout(local_size_x={gx},local_size_y={gy}) in;
layout(location=0) uniform float p[24];
layout(location=24) uniform int baseRow;
layout(std430,binding=0) writeonly buffer Dest {{ {'uvec2' if packed else 'float'} result[]; }};
"""
        end="""
void main(){
  int x=int(gl_GlobalInvocationID.x),y=int(gl_GlobalInvocationID.y);
  if(x>=int(p[0])||y+baseRow>=int(p[1]))return;
  int i=x+y*int(p[0]);
  vec3 c=pixel(x,y+baseRow);
""" + ('result[i]=uvec2(packUnorm2x16(c.rg),packUnorm2x16(vec2(c.b,1)));' if packed else
       'result[3*i]=c.r;result[3*i+1]=c.g;result[3*i+2]=c.b;')+'}'
        g=self.gl;shader=g.glCreateShader(0x91b9)
        code=S((head+source+end).encode())
        g.glShaderSource(shader,1,c.byref(code),None);g.glCompileShader(shader)
        def verify(obj,kind,pname):
            ok=I()
            getattr(g,'glGet'+kind+'iv')(obj,pname,c.byref(ok))
            if not ok.value:
                log=c.create_string_buffer(4096)
                getattr(g,'glGet'+kind+'InfoLog')(obj,len(log),None,log)
                raise RuntimeError(log.value.decode())
        try:
            verify(shader,'Shader',0x8b81)
            program=g.glCreateProgram();g.glAttachShader(program,shader);g.glLinkProgram(program)
            verify(program,'Program',0x8b82)
        finally:g.glDeleteShader(shader)
        self.check()
        if len(self.programs)>=12:g.glDeleteProgram(self.programs.pop(next(iter(self.programs))))
        self.programs[key]=program
        return program

    def run(self,source,w,h,params=(),*,shape=(8,8),rows=64,packed=True):
        require(all(type(n)==int and 0<n<=8192 for n in (w,h,rows)) and rows%8==0
                and len(params)<=22 and w*h<=33554432,'grid size')
        values=np.asarray([w,h,*params]+[0]*(22-len(params)),dtype='f')
        require(values.shape==(24,) and np.isfinite(values).all(),'parameters')
        program=self.compile(source,shape,packed)
        g=self.gl;gx,gy=shape
        stride=w*(8 if packed else 12)
        size=stride*min(rows,h)
        self.budget('output',h*stride)
        self.budget('scratch',size)
        if h*stride+size+sum(v for k,v in self.sizes.items() if k!='scratch')>self.ceiling:
            raise CapacityError('output + scratch')
        result=np.empty((h,w,4 if packed else 3),dtype='<u2' if packed else 'f')
        g.glUseProgram(program)
        g.glBindBuffer(SSBO,self.buffer)
        if self.sizes.get('scratch')!=size:
            g.glBufferData(SSBO,size,None,0x88e1);self.check();self.sizes['scratch']=size
        g.glBindBufferBase(SSBO,0,self.buffer)
        g.glUniform1fv(0,24,P(values.ctypes.data))
        for y in range(0,h,rows):
            n=min(rows,h-y)
            g.glUniform1i(24,y)
            g.glDispatchCompute((w+gx-1)//gx,(n+gy-1)//gy,1)
            g.glMemoryBarrier(0x200)
            g.glGetBufferSubData(SSBO,0,n*stride,result.ctypes.data+y*stride)
            self.check()
        return result
