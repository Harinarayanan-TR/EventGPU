"""A prescribed time map, photospheric model and band-limited source functions."""
from pathlib import Path
import sys, numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(Path.home()/'EventGPU-GENESIS'))
from eventgpu.lanes import SLAB
radius=600*6.957e8
speed=1.0e7
light=299792458.
opacity=.034
depth=.02*radius
tau=light/speed
rho=2.5*tau/(opacity*depth)
seconds_per_second=31000.
def column(x):
    return opacity*rho*depth*(x/depth)**2.5/2.5
def rgb(temp):
    cie=np.loadtxt(root/'singularity/CIE_xyz_1931_2deg.csv',delimiter=',')[20:421:2]
    wave=cie[:,0]
    spectra=(550/wave)**5/np.expm1(14387768.77/(np.atleast_1d(temp)[:,None]*wave))
    xyz=spectra@cie[:,1:]
    rgb=xyz@np.array([[3.2406,-.9689,.0557],[-1.5372,1.8758,-.204],[-.4986,.0415,1.057]])
    return np.maximum(0,rgb)/rgb.max(1)[:,None]
def table():
    t=np.geomspace(1800,180000,65);lut=rgb(t)
    colors=','.join('vec3(%.8f,%.8f,%.8f)'%tuple(x) for x in lut)
    samples=np.geomspace(t[0],t[-1],1025)
    interp=np.stack([np.interp(np.log(samples),np.log(t),c) for c in lut.T],1)
    err=float(np.abs(rgb(samples)-interp).max())
    return ('''layout(binding=5)uniform sampler2D cie;
vec3 spectrum(float T){
     float s=clamp(log(T/1800.)/log(100.),0.,1.);
     return textureLod(cie,vec2((s*64.+.5)/65.,.5),0.).rgb;}
'''),err
def shader():
    return SLAB.glsl()+'\n'+table()[0]+Path(__file__).with_name('shock.glsl').read_text()
def parameters(i,steps=128,science=False):
    # Pre-breakout propagation integrates dr/dt=v in a thin polytropic envelope.
    # A monotone edit ramp compresses the final shock approach into the second beat.
    x=depth+speed*max(0,2-i/30)*4.*depth/speed
    leakage=(tau/column(x))**.45
    return [i/30,speed*seconds_per_second/radius,steps,int(science),leakage]

def bind_fields():
    """Read-only noise lattice and Planck chromaticity, same on both APIs."""
    import ctypes as c
    gl=c.CDLL('libGL.so.1')
    noise=np.random.default_rng(157).integers(0,256,(128,128,128),dtype='uint8')
    lut=rgb(np.geomspace(1800,180000,65)).astype('f')
    for unit,target in [(4,0x806f),(5,0x0de1)]:
        obj=c.c_uint()
        gl.glGenTextures(1,c.byref(obj))
        gl.glActiveTexture(0x84c0+unit);gl.glBindTexture(target,obj)
        for k in (10241,10240):gl.glTexParameteri(target,k,9729)
        if unit==4:gl.glTexImage3D(target,0,0x8229,128,128,128,0,0x1903,0x1401,c.c_void_p(noise.ctypes.data))
        else:gl.glTexImage2D(target,0,0x8815,65,1,0,0x1907,0x1406,c.c_void_p(lut.ctypes.data))
        assert gl.glGetError()==0
