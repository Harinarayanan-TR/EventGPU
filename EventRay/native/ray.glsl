// Shared by the GLSL compute program and the double precision C++ backend.
// p is immutable during a dispatch. Distances in GM/c^2, time in GM/c^3.
float sq(float x){return x*x;}
float sat(float x){return min(1.0,max(0.0,x));}
uint hash32(uint x) {
    x ^= x>>16u; x *= 0x7feb352du; x ^= x>>15u;
    x *= 0x846ca68bu; return x^(x>>16u);
}
float rnd(uint x){return float(hash32(x)>>8u)*(1.0/16777216.0);}
float noise2(float x,float y){
    float i=floor(x),j=floor(y);
    uint k=uint(int(i))+uint(int(j))*65537u;
    x-=i;y-=j;
    x=x*x*(3.0-2.0*x);y=y*y*(3.0-2.0*y);
    return mix(mix(rnd(k),rnd(k+1u),x),mix(rnd(k+65537u),rnd(k+65538u),x),y);
}
float fbm(float x,float y,int count){
    float f=0.0,w=0.53;
    for(int i=0;i<count;i++){
        f+=w*noise2(x,y);
        float xx=x*1.83+y*0.93;
        y=1.83*y-0.93*x+71.0;x=xx;w*=0.51;
    }
    return f;
}
vec3 stars(float x,float y,float s,float amount){
    x*=s; y*=s;
    uint k=uint(int(floor(x)))+uint(int(floor(y)))*9551u;
    float b=rnd(k);
    if(b<0.87)return vec3(0.0);
    float d=sq(x-floor(x)-0.2-0.6*rnd(k+87u))+sq(y-floor(y)-0.2-0.6*rnd(k+4u));
    float star=exp(-d*550.0)+0.035*exp(-d*60.0);
    return mix(vec3(0.49,0.68,1.0),vec3(1.0,0.76,0.48),rnd(k+2u))*star*amount*exp((b-1.0)*30.0);
}
vec3 sky(vec3 n){
    // Continuous triplanar sky. No longitude cuts or divergent poles.
    float x=n.x,y=n.y,z=n.z;
    float a=y*0.81+z*0.59,b=z*0.81-y*0.59;
    float cloud=fbm(a*8.0+x*3.0,b*12.0-x*2.0,6);
    float dust=fbm(30.0*a-2.0*cloud,23.0*b+5.0*cloud,5);
    float band=exp(-abs(z+0.37*y-0.32+0.19*(cloud-0.5))*8.0);
    vec3 neb=mix(vec3(0.18,0.31,0.55),vec3(0.64,0.38,0.19),sat(3.6*cloud-1.26));
    float fog=sq(cloud)*sq(dust+0.17);
    vec3 points=stars(y,z,61.0,2.9)*sq(x)+stars(z,x,61.0,2.9)*sq(y)+stars(x,y,61.0,2.9)*sq(z);
    points=points+stars(y,z,185.0,0.77)*sq(x)+stars(z,x,185.0,0.77)*sq(y)+stars(x,y,185.0,0.77)*sq(z);
    float gx=(y+0.315)*0.88+(z-0.246)*0.47;
    float gy=(z-0.246)*0.88-(y+0.315)*0.47;
    float rad=sqrt(sq(gx)+sq(gy*3.7));
    float galaxy=sat(-x)*exp(-88.0*rad)*(0.14+0.9*dust+2.0*exp(-460.0*rad));
    return (vec3(0.00062,0.001,0.002)+neb*(0.023+0.44*band)*fog+
        points+vec3(0.85,0.78,0.72)*galaxy)*p[18];
}
// Planck spectral ratios at 650, 545 and 455 nm relative to a 6500 K source.
// Wavelength^(-5) cancels in each ratio. Normalize by red to separate energy.
vec3 thermal(float kelvin){
    float T=clamp(kelvin,1550.0,22000.0);
    float red=28.125/(exp(22135.0/T)-1.0);
    return vec3(1.0,56.99/((exp(26400.0/T)-1.0)*red),
             128.65/((exp(31621.0/T)-1.0)*red));
}
vec3 plasma(float r,float az,float z,float g,float omega,float len,float t,OUT(opacity)){
#ifdef ER_PACKED
    const bool fast=true;
#else
    bool fast=p[19]<1.5;
#endif
    float u=log(r/p[9]),phase=omega*t;
    // Differential advection with slow radial inflow and time-varying shear.
    float angle=az-phase+0.42*u;
    float x=cos(angle), y=sin(angle);
    float shear=0.38*sin(0.26*phase+2.0*u)+0.19*sin(az+0.023*t);
    float X=u+0.009*phase;
    float coarse=fbm(4.6*x+X*6.0+shear,4.6*y-X*3.5+z*0.26,fast?2:4)-0.5;
    float plume=fbm(x*13.0+X*11.0+coarse*4.0,y*13.0+X*8.5-shear*2.0+z*0.65,fast?2:4)-0.5;
    // Finer sheared eddies break up long radial isophotes on the far image.
    float drift=fast?0.0:fbm(58.0*x+X*44.0-3.0*plume+shear,58.0*y-X*38.0+z*1.7,4)-0.5;
    float wind=az-0.039*t;
    float channel=fast?0.0:fbm(195.0*cos(wind)+u*9.0+coarse*2.0,
                 195.0*sin(wind)+u*12.0+plume*2.4,4)-0.5;
    float layer=z-0.74*coarse-0.65*plume-0.48*drift;
    float warp=coarse*0.094+plume*0.046+0.027*drift+0.028*channel+0.025*sin(angle*3.0+X*7.0);
    float fluxTube=fbm((X+warp)*46.0+layer*0.8,y*6.8+x*3.0+X*3.0+shear,fast?3:6)-0.5;
    float fil=fast?0.0:fbm((X+warp)*172.0+x*7.3,y*18.0+fluxTube*2.0+z*2.4,4)-0.5;
    float heatNoise=1.85*coarse+1.72*plume+1.88*fluxTube+1.18*fil+1.65*drift;
    float feather=fast?0.0:fbm(125.0*x+36.0*X+fluxTube*1.8,125.0*y+28.0*X+drift*1.6+z,3)-0.5;
    heatNoise+=1.03*feather+1.32*channel;
    if(fast)heatNoise*=0.74;
#ifdef ER_PACKED
    const bool living=true;
#else
    bool living=p[15]==4.0 || p[15]>=8.0;
#endif
    float flare=0.0;
    if(living){
        // Advect clumps at different pattern speeds. Local angular separation
        // uses cos so no branch seam can appear at the meridian.
        float a1=az-t/(sqrt(6.7)*6.7+p[8])+0.6+0.3*plume;
        float a2=az-t/(sqrt(11.2)*11.2+p[8])-1.1+coarse;
        float pulse=0.48+0.52*sq(cos(0.032*t));
        flare=pulse*exp(-22.0*(1.0-cos(a1))-sq((r-6.7)/0.57))
             +0.7*exp(-14.0*(1.0-cos(a2))-sq((r-11.2)/1.0));
        if(!fast){
            float braid=fbm(31.0*x+u*17.0+plume*6.0,28.0*y+coarse*9.0+z*1.5,4)-0.5;
            float sheet=fbm(74.0*x+u*27.0+5.0*braid,61.0*y+u*29.0+3.0*drift,3)-0.5;
            layer+=0.85*braid+0.42*sheet;
            heatNoise=heatNoise*0.72+2.75*braid+1.75*sheet+0.95*flare;
        }else heatNoise+=0.8*flare;
    }
    // Eddies in independent spiral coordinates, with a long azimuthal
    // correlation so that the far image retains structure at a grazing angle.
    if(living && !fast){
        float pitch=az-0.026*t-1.75*u;
        float clouds=fbm(cos(pitch)*6.5+4.0*X+coarse*0.8,
                         sin(pitch)*7.5+X*7.0+drift*0.9,4)-0.5;
        float fiber=fbm(40.0*cos(pitch)+13.0*X+clouds*3.8,
                        46.0*sin(pitch)+22.0*X+0.7*z,3)-0.5;
        heatNoise+=1.22*clouds+1.04*fiber;
        layer+=0.72*clouds;
    }
    // Eclipse. A pair of co-rotating filaments with transverse structure
    // fine enough to survive tangential stretch in the far-side image.
    if(p[15]==12.0 && !fast){
        float phi=az-0.027*t+0.032*u;
        float ca=cos(phi),sa=sin(phi);
        float field=fbm(88.0*ca+6.0*u+1.2*plume,88.0*sa+14.0*u+0.6*z,4)-0.5;
        float thread=fbm(271.0*ca+33.0*u+2.0*field,271.0*sa-24.0*u+1.4*field+0.55*z,3)-0.5;
        float crest=fbm(19.0*cos(az-0.041*t)+7.0*u+0.8*field,19.0*sin(az-0.041*t)-3.0*u+plume,4)-0.5;
        // A broad radial correlation at high azimuth frequency disrupts
        // concentric ridges without painting over the critical curve.
        float plumePhi=az-0.033*t+0.012*u+0.004*crest;
        float vapor=fbm(197.0*cos(plumePhi)+3.0*u+0.28*field,
                        197.0*sin(plumePhi)-4.5*u+0.3*thread,4)-0.5;
        heatNoise=0.62*heatNoise+2.3*field+1.65*thread+1.55*crest+1.85*vapor;
        layer+=0.58*vapor;
        layer+=0.41*field+0.42*crest;
    }
    float density=exp(heatNoise);
    float edge=sat((p[10]-r)/(p[10]*0.35))*sat(17.0*u);
    float depth=exp(-(fast?4.0:8.5)*sq(layer-0.48*feather))*density*edge*len/(p[11]*r);
    opacity=1.0-exp(-(fast?0.72:1.0)*depth);
    float ratio=p[9]/r;
    float flux=17.8*ratio*ratio*ratio*(1.0-sqrt(ratio));
#ifndef ER_PACKED
    if(p[15]>=8.0 && p[15]<12.0){
        float T=6100.0*pow(max(0.001,flux),0.25)*p[20]*clamp(1.0+0.2*heatNoise,0.5,1.6);
        float shift3=g*g*g;
        if(p[15]==8.0){
            // Planck Bnu at observer wavelength 2.2 micrometers.
            opacity=1.0-exp(-0.38*depth);
            float ir=1.92/(exp(min(70.0,6540.0/(g*T)))-1.0);
            return vec3(1.0,0.63,0.33)*ir*edge*p[12];
        }
        float B=pow(ratio,1.25)*sqrt(density);
        float pitch=az-p[4]+0.35*coarse+0.08*sin(phase);
        float projected=B*sqrt(max(0.02,1.0-sq(sin(pitch)*cos(p[3]))));
        float tau=len/(p[11]*r)*edge*exp(-3.0*sq(layer));
        if(p[15]==10.0){
            // Optically thin hot coronal component. Approximate thermal
            // bremsstrahlung cutoff at 5 keV, with kT in keV.
            float keV=2.0+19.0*ratio*(1.0+flare);
            float j=shift3*ratio*ratio*density*density*exp(-5.0/(keV*g))/sqrt(keV);
            opacity=1.0-exp(-0.18*tau);
            return mix(vec3(0.28,0.06,0.5),vec3(0.65,0.92,1.0),sat(keV/23.0))*(9.0*j*p[12]);
        }
        // Synchrotron-inspired power law with electron index 3.
        float j=density*projected*projected*shift3*g;
        float absorb=0.13+0.7*density*pow(projected,2.5)*pow(g,3.5);
        opacity=1.0-exp(-tau*absorb);
        vec3 col=vec3(1.0,0.44,0.13);
        if(p[15]==11.0){
            float chi=atan2(sin(p[3])*sin(pitch),cos(pitch))+1.5707963;
            col=vec3(1.0+0.75*cos(2.0*chi),1.0+0.75*sin(2.0*chi),1.0-0.75*cos(2.0*chi));
        }
        return col*(j/absorb*p[12]);
    }
    bool spectral=p[15]==6.0;
#else
    const bool spectral=false;
#endif
    float shift=spectral?g:pow(g,p[15]==12.0?0.34:0.245);
    float T=(spectral?6500.0:5410.0)*pow(max(0.001,flux),spectral?0.25:0.17);
    T*=clamp(1.0+0.26*heatNoise-0.15*abs(layer),0.5,1.4)*p[20]*shift;
    if(p[15]==12.0)T*=0.915;
    vec3 tint=thermal(T);
    if(!spectral)tint=vec3(1.0,tint.y*0.86,tint.z*0.78);
    if(living){
        tint=vec3(1.0,tint.y*1.04,tint.z*1.08);
        flux*=0.76+1.4*flare;
    }
    return tint*flux*edge*((fast?0.38:0.18)+(fast?0.62:0.82)*density)*sq(sq(shift))*p[12];
}
// A two-sided, collimated hollow sheath. Local beaming uses a radial
// velocity proxy. A prescribed source term, not a GRMHD flow solution.
vec3 jet(vec3 n,float u,float v,float h){
    if(u<=0.009||u>0.36||abs(n.z)<0.90)return vec3(0.0);
    float r=1.0/u,z=r*abs(n.z);
    float ratio=(1.0-n.z*n.z)*r*r/sq(0.59+0.21*pow(z,0.76));
    if(ratio>6.0)return vec3(0.0);
    float adv=z-0.8*p[13];
    float phi=atan2(n.y,n.x);
    float helix=sin(2.0*phi-0.65*adv+0.14*z);
    float knots=noise2(adv*0.56,3.0*helix);
    float profile=exp(-4.0*sq(ratio-0.87-0.2*helix))+0.2*exp(-ratio);
    float beam=0.6/max(0.2,1.0-0.8*clamp(v,-1.0,1.0));
    float power=0.22*sat((z-2.85)*0.64)*profile*(0.5+knots)*sq(beam)*beam*(1.0-exp(-(z-2.0)))*exp(-z/34.0);
    return mix(vec3(0.16,0.42,1.0),vec3(0.84,0.94,1.0),sat(4.0*u))*power*h*r*r;
}
// Source function and bounded absorption in a conical layer.
vec3 gas(float r,float az,float z,float b,float E,float lengthM,float delay, OUT(opacity)){
    float a=p[8],ri=p[9],ro=p[10];
    float omega=1.0/(r*sqrt(r)+a);
    float g=sqrt(max(0.0,1.0-(3.0*sqrt(r)-a)*omega))
            /((1.0-omega*b)*E*sqrt(1.0+a/(r*sqrt(r))));
#ifdef ER_CPU
    if(reading) reading[9]=g;
#endif
#ifdef ER_PACKED
    return plasma(r,az,z,g,omega,lengthM,p[13]-delay,opacity);
#else
    if(p[15]>=4.0)return plasma(r,az,z,g,omega,lengthM,p[13]-delay,opacity);
    float x=log(r/ri);
    float angle=az-omega*p[13]-x*1.6;
    float l=cos(angle),m=sin(angle);
    bool fast=p[19]<1.5;
    float warp=fbm(l*4.0+11.0*x,m*7.0+x*8.0+0.44*z,fast?2:4)-0.5;
    float eddy=fast?0.0:fbm(m*12.0+x*24.0+warp*3.0,l*12.0+x*25.0+z*2.0,4)-0.5;
    float fil=fbm(x*64.0+l*3.4+warp*5.0+eddy*2.3,m*7.8+x*4.0+z*1.2,fast?3:6);
    float knots=fbm(x*14.0+m*3.0,l*5.0+warp,fast?2:4);
    float density=exp((fil-0.5)*4.6+(knots-0.5)*3.4+eddy*1.4);
    float edge=sat((ro-r)/(0.4*ro))*sat(x*14.0);
    float depth=exp(-7.0*sq(z-0.48*warp-0.28*eddy))*edge*density*lengthM/(p[11]*r);
    opacity=1.0-exp(-(fast?0.55:1.2)*depth);
    float flux=pow(ri/r,3.0)*(1.0-sqrt(ri/r))*18.0;
    float heat=pow(max(0.0,flux),0.25)*p[20];
    float shift=p[15]==2.0?g:pow(g,0.36);
    float t=sat(heat*shift*0.91+0.08*fil);
    vec3 color=mix(vec3(1.0,0.215,0.05),vec3(1.0,0.94,0.8),t*t);
    if(p[15]==1.0)color=mix(vec3(1.0,0.15,0.03),vec3(0.48,0.76,1.0),t);
    if(p[15]==2.0)color=mix(vec3(1.0,0.14,0.04),vec3(0.1,0.69,1.0),sat((g-0.55)*1.1));
    return color*p[12]*flux*sq(sq(shift))*(0.11+0.89*density)*edge;
#endif
}
#ifdef ER_TABLE
// Per-pixel transfer function. Cache ray events in order, before opacity.
// Each plane is contiguous over the screen. Long paths take the full solver.
layout(std430,binding=1) buffer Geometry { vec4 events[]; };
layout(location=25) uniform int operation;
layout(std430,binding=6) buffer CacheStats {uint overflowCount;};
int idx,plane,eventCount;
vec3 background,exitRay;
layout(location=26) uniform float longitudeDelta;
float transit(int i){
 if(i<4)return events[idx+8*plane][i];
 return i==4?events[idx].w:events[idx+9*plane].w;
}
void remember(float r,float az,float z,float len,float deltaT){
    if(eventCount<6){
      events[idx+(2+eventCount)*plane]=vec4(r,az,z,len);
      if(eventCount<4)events[idx+8*plane][eventCount]=deltaT;
      else if(eventCount==4)events[idx].w=deltaT;
      else events[idx+9*plane].w=deltaT;
    }
    eventCount++;
}
vec3 turn(vec3 n,float angle);
vec3 replay(vec4 info){
    vec3 c=vec3(0.0);
    float trans=1.0;
    for(int i=0;i<int(info.z);i++){
        vec4 eventData=events[idx+(2+i)*plane];float alpha;
        vec3 src=gas(eventData.x,eventData.y+longitudeDelta,eventData.z,info.x,info.y,eventData.w,transit(i),alpha);
        c+=src*(trans*alpha);
        trans*=1.0-alpha;
        if(trans<0.001)return c;
    }
    if(longitudeDelta!=0.0){
       vec3 d=events[idx+9*plane].rgb;
       if(dot(d,d)>0.5)return c+sky(turn(d,longitudeDelta))*trans;
       return c;
    }
    return c+events[idx+plane].rgb*trans;
}
#endif

