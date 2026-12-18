// EventRay cinematic kernel. Include after the common ray.glsl source.
// Past-directed Mino parameter. v=du/dlambda with u=1/r, so -v = u² dr/dlambda.
float doranD(float u,float v,float E,float L,float a,float C){
    float B=1.0+sq(a*u),W=sqrt(max(0.0,2.0*u*B)),P=B*E-a*L*u*u;
    if(v<=0.0 && P>0.0)return -C*u*u/max(1e-18,P-v)+v/(W+B);
    return (-W*v/B-P)/max(1e-12,B-2.0*u);
}
// Integrate a Gaussian point source over an approximate angular footprint.
// For the film this damps subpixel scintillation without temporal ghosts.
vec3 lights(float x,float y,float scale,float brightness){
    x*=scale;y*=scale;
    uint k=uint(int(floor(x)))+uint(int(floor(y)))*9551u;
    float b=rnd(k);
    if(b<0.81)return vec3(0.0);
    float d=sq(x-floor(x)-0.22-0.56*rnd(k+87u))+sq(y-floor(y)-0.22-0.56*rnd(k+4u));
    float sigma=min(0.12,scale*min(0.0027,p[7]/p[1])*0.84);
    float width=1.0+420.0*sigma*sigma;
    float star=exp(-d*420.0/width)/width+0.038*exp(-d*53.0);
    return mix(vec3(0.47,0.66,1.0),vec3(1.0,0.79,0.53),rnd(k+2u))*star*brightness*exp((b-1.0)*24.0);
}
vec3 firmament(vec3 n){
    // A fixed celestial sphere sampled only in the escaped photon direction.
    float x=n.x,y=n.y,z=n.z;
    float u=0.91*x+0.38*y-0.14*z;
    float v=0.78*z-0.2*x+0.56*y;
    float b=0.69*y-0.68*z-0.23*x;
    // Two non-parallel dust lanes in the fixed asymptotic sky.
    float raw=fbm(5.0*u+2.3*b,6.0*v+0.7*x,5)-0.5;
    float drift=fbm(17.0*x+6.0*z+1.8*raw,14.0*y-15.0*z+2.0*raw,5)-0.5;
    float fleck=fbm(93.0*u+23.0*b+3.0*raw,130.0*v+4.0*drift,4)-0.5;
    float band=b+raw*0.17+drift*0.08;
    float haze=exp(-4.7*abs(band));
    float fog=exp(1.85*raw+1.6*drift+1.4*fleck)*haze;
    float dust=1.0-0.94*exp(-abs(band+0.08*drift+0.06*fleck)*16.0);
    float blue=0.5+0.5*sin(3.8*x+1.7*y+2.4*drift);
    vec3 tone=mix(vec3(1.0,0.58,0.27),vec3(0.27,0.54,1.0),sat(blue+0.2*raw));
    vec3 field=lights(x,y,25.0,4.1)*sq(z)+lights(y,z,25.0,4.1)*sq(x)+lights(z,x,25.0,4.1)*sq(y);
    field=field+lights(x,y,62.0,1.6)*sq(z)+lights(y,z,62.0,1.6)*sq(x)+lights(z,x,62.0,1.6)*sq(y);
    vec3 embers=lights(x,y,139.0,0.72)*sq(z)+lights(y,z,139.0,0.72)*sq(x)+lights(z,x,139.0,0.72)*sq(y);
    // The stellar nursery is fixed on the sky, including before the turn.
    float ridge=z-0.29*x+0.37*y;
    float thread=fbm(11.0*y+3.4*drift,15.0*z+6.0*x+1.7*raw,5)-0.5;
    float tendril=fbm(98.0*y+4.2*thread,127.0*z+3.5*drift,4)-0.5;
    float cloud=exp(-6.0*abs(ridge+0.16*thread+0.05*drift))*sq(max(0.0,x));
    float strand=cloud*exp(2.65*thread+1.95*drift+1.41*tendril);
    float cut=0.07+0.93*sat(abs(ridge+0.07*thread+0.047*tendril)*24.0);
    vec3 dustColor=mix(vec3(0.20,0.46,1.0),vec3(1.0,0.64,0.41),sat(0.33+1.3*thread+0.5*y));
    return (field+embers)*(0.78+1.6*haze+6.0*cloud)+tone*(0.00065+0.051*fog*dust)+dustColor*(0.52*strand*cut)+vec3(0.0006,0.0013,0.0024);
}
// Optically integrated, thin disk. Evaluate the column at an interpolated
// equatorial crossing, replacing a moving stack of point samples for film.
vec3 columnGas(float r,float az,float t,float g,float grazing,OUT(alpha)){
    float a=p[8],ratio=p[9]/r,U=log(r/p[9]);
    float edge=sat(14.0*U)*sat((p[10]-r)/(p[10]*0.32));
    float phase=(t-148.0)/(r*sqrt(r)+a);
    float phi=az-phase+1.1*U;
    float x=cos(phi),y=sin(phi);
    float p1=az-0.015*t+0.11*U;
    float cloud=fbm(4.7*x+6.1*U,4.7*y-7.0*U,4)-0.5;
    float wave=fbm(13.0*cos(p1)+12.0*U+1.4*cloud,13.0*sin(p1)-6.1*U,4)-0.5;
    float edgeFlow=fbm(29.0*x+22.0*U+3.0*cloud,29.0*y+26.0*U+1.7*wave,4)-0.5;
    float swirl=U+0.083*cloud+0.043*wave+0.026*edgeFlow+0.019*sin(phi*4.0+9.0*U);
    float knots=fbm(37.0*swirl+1.5*x,4.0*y+5.0*U+0.34*phase,5)-0.5;
    float foam=fbm(91.0*swirl+1.9*knots,15.0*y+5.0*swirl-3.0*x,4)-0.5;
    float braid=fbm(61.0*cos(p1)+4.0*U+0.67*edgeFlow,61.0*sin(p1)+8.0*U+wave,3)-0.5;
    float hot=exp(-12.0*(1.0-cos(phi+0.6))-sq((r-6.7)/0.69))
      +0.65*exp(-16.0*(1.0-cos(phi-2.0))-sq((r-11.2)/1.1));
    float tuft=fbm(22.0*cos(p1)+13.0*U+2.7*knots,22.0*sin(p1)+15.0*U+3.0*wave,4)-0.5;
    float fil=fbm(106.0*swirl+3.0*edgeFlow,8.0*x+5.0*y+0.6*tuft+U,3)-0.5;
    float heat=1.75*cloud+1.69*wave+1.63*edgeFlow+2.15*knots+1.45*foam+1.35*braid+0.74*hot+1.85*tuft+1.21*fil;
    float density=exp(heat);
    float depth=edge*density*0.98/max(0.065,grazing);
    alpha=1.0-exp(-depth);
    float flux=17.8*ratio*ratio*ratio*(1.0-sqrt(ratio));
    float shift=pow(g,0.29);
    float T=4950.0*pow(max(0.001,flux),0.18)*shift*clamp(1.0+0.23*heat,0.61,1.46);
    vec3 tint=thermal(T);
    return vec3(1.0,0.91*tint.y,0.88*tint.z)*flux*edge*(0.12+0.82*density)*(0.89+hot)*sq(sq(shift))*p[12];
}
vec3 journey(vec3 direction){
    float r=p[2],m=sin(p[3]),s=cos(p[3]),a=p[8],a2=a*a;
    float B=r*r+a2,S=r*r+a2*m*m,W=sqrt(2.0*r*B),A=sqrt(2.0*r/S);
    float E=1.0+A*direction.x,L=a*s*s*A*direction.x-sqrt(B)*s*direction.y;
    float polar=sqrt(S)*direction.z,aa=a2*E*E;
    float Q=polar*polar+m*m*(sq(L/s)-aa),C=polar*polar+sq(L/s-a*E*s);
    float k=aa-L*L-Q,aq=a2*Q;
    float u=1.0/r,v=-(W+sqrt(S*B)*direction.x+a*W*s*direction.y/sqrt(B))*u*u;
    vec3 n=vec3(s,0.0,m),w=vec3(-m*polar,-L/s,s*polar);
    float rp=1.0+sqrt(1.0-a2),limit=1.0/rp;
    float psi=0.0,time=p[13],trans=1.0;
    vec3 rgb=vec3(0.0);
#ifdef ER_CPU
    diag[0]=E;diag[1]=L;diag[2]=Q;diag[3]=v;diag[4]=-1;
#endif
    if(E<=0.0 || (r<=rp && (2.0*rp*E-a*L<=0.0||v>=0.0)))return rgb;
    bool distant=false;
    float base=p[14]*(r<2.2?0.72+0.28*sat((r-1.2)):1.0)/sqrt(max(0.09,L*L+Q+aa+0.12*E*E));
    for(int i=0;i<4096;i++){
        float h=base;
        // At escape the Doran azimuth rate contains a square-root tail.
        // Switch to BL well beyond the source and add the remaining radial
        // angle analytically once. Integrated series through u^(9/2).
        if(!distant && v<0.0 && u<=min(0.04,1.0/p[10])){
            distant=true;
            psi+=a*sqrt(2.0*u)*u*(2.0/3.0+u*(0.8+u*((8.0-3.0*a2)/7.0+u*(16.0-10.0*a2)/9.0)));
        }
        if(distant)h=min(h,0.025/max(0.01,-v));
        if(v>0.0 && u<0.12)h=min(h,0.22*u/v);
        if(abs(v)<0.19*E && u>0.15)h*=0.6;
        // Limit outward steps as long as there may be disk between us and the sky.
        if(v<0.0 && u>1.0/p[10])h=min(h,0.2*u/(-v));
        float h2=h*h;
        float f1=radial(u,k,C,aq);
        float u2=u+0.5*h*v,u3=u2+0.25*h2*f1;
        float f2=radial(u2,k,C,aq),f3=radial(u3,k,C,aq);
        float u4=u+h*v+0.5*h2*f2;
        float un=u+h*v+(h2/6.0)*(f1+f2+f3);
        float vn=v+h/6.0*(f1+2.0*(f2+f3)+radial(u4,k,C,aq));
        vec3 j1=angular(n,k,aa),n2=n+w*(0.5*h);
        vec3 j2=angular(n2,k,aa),j3=angular(n2+j1*(0.25*h2),k,aa);
        vec3 nn=n+w*h+(j1+j2+j3)*(h2/6.0);
        vec3 wn=w+(j1+(j2+j3)*2.0+angular(n+w*h+j2*(0.5*h2),k,aa))*(h/6.0);
#ifdef ER_CPU
        diag[5]=i+1;
        diag[6]=max(diag[6],abs(vn*vn-(E*E+un*un*(k+un*(2.0*C-aq*un)))));
        diag[7]=max(diag[7],abs(sq(nn.x)+sq(nn.y)+sq(nn.z)-1.0));
#endif
        // Outside, only an inward past branch crossing the horizon is lost.
        // Inside, outgoing past rays from this exterior must cross it freely.
        if((u<limit && un>=limit)||(u>=limit && vn>0.0))return rgb;
        float mid=0.5*(u+un)+0.125*h*(v-vn),vm=1.5*(un-u)/h-0.25*(v+vn);
        float d=doranD(mid,vm,E,L,a,C);
        float azimuth=a*(E+d)*h;
        float dt=0.0;
        if(distant){
            float hu=h;
            float um=mid;
            if(un<0.0){
                hu=h*u/(u-un);
                um=0.5*u;
            }
            azimuth=a*um*(a*L*um-2.0*E)*hu/(1.0-2.0*um+a2*um*um);
        }
        if(v>0.0||u>1.0/p[10]){
            float mu=0.5*(n.z+nn.z);
            dt=h*((1.0/max(1e-12,mid*mid)+a2)*d-a*(L-a*E*(1.0-mu*mu)));
            if(p[19]>2.5 && un>0.0){
                float d0=doranD(u,v,E,L,a,C),d1=doranD(un,vn,E,L,a,C);
                azimuth=a*h*(E+(d0+4.0*d+d1)/6.0);
                float dt0=(1.0/(u*u)+a2)*d0-a*(L-a*E*(1.0-n.z*n.z));
                float dt1=(1.0/(un*un)+a2)*d1-a*(L-a*E*(1.0-nn.z*nn.z));
                dt=(4.0*dt+h*(dt0+dt1))/6.0;
            }
        }
        float H=p[11];
        if(p[23]>0.5){
            if((n.z>0.0)!=(nn.z>0.0) && max(u,un)>1.0/p[10] && min(u,un)<1.0/p[9]){
                float f=sat(n.z/(n.z-nn.z));
                f=sat(f+0.5*h*f*(1.0-f)*(w.z-wn.z)/(n.z-nn.z));
                float rr=1.0/(mix(u,un,f)+0.5*f*(1.0-f)*h*(v-vn));
                if(rr>=p[9] && rr<=p[10]){
                    vec3 pos=mix(n,nn,f)+(w+wn*(-1.0))*(0.5*h*f*(1.0-f));
                    float om=1.0/(rr*sqrt(rr)+a);
                    float g=sqrt(max(0.0,1.0-(3.0*sqrt(rr)-a)*om))/((E-om*L)*sqrt(1.0+a/(rr*sqrt(rr))));
                    float az=atan2(pos.y,pos.x)+psi+f*azimuth;
                    float alpha;
                    vec3 col=columnGas(rr,az,time+dt*f,g,sqrt(max(0.0,Q))*g/rr,alpha);
                    rgb=rgb+col*(alpha*trans);
                    trans*=1.0-alpha;
#ifdef ER_CPU
                    if(diag[11]==0.0){diag[11]=rr;diag[12]=p[13]-time-dt*f;diag[13]=g;}
#endif
                }
            }
        }else if(max(u,un)>1.0/p[10] && min(u,un)<1.0/p[9] && min(n.z,nn.z)<H && max(n.z,nn.z)>-H){
            float dz=nn.z-n.z;
            float lo=0.0,hi=1.0;
            if(abs(dz)>1e-12){
                lo=sat((-H-n.z)/dz);hi=sat((H-n.z)/dz);
                if(lo>hi){float tmp=lo;lo=hi;hi=tmp;}
            }
            float span=abs(un-u)*(hi-lo)/max(1.0/p[10],min(u,un));
            float count=p[19]<1.5?1.0:min(48.0,ceil(p[19]*max(1.0,span*(p[19]>2.5?35.0:10.0))));
            for(int j=0;j<int(count);j++){
                float f=mix(lo,hi,(float(j)+0.5)/count);
                float rr=1.0/(mix(u,un,f)+0.5*f*(1.0-f)*h*(v-vn));
                if(rr<p[9]||rr>p[10])continue;
                vec3 pos=mix(n,nn,f);
                float az=atan2(pos.y,pos.x)+psi+f*azimuth;
                float om=1.0/(rr*sqrt(rr)+a);
                float g=sqrt(max(0.0,1.0-(3.0*sqrt(rr)-a)*om))/((E-om*L)*sqrt(1.0+a/(rr*sqrt(rr))));
                float alpha;
                float len=h*(hi-lo)*rr*rr/count;
                vec3 col=plasma(rr,az,pos.z/H,g,om,len,time+dt*f,alpha);
                if(p[21]>0.5)col=col*pow(g,3.02);
                rgb=rgb+col*(alpha*trans);
                trans*=1.0-alpha;
#ifdef ER_CPU
                if(diag[11]==0.0){diag[11]=rr;diag[12]=p[13]-time-dt*f;diag[13]=g;}
#endif
            }
        }
#ifndef ER_CPU
        if(trans<0.001)return rgb;
#endif
        if(un<=0.0){
            float f=sat(u/(u-un));
            vec3 tip=mix(n,nn,f)+(w+wn*(-1.0))*(0.5*h*f*(1.0-f));
            vec3 outDir=turn(normalize(tip),psi+(distant?azimuth:f*azimuth));
#ifdef ER_CPU
            diag[4]=1;diag[8]=outDir.x;diag[9]=outDir.y;diag[10]=outDir.z;
#endif
            float boost=1.0/sq(E*E);
            return rgb+firmament(outDir)*(p[18]*trans*boost);
        }
        psi+=azimuth;time+=dt;u=un;v=vn;n=nn;w=wn;
    }
#ifdef ER_CPU
    diag[4]=0;
#endif
    return rgb;
}
vec3 framePixel(int x,int y){
    float sx=(2.0*(float(x)+p[16])-p[0])/p[1]*p[7];
    float sy=(1.0-2.0*(float(y)+p[17])/p[1])*p[7];
    float yaw=p[5],el=p[6],roll=p[4];
    float xx=sx*cos(roll)-sy*sin(roll),yy=sx*sin(roll)+sy*cos(roll);
    vec3 aim=vec3(-cos(yaw),sin(yaw),0.0)*(cos(el)-yy*sin(el))
            +vec3(sin(yaw),cos(yaw),0.0)*xx+vec3(0.0,0.0,sin(el)+yy*cos(el));
    return journey(normalize(aim));
}
