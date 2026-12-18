"""Independent path, spectral, transport, convergence and coordinate checks."""
from core import *
from scipy.integrate import solve_ivp
from tides import tide
from math import sin,cos,sqrt
j=Scene()
def validate_path():
    r=j.track[:,0];time_m=j.track[:,1]
    def rhs(t,y):
        return -np.sqrt(2*y*(y*y+j.a**2))/(y*y+(j.a*np.sin(j.lat))**2)
    sol=solve_ivp(rhs,[0,time_m[-1]],[j.r0],t_eval=time_m,rtol=3e-12,atol=2e-13,method='DOP853')
    err=np.abs(sol.y[0]-r).max()
    print('DOP853 rain vs 64 point quadrature max M',err,'proper seconds',time_m[-1]*j.unit,'cross',j.cross,'first inside',math.ceil(j.cross*30))
    assert err<1e-7
    eig=np.vstack([tide(x,np.pi/2-j.lat,j.a)for x in np.array_split(r,24)])
    residual=np.max(abs(eig.sum(axis=1))*r**3)
    assert residual<1e-5
    print('Kerr tidal trace*r^3 max',residual,'max stretch /m',eig[-1,-1]/j.unit**2)
    table=np.column_stack((j.times,j.track,eig/j.unit**2))
    np.savetxt(EVID/'track.csv',table,delimiter=',',fmt='%.11g',header='edit_s,r_M,proper_M,yaw,pitch,roll,fov,EV,tidal_min,tidal_mid,tidal_max',comments='')
    # Verify local rotation basis and the coframe projected constants of motion.
    maxerr=0
    for t in [0,70,100,j.cross-1e-5,j.cross,j.cross+1e-5,215,240]:
        m=basis(j.params(t,96,64)).astype(float)
        assert np.max(abs(m@m.T-np.eye(3)))<1e-6
        p=j.params(t,190,100,'reference')
        r,a=p[2],j.a;s=cos(j.lat);mu=sin(j.lat)
        B=r*r+a*a;S=r*r+a*a*mu*mu
        F=np.array([[1,0,0,0],[sqrt(2*r/S),sqrt(S/B),0,-a*s*s*sqrt(2*r/S)],[0,0,sqrt(S),0],[0,0,0,sqrt(B)*s]])
        g=F.T@np.diag([-1,1,1,1])@F
        for x,y in [(1,12),(38,88),(95,50),(189,99)]:
            v=m[0]+m[1]*((2*x+1-190)*p[7]/100)+m[2]*((99-2*y)*p[7]/100)
            v/=np.linalg.norm(v)
            k=np.linalg.solve(F,[1,-v[0],v[2],-v[1]])
            d=device.probe(p,x,y)
            res=[k@g@k,(g@k)[0]+d[0],((g@k)[3]-d[1])/r,k[1]*S/(r*r)-d[3]]
            maxerr=max(maxerr,max(abs(np.array(res))))
    print('basis float32 and double tetrad residual',maxerr)
    assert maxerr<1e-6
def validate_pixels():
    flips=0;dirs=[];rerr=[];delays=[]
    pts=[(x,y)for x in range(1,190,9)for y in range(1,100,8)]
    for t in [0,29,54,78,98,120,142,j.cross,181,213,232,239]:
        p=j.params(t,190,100,'fine')
        ref=j.params(t,190,100,'reference');ref[22]=0
        prod=j.params(t,190,100)
        b=device.image(p)
        A,B,C=[np.array([device.probe(q,x,y)for x,y in pts])for q in [p,ref,prod]]
        diff=np.log1p(A[:,14:])-np.log1p(np.array([b[y,x] for x,y in pts]))
        print('frame',round(t,4),'GPU vs CPU fine RMS max',np.sqrt((diff**2).mean()),abs(diff).max())
        assert np.sqrt((diff**2).mean())<.12 and not np.any(B[:,4]==0)
        flips+=np.sum(B[:,4]!=C[:,4])
        m=(B[:,4]==1)&(C[:,4]==1)
        dirs.extend(np.linalg.norm(B[m,8:11]-C[m,8:11],axis=1))
        m=(B[:,11]>0)&(C[:,11]>0)
        rerr.extend(abs(B[m,11]-C[m,11]))
        delays.extend(abs(B[m,12]-C[m,12]))
    print('escape changes',flips,'of',len(pts)*12)
    for label,ar in [('direction chord',dirs),('first radius M',rerr),('first delay M',delays)]:
        print(label,'p50/p95/max',np.percentile(ar,[50,95,100]))
    assert flips<=3 and np.percentile(dirs,95)<.002
    # Doran radial Schwarzschild clock and observed frequency.
    for r in [10,2.000001,2,1.999999,1.02]:
        p=j.params(0,1,1,'reference')
        p[2]=r;p[8]=0;p[5]=math.pi;p[6]=0
        d=device.probe(p,0,0)
        assert d[4]==1 and abs(d[0]-(1+sqrt(2/r)))<1e-10
        p[5]=0;assert device.probe(p,0,0)[4]==-1
    print('Radial capture and incoming frequency tests passed')
if __name__=='__main__':
    device=Bridge()
    validate_path();validate_pixels()
