// Distance in R_star. Image plane looks down +z toward origin. t is edit time.
float hash3(vec3 q){
 uvec3 h=uvec3(ivec3(q))*uvec3(1597334677u,3812015801u,2798796415u);
 uint s=(h.x^h.y^h.z)*1664525u+1013904223u;
 s=(s^(s>>16u))*2246822519u;
 return float(s^(s>>13u))*2.32830644e-10;
}
layout(binding=4) uniform sampler3D lattice;
float field(vec3 x){
 vec3 b=floor(x),f=fract(x); f=f*f*(3.-2.*f);
 return textureLod(lattice,(b+f+.5)/128.,0.).r;
}
const mat3 R=mat3(.0,.8,.6,-.8,.36,-.48,-.6,-.48,.64);
float plasma(vec3 x){
 float f=0.,amp=.5;
 for(int i=0;i<6;i++){f+=amp*field(x);x=R*x*2.09+3.8;amp*=.53;}
 return f;
}
float stars(vec2 pos,float pitch,float seed){
 vec2 b=floor(pos*pitch);float f=hash3(vec3(b,seed));
 if(f<.92)return 0.;
 vec2 delta=fract(pos*pitch)-.16-.68*vec2(hash3(vec3(b,2.+seed)),hash3(vec3(b,seed+1.)));
 return (.1+.9*pow(f,100.))*exp(-dot(delta,delta)*1500.);
}
vec3 pixel(int ix,int iy){
 float t=p[2],a=p[0]/p[1];
 vec2 uv=(vec2(ix,iy)+.5-.5*vec2(p[0],p[1]))/p[1];
 vec2 xy=uv/.248;
 float r=length(xy),angle=atan(xy.y,xy.x);
 float front=smoothstep(1.35,2.,t)*p[6];
 float dt=max(t-2.,0.)*p[3],expansion=1.+dt;
 float flash=step(2.,t)*exp(-dt*5.);
 vec3 sky=vec3(.71,.82,1.)*(.56*stars(uv,19.,8.)+.17*stars(uv,64.,11.));
 float granule=0.;
 vec3 intensity=sky;
 if(r<1.12){
   vec3 v=normalize(vec3(xy,sqrt(max(.000001,1.-r*r))));
   vec3 u=v*3.7+vec3(.014*t,.013*t,.03*front);
   float clump=plasma(u);
   vec3 warp=vec3(clump,plasma(u.yzx+3.),plasma(u.xzy-4.));
   vec3 swirls=u*2.7+3.1*warp;
   float grain=plasma(swirls+front*.44);
   float detail=plasma(swirls*5.+grain*2.);
   granule=clump*.43+grain*.37+detail*.2;
   float rim=1.+(clump-.5)*.037;
   float mu=sqrt(max(0.,1.-r*r));
   float heat=clamp(1.+(granule-.53)*2.+.29*front*grain,.55,1.75);
   float temp=3650.*heat;
   vec3 surface=spectrum(temp)*pow(heat,4.)*(.48+.52*mu);
   intensity=mix(sky,surface,1.-smoothstep(rim-.002,rim+.002,r));
 }
 if(t>=2.){
   float rb=r/expansion;
   if(rb<1.68){
     float zmax=sqrt(1.68*1.68-rb*rb);
     int steps=int(p[4]);
     float dz=2.*zmax/float(steps);
     float stretch=1.-1./expansion;
     float tau0=12./(expansion*expansion);
     vec3 col=sky;
     for(int j=0;j<steps;j++){
       vec3 q=vec3(xy/expansion,(float(j)+.5)*dz-zmax);
       float l=length(q);
       if(l>1.67)continue;
       
       vec3 n=q/sqrt(.015+l*l);
       vec3 flow=R*n;
       float knots=field(flow*4.62);
       float plume=field(n*9.5+2.*knots);
       float outer=1.+stretch*(.19*n.x-.12*n.y+.45*(knots-.5)+.27*(plume-.5));
       if(l>outer+.21)continue;
       vec3 advected=mix(R*q,flow,.56)*11.+vec3(l*2.+knots*1.45,plume*1.26,stretch*.77);
       advected+=.86*vec3(field(advected),field(advected.yzx),field(advected.zxy));
       float f=plasma(advected);
       float filament=plasma(advected*3.6+2.1*f);
       float density=exp(7.6*(f-.54)+4.8*(filament-.53));
       float shell=(l-outer-(f-.5)*.12)/.067;
       float weight=.36*exp(-l*l*3.7)+.92*exp(-shell*shell);
       float optical=tau0*density*weight*dz*(1.-smoothstep(.105,.21,l-outer))*(1.-smoothstep(1.51,1.67,l));
       float temp=(2350.+(10900.+flash*86000.)/expansion)*(1.55-.69*l)*(.24+1.2*filament+.3*plume);
       float light=(.06+.53*exp(-shell*shell*.5)+flash*14.+3.8*exp(-l*l*17.))*(.06+filament*1.14);
       vec3 source=spectrum(temp)*light*pow(max(.14,density),.51);
       vec3 scatter=spectrum(9600.)*(.48+.48*n.z*n.z)*(.11+flash);
       col=fused(col,mix(source,scatter,.19),optical);
     }
     intensity=col;
   }
 }
 if(p[5]>.5)return intensity;
 // Lens and display treatments, excluded from the radiance pass.
 float dust=plasma(vec3(cos(angle)*8.,sin(angle)*8.,.055*r));
 float halo=exp(-abs(r-expansion)*2.7/expansion);
 intensity+=spectrum(3300.+flash*26000.)*(.074+.046*front+.44*flash)*halo*(.33+1.55*dust);
 intensity+=vec3(.63,.78,1.)*flash*(3.1*exp(-r*r*.28)+.47*exp(-abs(xy.y)*23.));
 intensity*=mix(vec3(1.,.66,.37),vec3(1.08,.94,.89),smoothstep(1.97,2.13,t));
 intensity*=.83+.09*front;
 return pow(max(vec3(0),1.-exp(-intensity)),vec3(.455));
}