// Inverse radius and unit sphere acceleration in Mino time.
// Rotation about the spin axis is split off as an accumulated azimuth.
float radial(float u,float k,float c,float aq){return u*(k+u*(3.0*c-2.0*aq*u));}
vec3 angular(vec3 n,float k,float aa){
    return n*(k-aa-2.0*aa*sq(n.z))+vec3(0.0,0.0,aa*n.z);
}
float drag(float u,float a,float b){
    return -a*u*(2.0-a*b*u)/max(0.00001,1.0-2.0*u+sq(a*u));
}
vec3 turn(vec3 n,float angle){
    float c=cos(angle),s=sin(angle);
    return vec3(n.x*c-n.y*s,n.x*s+n.y*c,n.z);
}
// Positive coordinate lookback per energy-normalized Mino step.
float clockRate(float u,float mu,float a,float b){
    float r2=1.0/max(1e-15,u*u),a2=a*a;
    return (r2+a2)*(r2+a2-a*b)*u*u/max(1e-5,1.0-2.0*u+a2*u*u)+a*b-a2*(1.0-mu*mu);
}
vec3 traceRay(vec3 dir, OUT(status), OUT(bendX), OUT(bendY)){
    float r=p[2],s=sin(p[3]),ct=cos(p[3]),a=p[8],aa=a*a;
    float sigma=r*r+aa*s*s,delta=r*r-2.0*r+aa;
    float A=sq(r*r+aa)-aa*delta*ct*ct;
    // beta is radial velocity relative to the local ZAMO, outward positive.
    float beta=p[21],D=(1.0-beta*dir.x)/sqrt(1.0-beta*beta);
    dir=vec3((dir.x-beta)/(1.0-beta*dir.x),dir.y/D,dir.z/D);
    float L=-sqrt(A/sigma)*ct*dir.y;
    float E=sqrt(delta*sigma/A)+2.0*a*r*L/A;
    float b=L/E, polar=sqrt(sigma)*dir.z/E;
    float q=polar*polar+s*s*(sq(b/ct)-aa);
#ifdef ER_CPU
    if(reading){reading[0]=b;reading[1]=q;reading[2]=sqrt(delta*sigma/A);}
#endif
#ifdef ER_TABLE
    if(operation==1)events[idx]=vec4(b,E*D,0.0,0.0);
#endif
    float k=aa-b*b-q,c=sq(b-a)+q,aq=aa*q;
    float u=1.0/r,v=-dir.x*sqrt(delta*sigma)*u*u/E;
    vec3 n=vec3(ct,0.0,s),w=vec3(-s*polar,-b/ct,ct*polar);
    float spin=p[4],limit=1.0/(1.0+sqrt(1.0-aa));
    float delay=0.0;
    bool delayed=p[22]>0.5;
#ifdef ER_CPU
    if(details)delayed=true;
#endif
    float baseStep=p[14]/sqrt(max(4.0,b*b+q+aa));
#ifdef ER_GREAT_CIRCLE
    float B=sqrt(max(0.0,b*b+q));
    float cv=cos(B*baseStep);
    float sv=B>1e-10?sin(B*baseStep)/B:baseStep;
#endif
    // Split harmonic angular drift and Kerr perturbation. The zero-spin
    // angular subproblem is exact. This experimental mode keeps radial RK4.
    float freq=sqrt(max(0.0,-k));
    float oscC=1.0,oscS=baseStep;
    if(p[23]==2.0 && k<0.0){
        oscC=cos(freq*baseStep);oscS=sin(freq*baseStep)/freq;
    }
    float trans=1.0;
    vec3 rgb=vec3(0.0);
    status=0.0;bendX=0.0;bendY=0.0;
    for(int i=0;i<4096;i++){
#ifdef ER_CPU
        if(reading)reading[5]=i+1;
#endif
        // Classical RK4, using the second order structure to reuse stages.
        // Extra steps close to unstable orbits, at high quality only.
        float hLocal=baseStep;
        if(p[15]>=4.0 && p[19]>1.5 && u>0.19 && abs(v)<0.45)hLocal*=0.5;
        if(delayed && v>0.0 && u<0.08)hLocal=min(hLocal,0.20*u/v);
        if(p[23]==1.0 && u>0.16 && abs(v)<0.36)hLocal=min(hLocal,0.25*baseStep);
        float h=hLocal;
        float h2=h*h,hu=h*v;
        float f1=radial(u,k,c,aq);
        float u2=u+0.5*hu,u3=u2+0.25*h2*f1;
        float f2=radial(u2,k,c,aq),f3=radial(u3,k,c,aq);
        float u4=u+hu+0.5*h2*f2;
        float un=u+hu+(h2/6.0)*(f1+f2+f3);
        float vn=v+(h/6.0)*(f1+2.0*(f2+f3)+radial(u4,k,c,aq));
        vec3 nn=vec3(0.0),wn=vec3(0.0);
        if(p[23]==2.0 && k<0.0 && h==baseStep){
            vec3 impulse=w+angular(n,0.0,aa)*(0.5*h);
            nn=n*oscC+impulse*oscS;
            wn=impulse*oscC+n*(k*oscS)+angular(nn,0.0,aa)*(0.5*h);
        }else{
        vec3 j1=angular(n,k,aa),n2=n+w*(0.5*h);
        vec3 j2=angular(n2,k,aa),j3=angular(n2+j1*(0.25*h2),k,aa);
        nn=n+w*h+(j1+j2+j3)*(h2/6.0);
        wn=w+(j1+(j2+j3)*2.0+angular(n+w*h+j2*(0.5*h2),k,aa))*(h/6.0);
        }
#ifdef ER_GREAT_CIRCLE
        // In Schwarzschild the angular system is a constant-frequency oscillator.
        if(aa==0.0 && h==baseStep){
            nn=n*cv+w*sv;
            wn=w*cv+n*(-B*B*sv);
        }
#endif
#ifdef ER_RESIDUAL
        maxRadial=max(maxRadial,abs(vn*vn-(1.0+un*un*(k+un*(2.0*c-aq*un)))));
        maxNorm=max(maxNorm,abs(sq(nn.x)+sq(nn.y)+sq(nn.z)-1.0));
#endif
        float ds=h/6.0*(drag(u,a,b)+2.0*(drag(u2,a,b)+drag(u3,a,b))+drag(u4,a,b));
#ifndef ER_PACKED
        if(p[15]==5.0)rgb=rgb+jet(turn(normalize(n+nn),spin+0.5*ds),0.5*(u+un),0.5*(v+vn),h)*trans;
#endif
        float dt=0.0;
        if(delayed && un>0.0 && un<limit && (v>0.0 || u>1.0/p[10])){
            float mid=0.5*(u+un)+0.125*h*(v-vn);
            dt=h*(clockRate(u,n.z,a,b)+4.0*clockRate(mid,0.5*(n.z+nn.z),a,b)+clockRate(un,nn.z,a,b))/6.0;
        }
#ifdef ER_CPU
        if(details){
            vec3 xyz=turn(n,spin)*(1.0/u);
            double *dest=pathPoints+4*pathCount++;
            dest[0]=xyz.x;dest[1]=xyz.y;dest[2]=xyz.z;dest[3]=delay;
            details[10]=min(details[10],1.0/u);
            details[11]=max(details[11],abs(vn*vn-(1.0+un*un*(k+un*(2.0*c-aq*un)))));
            if(n.z*nn.z<0.0 && un>0.0){
                float cross=n.z/(n.z-nn.z);
                float hit=1.0/mix(u,un,cross);
                if(hit>=p[9] && hit<=p[10]){
                    if(details[12]==0.0){details[13]=hit;details[16]=delay+cross*dt;}
                    details[12]+=1.0;
                }
            }
        }
#endif
        float H=p[11];
        if(p[12]>0.0 && max(u,un)>1.0/p[10] && min(u,un)<1.0/p[9]
           && min(n.z,nn.z)<H && max(n.z,nn.z)>-H){
            float dz=nn.z-n.z;
            float lo=0.0,hi=1.0;
            if(abs(dz)>1e-10){
                lo=sat((-H-n.z)/dz);hi=sat((H-n.z)/dz);
                if(lo>hi){float tmp=lo;lo=hi;hi=tmp;}
            }
            // Limit the fractional radial distance between gas samples.
            float span=abs(un-u)*(hi-lo)/max(1.0/p[10],min(u,un));
#ifdef ER_PACKED
            const float count=1.0;
#else
            float count=p[19]<1.5?1.0:min(80.0,ceil(p[19]*max(1.0,span*45.0)));
#endif
            for(int j=0;j<int(count);j++){
                float t=mix(lo,hi,(float(j)+0.5)/count);
                float rr=1.0/(mix(u,un,t)+0.5*t*(1.0-t)*h*(v-vn));
                if(rr<p[9]||rr>p[10])continue;
                vec3 pos=mix(n,nn,t);
                float az=atan2(pos.y,pos.x)+spin+t*ds;
#ifdef ER_TABLE
                if(operation==1)remember(rr,az,pos.z/H,h*(hi-lo)*rr*rr/count,delay+t*dt);
#endif
                float alpha;
                vec3 col=gas(rr,az,pos.z/H,b,E*D,h*(hi-lo)*rr*rr/count,p[22]>0.5?delay+t*dt:0.0,alpha);
#ifdef ER_CPU
                if(reading){
                    double power=(col.x+col.y+col.z)*trans*alpha;
                    if(power>reading[8]){
                        reading[8]=power;reading[3]=rr;reading[4]=reading[9];if(details)details[14]=delay+t*dt;
                    }
                }
#endif
                rgb=rgb+col*(trans*alpha);
                trans*=1.0-alpha;
            }
#ifdef ER_TABLE
            if(operation==1 && trans<0.001)trans=0.0;
            if(operation!=1)
#endif
            if(trans<0.001){
#ifdef ER_CPU
                if(!details)
#endif
                {status=2.0;return rgb;}
            }
        }
#ifdef ER_CPU
        if(reading && n.z*nn.z<0)reading[6]+=1.;
#endif
        if(un>=limit){status=-1.0;return rgb;}
        if(un<=0.0){
            float t=sat(u/(u-un));
            vec3 outDir=turn(normalize(mix(n,nn,t)),spin+t*ds);
            status=1.0;bendX=outDir.x;bendY=outDir.y;
            vec3 env=sky(outDir)*(1.0/sq(sq(D)));
#ifdef ER_CPU
            if(details)details[15]=acos(clamp(dir.x*(outDir.x*cos(p[4])+outDir.y*sin(p[4]))*ct+dir.x*outDir.z*s+dir.y*(-outDir.x*sin(p[4])+outDir.y*cos(p[4]))+dir.z*(-s*(outDir.x*cos(p[4])+outDir.y*sin(p[4]))+ct*outDir.z),-1.0,1.0));
#endif
#ifdef ER_TABLE
            if(operation==1){background=env;exitRay=outDir;}
#endif
            return rgb+env*trans;
        }
        delay+=dt;u=un;v=vn;n=nn;w=wn;spin+=ds;
    }
    return rgb;
}
vec3 pixel(int x,int y){
#ifdef ER_TABLE
    plane=int(p[0])*int(p[1]);idx=y*int(p[0])+x;
    background=vec3(0.0);exitRay=vec3(0.0);eventCount=0;
    if(operation==1){for(int j=1;j<10;j++)events[idx+j*plane]=vec4(0.0);}
    if(operation==2){
        vec4 info=events[idx];
        if(info.z<=6.0)return replay(info);
    }
#endif
    float sx=(2.0*(float(x)+p[16])-p[0])/p[1]*p[7];
    float sy=(1.0-2.0*(float(y)+p[17])/p[1])*p[7];
    float yaw=p[5],el=p[6];
    vec3 aim=vec3(-cos(yaw),sin(yaw),0.0)*(cos(el)-sy*sin(el))
            +vec3(sin(yaw),cos(yaw),0.0)*sx+vec3(0.0,0.0,sin(el)+sy*cos(el));
    float state,X,Y;
    vec3 result=traceRay(normalize(aim),state,X,Y);
#ifdef ER_CPU
    if(reading)reading[7]=state;
#endif
#ifdef ER_TABLE
    if(operation==1){if(eventCount>6)atomicAdd(overflowCount,1u);events[idx].z=float(eventCount);events[idx+plane]=vec4(background,0.0);events[idx+9*plane].xyz=exitRay;}
#endif
    return result;
}
