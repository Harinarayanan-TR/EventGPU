"""Specialize the existing Doran integrator while preserving the first edition."""
from pathlib import Path
import hashlib,subprocess,time,os
base=Path(__file__).resolve().parents[1]
os.chdir(base)
dst=base/'target/v4'
def replace(s,x,y):
    if s.count(x)!=1:raise ValueError('review source anchor '+x)
    return s.replace(x,y)
s=(base/'cinematic/doran.glsl').read_text()
s=s[:s.index('// Optically integrated')]+Path('singularity/gas.glsl').read_text()+s[s.index('vec3 journey'):]
s=replace(s,'vec3 col=columnGas(rr,az,time+dt*f,g,sqrt(max(0.0,Q))*g/rr,alpha);','''float ds=g/(rr*rr);
                    vec3 col=slab(rr,az,time+dt*f,g,sqrt(max(0.0,Q))*g/rr,
                        -mix(v,vn,f)*g, (azimuth/h-L)*ds, dt*ds/h,alpha);''')
# The alternate legacy volume was never used on this specialization.
s=s[:s.index('}else if(max(u,un)>')]+s[s.index('}\n#ifndef ER_CPU\n        if(trans'):]
# Use a host-precomputed rotation in the optimized GPU path.
s=replace(s,'    float yaw=p[5]', '''#if !defined(ER_CPU) && defined(POSE_BASIS)
    vec3 aim=rayOrigin+rayRight*sx+rayUp*sy;
#else
    float yaw=p[5]''')
s=replace(s,'    return journey(normalize(aim));','''#endif
    return journey(normalize(aim));''')
s=replace(s,'vec3 framePixel(int x,int y){','''#if !defined(ER_CPU) && defined(POSE_BASIS)
layout(location=28) uniform vec3 rayOrigin;
layout(location=29) uniform vec3 rayRight;
layout(location=30) uniform vec3 rayUp;
#endif
vec3 framePixel(int x,int y){''')
from clockpass import specialize
s=specialize(s)
(dst/'flight.glsl').write_text(s)
files=[*sorted(Path('native').glob('*.*')),Path('singularity/bridge.cpp'),dst/'thermal.glsl',dst/'raw.glsl',dst/'flight.glsl']
flags=['g++','-std=c++17','-fPIC','-O3','-fno-math-errno','-ffp-contract=off','-shared','-Itarget/v4','singularity/bridge.cpp','-l:libGL.so.1','-l:libEGL.so.1','-pthread']
key=hashlib.sha256(str(flags).encode()+subprocess.check_output(['g++','--version'])+b''.join(p.read_bytes() for p in files)).hexdigest()
obj=dst/(key+'.so')
t=time.monotonic()
if not obj.exists():
    tmp=obj.with_suffix('.new')
    subprocess.run([*flags,'-o',tmp],check=True)
    tmp.replace(obj)
    print('C++ compile',time.monotonic()-t)
else: print('EventBridge native cache hit',key)
(dst/'library').write_text(obj.name)
