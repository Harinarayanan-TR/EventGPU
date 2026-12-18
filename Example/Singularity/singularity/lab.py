"""Experiment with individual photons and local polarized transfer, separate from the film."""
from core import *
import argparse,subprocess
from scipy.linalg import expm
def path_library():
    folder=BUILD/'probe'
    folder.mkdir(exist_ok=True)
    source=(BUILD/'flight.glsl').read_text()
    old='diag[5]=i+1;'
    assert source.count(old)==1
    source=source.replace(old,'''diag[5]=i+1;
        double* row=diag+17+12*i;
        row[0]=h;row[1]=1.0/u;row[2]=atan2(n.y,n.x)+psi;row[3]=n.z;
        row[4]=time;row[5]=v;row[6]=distant;''')
    old='if(diag[11]==0.0)'
    assert source.count(old)==1
    source=source.replace(old,'''row[7]=rr;row[8]=az;row[9]=p[13]-time-hitDt;
                    row[10]=g;row[11]=alpha;
                    if(diag[11]==0.0)''')
    digest=hashlib.sha256((source+(BUILD/'library').read_text()).encode()).hexdigest()
    lib=folder/(digest+'.so')
    if not lib.exists():
        (folder/'flight.glsl').write_text(source)
        tmp=lib.with_suffix('.tmp')
        subprocess.run(['g++','-std=c++17','-fPIC','-O2','-fno-math-errno','-ffp-contract=off','-shared','-I'+str(folder),'-I'+str(BUILD),str(SRC/'bridge.cpp'),'-l:libGL.so.1','-l:libEGL.so.1','-pthread','-o',tmp],check=True)
        tmp.replace(lib)
    return C.CDLL(str(lib))
def stokes(incoming,source,depth,rotation,conversion):
    # Dimensionless integrated absorption and rotation on a single segment.
    a=np.zeros((5,5));a[:4,:4]=-depth*np.eye(4)
    a[1,2]=-rotation;a[2,1]=rotation
    a[2,3]=-conversion;a[3,2]=conversion
    a[:4,4]=depth*np.asarray(source)
    return (expm(a)@np.r_[incoming,1.])[:4]
def tests():
    z=np.zeros(4);u=np.array([1,.4,.25,.08]);tau=.71
    assert np.allclose(stokes(z,u,tau,0,0),u*(-np.expm1(-tau)))
    assert np.allclose(stokes(u,z,0,np.pi,0),[1,-.4,-.25,.08])
    assert np.allclose(stokes(u,z,0,0,np.pi/2),[1,.4,-.08,.25])
    a=stokes(u,z,tau,.18,.4)
    assert abs(np.linalg.norm(a[1:])-np.exp(-tau)*np.linalg.norm(u[1:]))<1.e-12
    b=stokes(stokes(u,z,tau/2,.09,.2),z,tau/2,.09,.2)
    print('Stokes analytic absorption, Q/U rotation, U/V conversion and subdivision passed',np.max(abs(b-a)))
    assert np.max(abs(b-a))<1e-12
def spectrum(hits,temp,pol):
    values=[]
    for wave in range(380,781,5):
        st=np.zeros(4)
        for r,az,delay,g,alpha in hits[::-1]:
            # Test law in a common screen basis. This experiment deliberately isolates transfer.
            em=g*wave/550
            depth=-np.log(max(1.e-7,1-alpha))*(.7+.3*em*em)
            I=(550/wave)**5/np.expm1(min(700,14387768.77/(wave*g*temp)))
            src=I*np.array([1,pol*np.cos(2*az),pol*np.sin(2*az),0])
            st=stokes(st,src,depth,.12*em**2,.02*em**3)
        assert np.linalg.norm(st[1:])<=st[0]+1e-12
        values.append([wave,*st])
    return values
def inspect(t,x,y,w=608,h=320,temp=6000.,pol=.2):
    assert 0<=x<w and 0<=y<h and 0<=t<=240 and 500<temp<48000 and 0<=pol<=1
    tests()
    j=Scene();p=j.params(t,w,h,'reference',science=True);p[22]=0
    d=Bridge(cpu=True);lib=path_library()
    lib.init4(None,0,ptr(d.field),None,ptr(d.lut))
    out=np.zeros(17+4096*12)
    lib.probe4(ptr(p),x,y,ptr(out))
    np.testing.assert_allclose(out[:17],d.probe(p,x,y),rtol=1e-9,atol=1e-9)
    table=out[17:].reshape(-1,12)[:int(out[5])]
    hits=table[table[:,7]>0,7:]
    folder=OUT/'lab';folder.mkdir(exist_ok=True)
    print('Edit s',t,'r/M',p[2],'infall proper s',j.state(t)[1]*j.unit)
    print('E, L, Q',out[:3],'fate',{-1:'no external sky',0:'unresolved',1:'external sky'}[out[4]],'steps',len(table),'residuals',out[6:8])
    print('Disk hits (r, az, delay, g, alpha)',hits)
    prefix=folder/f't{t:.5f}-{x}-{y}'
    np.savetxt(str(prefix)+'-ray.csv',table,delimiter=',',header='step_Mino,r_M,azimuth_rad,cos_theta,Doran_M_before_far_switch,du,far_switch,hit_r,hit_az,delay_M,g,alpha',comments='')
    np.savetxt(str(prefix)+'-polar.csv',spectrum(hits,temp,pol),delimiter=',',header='observed_nm,I,Q,U,V',comments='')
    print('Exported',prefix,'ray and polarized test columns')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('time',type=float,nargs='?',default=43)
    parser.add_argument('x',type=int,nargs='?',default=300)
    parser.add_argument('y',type=int,nargs='?',default=203)
    parser.add_argument('--temp',type=float,default=6000.)
    parser.add_argument('--pol',type=float,default=.2)
    a=parser.parse_args();inspect(a.time,a.x,a.y,temp=a.temp,pol=a.pol)
