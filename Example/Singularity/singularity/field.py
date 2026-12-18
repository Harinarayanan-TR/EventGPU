"""EventField. Unit mass per log-radius interval, per unit azimuth."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
import time,json,hashlib
import numpy as np
from scipy.ndimage import gaussian_filter
ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'renders/singularity'
NX,NY,NZ=384,128,289
DT=2.
START=-160.
spin=.72
rin=3.3007503843330643
rout=29.
def evolve():
    rng=np.random.default_rng(459108)
    dlog=np.log(rout/rin)/NY
    r=rin*np.exp((.5+np.arange(NY)[:,None])*dlog)
    omega=1/(r**1.5+spin)
    speed=omega*DT*NX/(2*np.pi)
    # Conservative shift by the integer rotation followed by a subcell remap.
    ix=np.arange(NX)[None,:]
    x0=(ix-np.floor(speed).astype(int))%NX
    im=(x0-1)%NX
    frac=(speed%1)[...,None].astype('f')
    iy=np.arange(NY)[:,None]
    def noise(size):
        a=gaussian_filter(rng.standard_normal((NY,NX),dtype=np.float32),size,mode=('reflect','wrap'))
        return np.clip(a/a.std(),-3,3)
    state=np.zeros((NY,NX,4),np.float32)
    state[:,:,0]=np.exp(.25*noise((4,7))+.12*noise((1,2)))
    state[:,:,1]=noise((5,12))
    state[:,:,2]=noise((3,9))
    state[:,:,3]=.06*noise((3,7))
    # q = mass, radial-field proxy, toroidal-field proxy, log heat perturbation.
    inflow=(.006*DT*omega/dlog).astype('f')
    assert inflow.max()<.3
    residual=0.
    data=np.empty((NZ,NY,NX,4),dtype='<f2')
    start=time.monotonic()
    for k in range(-12,NZ):
        mass=state[:,:,0].sum(dtype='d')
        state=state[iy,x0]*(1-frac)+state[iy,im]*frac
        q,br,bp,heat=state.transpose(2,0,1)
        # Transport thermodynamic tracers and conserve cell masses at radial faces.
        state[:-1,:,1:]+=inflow[:-1,:,None]*(state[1:,:,1:]-state[:-1,:,1:])
        loss=inflow*q
        q[:-1]+=loss[1:]-loss[:-1]
        q[-1]+=inflow[-1]-loss[-1]
        # Slow azimuthal compression driven by magnetic pressure gradients.
        pressure=.32*bp*bp+.16*br*br+.1*q
        v=.29*np.tanh(1.5*(pressure-np.roll(pressure,-1,axis=1)))
        flux=v*np.where(v>0,q,np.roll(q,-1,axis=1))
        q+=np.roll(flux,1,axis=1)-flux
        residual=max(residual,abs(q.sum(dtype='d')-mass+loss[0].sum()-NX*float(inflow[-1,0]))/mass)
        # Forced linear winding and finite relaxation. This is a closure.
        br+=-.061*br+.31*noise((2.5,6))+.125*noise((.9,1.8))
        bp+=-DT*1.5*omega*(1-spin*omega)*br-.088*bp
        heat+=.19*(.15*np.log(q)+.092*np.log1p(bp**2+br**2)-.063-heat)+.032*noise((1,3))
        if k>=0:
            data[k]=state
        if k%25==0:assert q.min()>0 and np.isfinite(state).all()
    assert residual<1e-6 and np.isfinite(data).all() and data[...,0].min()>0
    print('Maximum relative mass balance residual per step',residual)
    for i in range(4):print('channel',i,'min/median/max',np.percentile(data[::6,::2,::2,i].astype('f'),[0,50,100]))
    dest=DEST/'field.f16'
    tmp=dest.with_suffix('.part')
    data.tofile(tmp);tmp.replace(dest)
    sha=hashlib.sha256(memoryview(data)).hexdigest()
    meta=dict(shape=list(data.shape),start=START,dt=DT,spin=spin,radii=[rin,rout],sha256=sha,bytes=data.nbytes,relative_mass_error=residual)
    (DEST/'field.json').write_text(json.dumps(meta,indent=2))
    print('duration',time.monotonic()-start,meta)
if __name__=='__main__':evolve()
