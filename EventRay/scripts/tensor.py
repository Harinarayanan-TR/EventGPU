"""Fit Planck chromaticity surrogates. No external models or corpus."""
import os
os.environ['OPENBLAS_NUM_THREADS']='1'
from pathlib import Path
import subprocess
import numpy as np
rng=np.random.default_rng(196)
def thermal(x):
    T=1550+20450*np.asarray(x).reshape(-1,1)
    return np.array([56.99,128.65])/28.125*np.expm1(22135/T)/np.expm1([26400,31621]/T)
x=np.linspace(0,1,4097)[:,None]
y=thermal(x)
# Train all slopes, offsets and both output heads by Adam.
w=np.ones((1,16))
b=-np.square(np.linspace(0,0.98,16))
b[0]=0.02
v=rng.normal(0,0.2,(16,2))
o=np.zeros(2)
m=[0.]*4
z=[0.]*4
for i in range(1,4501):
    ids=rng.integers(len(x),size=192)
    a=x[ids]
    h=np.maximum(a@w+b,0)
    d=(h@v+o-y[ids])/len(ids)
    e=(d@v.T)*(h>0)
    for j,(p,g) in enumerate(zip([w,b,v,o],[a.T@e,e.sum(0),h.T@d,d.sum(0)])):
        m[j]=0.9*m[j]+0.1*g
        z[j]=0.999*z[j]+0.001*g*g
        p-=0.007*(1-i/4700)*m[j]/(1-0.9**i)/(np.sqrt(z[j]/(1-0.999**i))+1e-8)
# Quantize each hidden activation to uint8. Per-head int8 weights have
# pair |w0|+|w1| <=126 so PMADDUBSW cannot saturate.
hmax=np.maximum(np.maximum(w+b,b),1e-6)
weight=hmax.T*v
scale=np.max(abs(weight),axis=0)/63
q=np.rint(weight/scale)
a=x[:,0]
r=[]
for u in y.T:
    mat=np.array([a**i for i in range(4)]+[-u*a**i for i in range(1,4)]).T
    r.append(np.linalg.lstsq(mat,u,rcond=None)[0])
out=Path('target')
out.mkdir(exist_ok=True)
with (out/'fit.inc').open('w') as f:
    def emit(name,p,kind='float'):
        vals=','.join(str(float(u)) if kind=='float' else str(int(u)) for u in p.ravel())
        print(f'alignas(16) static const {kind} {name}[]={{'+vals+'};',file=f)
    for n in (32,128):
        emit('table'+str(n),thermal(np.linspace(0,1,n)))
    emit('poly',np.polynomial.polynomial.polyfit(a,y,5).T)
    emit('rat',np.array(r))
    emit('w',w)
    emit('b',b)
    emit('v',v.T)
    emit('o',o)
    emit('qw',w*255/hmax)
    emit('qb',b*255/hmax)
    emit('qs',scale/255)
    emit('qv',q.T,'signed char')
subprocess.run(['g++','-O3','-ffp-contract=off','-mssse3','-std=c++17','-Itarget','native/thermal.cpp','-o','target/thermal'],check=True)
subprocess.run(['target/thermal'],check=True)
