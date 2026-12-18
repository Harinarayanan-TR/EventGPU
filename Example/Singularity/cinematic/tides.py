"""Geodesic deviation in the local Doran coframe, computed from the metric."""
from observer import Journey, ROOT, np
import time
def frame(r,theta,a):
    B=r*r+a*a
    S=B-(a*np.sin(theta))**2
    F=np.zeros((len(r),4,4))
    F[:,0,0]=1
    F[:,1,0]=np.sqrt(2*r/S)
    F[:,1,1]=np.sqrt(S/B)
    F[:,1,3]=-F[:,1,0]*a*np.sin(theta)**2
    F[:,2,2]=np.sqrt(S)
    F[:,3,3]=np.sqrt(B)*np.sin(theta)
    return F
def tide(r,theta,a,h=.0008):
    # Only derivatives with respect to r and theta are nonzero.
    F=frame(r,theta,a)
    dual=np.linalg.inv(F)
    ginv=(dual*np.array([-1,1,1,1]))@dual.swapaxes(1,2)
    dr=r*h
    def g(i,j):
        A=frame(r+i*dr,theta+j*h,a)
        return (A.swapaxes(1,2)*np.array([-1,1,1,1]))@A
    grad=np.zeros((len(r),4,4,4))
    dd=np.zeros((len(r),4,4,4,4))
    for k,step,func in [(1,dr[:,None,None],lambda i:g(i,0)),(2,h,lambda i:g(0,i))]:
        grad[:,k]=(func(-2)-8*func(-1)+8*func(1)-func(2))/(12*step)
        dd[:,k,k]=(-func(-2)+16*func(-1)-30*func(0)+16*func(1)-func(2))/(12*step**2)
    first=[(-2,1),(-1,-8),(1,8),(2,-1)]
    dd[:,1,2]=dd[:,2,1]=sum(p*q*g(i,j) for i,p in first for j,q in first)/(144*h*dr[:,None,None])
    lower=(grad.transpose(0,2,1,3)+grad.transpose(0,2,3,1)-grad)/2
    # H_abcd = 1/2 g_ad,bc + 1/2 Gamma_mad Gamma^m_bc
    upper=(ginv@lower.reshape(len(r),4,16)).reshape(lower.shape)
    H=dd.transpose(0,3,1,2,4)/2+np.einsum('nmad,nmbc->nabcd',lower,upper)/2
    R=H-H.swapaxes(1,2)
    R=R-R.swapaxes(3,4)
    U=dual[:,:,0]
    E=np.einsum('nabcd,nb,nd->nac',R,U,U)
    space=dual[:,:,1:]
    K=-(space.swapaxes(1,2)@E@space)
    return np.linalg.eigvalsh(K)
if __name__=='__main__':
    j=Journey()
    theta=np.pi/2-j.lat
    r=np.array([57,10.,3.,2.,1.99999,j.rplus,1.02])
    schwarz=tide(r,theta,0)
    err=np.abs(schwarz*r[:,None]**3-[-1,-1,2]).max()
    print('Schwarzschild scaled principal error',err)
    assert err<3e-5
    stamps=np.arange(3601)/30
    chunks=[]
    residual=0.
    for block in np.array_split(stamps,24):
        r=j.radius(block)
        val=tide(r,theta,j.a)
        residual=max(residual,np.max(abs(val-tide(r,theta,j.a,.0016))*r[:,None]**3))
        chunks.append(val)
        time.sleep(.055)
    eig=np.vstack(chunks)
    trace=np.max(abs(eig.sum(axis=1))*j.radius(stamps)**3)
    print('Scaled vacuum trace residual',trace,'step sensitivity',residual)
    assert residual<5e-5 and trace<5e-5
    accel=eig/j.unit**2
    for i in (0,600,1200,1800,2400,2590,3000,3456,3600):
        print('t %.6f radius %.7f M principal accelerations per metre s^-2'%(stamps[i],j.radius(stamps[i])),accel[i])
    np.savetxt(ROOT/'evidence/descent/tides.csv',np.column_stack((stamps,accel)),header='edit_s,tidal_min_s^-2,tidal_mid_s^-2,tidal_max_s^-2',comments='',delimiter=',',fmt='%.10g')
