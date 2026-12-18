"""Local Doran rain observer. Times in seconds on the edit, distances in M."""
import os
for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[name]='1'
from pathlib import Path
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.optimize import brentq
import json,math
ROOT=Path(__file__).resolve().parents[1]
class Journey:
    def __init__(self,config=ROOT/'cinematic/last-light.json'):
        self.cfg=c=json.loads(Path(config).read_text())
        self.a=a=c['spin']
        self.lat=math.radians(c['latitude'])
        self.rplus=1+math.sqrt(1-a*a)
        self.rminus=2-self.rplus
        self.unit=c['mass_solar']*4.92549095e-6
        r=np.array(c['time_radius'],float)
        lens=np.array(c['lens'],float)
        assert 0<=a<=.85 and self.rminus+.4<r[-1,1]<self.rplus
        assert np.all(np.diff(r[:,1])<0) and r[0,0]==lens[0,0]==0 and r[-1,0]==lens[-1,0]==120
        self.radius=PchipInterpolator(r[:,0],r[:,1])
        self.lens=PchipInterpolator(lens[:,0],lens[:,1:],axis=0)
        self.cross=brentq(lambda t:self.radius(t)-self.rplus,0,120)
        self.isco=brentq(lambda r:r*r-6*r+8*a*math.sqrt(r)-3*a*a,1.8,7.)
        assert self.isco>2. and abs(math.sin(self.lat))>c['thickness']
        self.x,self.w=np.polynomial.legendre.leggauss(64)
        self.r0=r[0,1]
    def proper(self,r):
        d=.5*(self.r0-r)
        x=r+d*(1.+self.x)
        return d*float(self.w@((x*x+(self.a*math.sin(self.lat))**2)/np.sqrt(2*x*(x*x+self.a**2))))
    def state(self,t):
        r=float(self.radius(t))
        yaw,tilt,roll,fov,ev=self.lens(t)
        return r,self.proper(r),yaw,tilt,roll,fov,ev
    def params(self,t,w,h,mode='film',dx=.5,dy=.5,science=False):
        r,T,yaw,tilt,roll,fov,ev=self.state(t)
        c=self.cfg
        step,layers={'draft':(.14,1),'film':(.098,2),'fine':(.044,3),'master':(.023,6),'reference':(.005,8)}[mode]
        p=np.array([w,h,r,self.lat,math.radians(roll),math.radians(yaw),math.radians(tilt),math.tan(math.radians(fov/2)),self.a,self.isco,c['outer'],c['thickness'],1.1,T+c['phase_M'],step,4,dx,dy,1.,layers,(1e8/c['mass_solar'])**.12,science,1,0 if science else c.get('column',0)],dtype=np.float64)
        return p
    def report(self):
        dst=ROOT/'evidence/descent'
        times=np.arange(3600)/30.
        path=np.array([[t,*self.state(t)] for t in times])
        assert np.all(np.diff(path[:,1])<0) and np.all(np.diff(path[:,2])>0)
        np.savetxt(dst/'trajectory.csv',path,delimiter=',',header='edit_s,r_M,proper_M,yaw_deg,tilt_deg,roll_deg,FOV_deg,EV',comments='',fmt='%.10f')
        print('ISCO',self.isco,'horizons',self.rplus,self.rminus,'crossing_s',self.cross,'crossing frame',math.ceil(30*self.cross))
        print('r and proper time M, seconds',self.r0,self.radius(120),self.proper(self.radius(120)),self.unit*self.proper(self.radius(120)))
        # Independent IVP in proper time, fixed Doran latitude and longitude.
        from scipy.integrate import solve_ivp
        a=self.a
        def rhs(t,r):return -np.sqrt(2*r*(r*r+a*a))/(r*r+(a*np.sin(self.lat))**2)
        sol=solve_ivp(rhs,[0,path[-1,2]],[self.r0],rtol=2e-12,atol=1e-13,t_eval=path[:,2],method='DOP853')
        err=np.max(abs(sol.y[0]-path[:,1]))
        print('maximum r discrepancy M',err)
        assert err<1e-7
        worst=0.
        # Inner products and constants from the coframe vs separated identities.
        rng=np.random.default_rng(1701)
        for r in [57.,6.,2.,self.rplus+1e-8,self.rplus,self.rplus-1e-8,1.02]:
            s,m=np.cos(self.lat),np.sin(self.lat)
            B=r*r+a*a;S=r*r+a*a*m*m;D=B-2*r;W=np.sqrt(2*r*B)
            F=np.array([[1,0,0,0],[W/np.sqrt(S*B),np.sqrt(S/B),0,-W*a*s*s/np.sqrt(S*B)],[0,0,np.sqrt(S),0],[0,0,0,np.sqrt(B)*s]])
            g=F.T@np.diag([-1,1,1,1])@F
            U=np.array([1,-W/S,0,0])
            assert np.max(abs(g@U+np.array([1,0,0,0])))<1e-12
            ray=rng.normal(size=(3,1024));ray/=np.linalg.norm(ray,axis=0)
            x,y,z=ray
            k=np.linalg.solve(F,np.stack([np.ones_like(x),-x,z,-y]))
            E=1+np.sqrt(2*r/S)*x
            L=a*s*s*(E-1)-np.sqrt(B)*s*y
            Q=S*z*z+m*m*((L/s)**2-a*a*E*E)
            C=Q+(L-a*E)**2
            v=W+np.sqrt(S*B)*x+a*W*s*y/np.sqrt(B)
            P=B*E-a*L
            checks=[np.sum(k*(g@k),axis=0),U@g@k+1,(g@k)[0]+E,(g@k)[3]-L,v/S+k[1],(v*v-P*P+D*C)/(B*B)]
            worst=max(worst,np.max(abs(np.stack(checks))))
            if r<self.rplus: assert np.min(v)>0
        print('max tetrad, local energy, axial momentum, radial identity residual',worst)
        assert worst<1e-10
if __name__=='__main__':Journey().report()
