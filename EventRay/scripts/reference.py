"""Generate the inclined ray fixtures in native/test.cpp via independent polar coordinates."""
from math import sqrt,cos,sin
from scipy.integrate import solve_ivp

def reference(a,latitude,right,up):
    r=46.0
    st,ct=cos(latitude),sin(latitude)
    sigma=r*r+a*a*ct*ct
    delta=r*r-2*r+a*a
    A=(r*r+a*a)**2-delta*a*a*st*st
    L=-right*st*sqrt(A/sigma)
    energy=sqrt(delta*sigma/A)+2*a*r*L/A
    b=L/energy
    q=sigma*(up/energy)**2+ct*ct*((b/st)**2-a*a)
    v=sqrt(1-right*right-up*up)*sqrt(delta*sigma)/r**2/energy
    def rhs(t,y):
        u,du,theta,dtheta,phi=y
        return [du,(a*a-b*b-q)*u+3*((b-a)**2+q)*u*u-2*a*a*q*u**3,
                dtheta,cos(theta)*(b*b/sin(theta)**3-a*a*sin(theta)),
                -b/sin(theta)**2-a*(2*u-a*b*u*u)/(1-2*u+a*a*u*u)]
    def escape(t,y):return y[0]
    escape.terminal=True
    sol=solve_ivp(rhs,[0,3],[1/r,v,1.5707963267948966-latitude,sqrt(sigma)*-up/energy,0],
                  method='DOP853',events=escape,rtol=1e-12,atol=1e-14)
    assert sol.status==1
    u,du,theta,dtheta,phi=sol.y[:,-1]
    return sin(theta)*cos(phi),sin(theta)*sin(phi)
for ray in [(0.8,0.3,0.16,0.05),(-0.9,0.8,-0.23,-0.12),(0.98,-0.18,0.09,0.19)]:
    print(*ray,*reference(*ray))

# Independent polar-coordinate first equatorial passage, including time.
def crossing(a,lat,right,up):
    r=46.
    st,ct=cos(lat),sin(lat)
    sg=r*r+a*a*ct*ct
    de=r*r-2*r+a*a
    A=(r*r+a*a)**2-de*a*a*st*st
    L=-right*st*sqrt(A/sg)
    E=sqrt(de*sg/A)+2*a*r*L/A
    b=L/E
    q=sg*(up/E)**2+ct*ct*((b/st)**2-a*a)
    def rhs(_,state):
        r,v,th,w,t=state
        P=r*r+a*a-a*b
        dr=2*r*P-(r-1)*((b-a)**2+q)
        return v,dr,w,cos(th)*(b*b/sin(th)**3-a*a*sin(th)),(r*r+a*a)*P/(r*r-2*r+a*a)+a*(b-a*sin(th)**2)
    def plane(_,state):return state[2]-1.5707963267948966
    plane.terminal=True
    sol=solve_ivp(rhs,[0,2],[r,-sqrt(1-right**2-up**2)*sqrt(de*sg)/E,1.5707963267948966-lat,-sqrt(sg)*up/E,0],
                  method='DOP853',events=plane,rtol=1e-12,atol=1e-14)
    assert sol.status==1
    return sol.y[0,-1],sol.y[4,-1]
for a in (0.,0.9,-0.9):
    print('crossing r,t',a,*crossing(a,0.2,0.12,-0.067))
