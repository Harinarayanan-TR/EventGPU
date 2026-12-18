from observer import Journey,np,math
from backend import ray,pixel,Device
from scipy.integrate import solve_ivp
from math import sin,cos,sqrt
import sys
j=Journey()
j.report()
def ref(p,v):
    # Independent directly integrated r, theta, Phi in Mino time.
    r,lat,a=p[2],p[3],p[8]
    x,y,z=v/np.linalg.norm(v)
    s=cos(lat);m=sin(lat);B=r*r+a*a;S=r*r+a*a*m*m
    F=np.array([[1,0,0,0],[sqrt(2*r/S),sqrt(S/B),0,-a*s*s*sqrt(2*r/S)],[0,0,sqrt(S),0],[0,0,0,sqrt(B)*s]])
    k=np.linalg.solve(F,[1,-x,z,-y])
    mom=F.T@[-1,-x,z,-y]
    E,L=-mom[0],mom[3]
    Q=mom[2]**2+m*m*(L*L/s**2-a*a*E*E)
    C=Q+(L-a*E)**2
    def rhs(_,state):
        r,v,theta,w,phi=state
        B=r*r+a*a;P=B*E-a*L
        # Ingoing Kerr azimuth from the regular advanced equation,
        # then transform to Doran azimuth.
        psi=a*(E-C/(P+v)-v/(B+sqrt(2*r*B)))
        return v,2*r*P*E-(r-1)*C,w,cos(theta)*(L*L/sin(theta)**3-a*a*E*E*sin(theta)),psi-L/sin(theta)**2
    def far(t,u):return u[0]-1e7
    far.terminal=True
    sol=solve_ivp(rhs,[0,20],[r,-k[1]*S,math.pi/2-lat,-k[2]*S,0],events=far,method='DOP853',rtol=5e-12,atol=1e-13)
    assert sol.status==1
    _,_,th,_,phi=sol.y[:,-1]
    return np.array([sin(th)*cos(phi),sin(th)*sin(phi),cos(th)])
# Exact radial Schwarzschild rain observer looking toward infinity.
for r in (4.,2.+1e-7,2.,2.-1e-7,1.02):
    p=j.params(80,160,90,'reference')
    p[8]=0;p[2]=r
    d=ray(p,[1,0,0])
    assert d[4]==1 and abs(d[0]-(1+sqrt(2/r)))<1e-12
    assert np.linalg.norm(d[8:11]-[cos(p[3]),0,sin(p[3])])<1e-12
    assert ray(p,[-1,0,0])[4]==-1
print('Schwarzschild radial frequency and causal branches pass')
worst=0.
for radius in (5.,j.rplus+1e-6,j.rplus,j.rplus-1e-6,1.02):
    p=j.params(82,160,90,'reference')
    p[2]=radius
    for v in [[1.,.15,.11],[1.,-.41,.26],[1.,.72,-.004]]:
        d=ray(p,v)
        assert d[4]==1
        e=np.linalg.norm(d[8:11]-ref(p,v))
        worst=max(worst,e)
        print('r %.9f sky vector error %.3g radial %.3g angular %.3g'%(radius,e,d[6],d[7]))
print('largest reference sky error',worst)
assert worst<.0001
for t in [0,22,44,56,68,82,j.cross,91,106,118]:
    refp=j.params(t,190,100,'reference')
    prod=j.params(t,190,100,'film')
    pts=[(x,y) for y in range(3,100,8) for x in range(3,190,9)]
    a=np.array([pixel(refp,x,y)for x,y in pts])
    b=np.array([pixel(prod,x,y)for x,y in pts])
    mask=(a[:,4]==1)&(b[:,4]==1)
    err=np.linalg.norm(a[mask,8:11]-b[mask,8:11],axis=1)
    print('time %.6f escape %d/%d flips %d max reference residual %.3g direction p50/p95/max'%(
        t,mask.sum(),len(mask),sum(a[:,4]!=b[:,4]),a[:,6].max()),np.percentile(err,[50,95,100]) if len(err) else '-')
    assert not np.any(a[:,4]==0)
if '--gpu' in sys.argv:
    dev=Device()
    for t in [10,40,70,j.cross,105,119]:
        p=j.params(t,190,100,'fine')
        im=dev.image(p)
        a=np.array([pixel(p,x,y)[14:]for x,y in pts])
        b=np.array([im[y,x]for x,y in pts])
        diff=(np.log1p(a)-np.log1p(b))
        print('GPU crosscheck',t,'log RGB RMS',np.sqrt(np.mean(diff**2)),'max',np.max(abs(diff)))
        assert np.sqrt(np.mean(diff**2))<.12
