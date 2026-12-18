#ifndef ER_CPU
layout(binding=2)uniform sampler3D evolution;
layout(binding=3)uniform sampler2D planckTable;
vec3 physicalField(float az,float u,float t){
    if(t< -160.0 || t>416.0)return vec3(1.0,0.0,0.0);
    vec4 q=textureLod(evolution,vec3(az,u,((t+160.0)*0.5+0.5)/289.0),0.0);
    return vec3(q.x,q.w,q.z+0.42*q.y);
}
vec3 lookup(float T){
    float u=clamp((T-500.0)*(4096.0/47500.0),0.0,4096.0);
    return textureLod(planckTable,vec2((u+0.5)/4097.0,0.5),0.0).rgb;
}
#endif
vec3 lightSource(float T,float g){
    float observed=T*g;
#ifdef ER_CPU
    if(p[22]<0.5)return eventSpectrum(T,g);
#elif defined(EXACT_SPECTRUM)
    return eventSpectrum(T,g);
#endif
    if(observed<500.0 || observed>48000.0)return eventSpectrum(T,g);
    return lookup(observed);
}
// Piecewise constant source through a finite-height stratified slab.
// In-scattered light is omitted. Time is the Doran emission coordinate.
vec3 slab(float r,float az,float t,float g,float grazing,float slope,float twist,float clockRate,OUT(alpha)){
    float a=p[8];
    float depth=p[11]*r/max(0.075,grazing);
    float shift=p[21]>0.5?g:pow(g,0.42);
    int count=p[19]>4.5?5:(p[19]>2.5?3:1);
    vec3 c=vec3(0.0);
    float remain=1.0;
    for(int layer=0;layer<count;layer++){
        float z=(2.0*float(layer)+1.0)/float(count)-1.0;
        float rr=r+depth*z*slope;
        if(rr<p[9]||rr>p[10])continue;
        float ratio=p[9]/rr;
        float edge=sat(15.0*(1.0-ratio))*sat((p[10]-rr)/(p[10]*0.27));
        float radialFlux=17.8*ratio*ratio*ratio*(1.0-sqrt(ratio));
        float phi=az+depth*z*twist,te=t+depth*z*clockRate;
        float u=log(rr/p[9]);
        float om=1.0/(rr*sqrt(rr)+a);
        vec3 field=physicalField(phi*0.15915494309189535,u/log(p[10]/p[9]),te);
        // Finer structure below grid scale. Two fading shear frames bound winding.
        float phase=te*0.024;
        float fractPhase=phase-floor(phase);
        float angle=phi-fractPhase*(om/0.024);
        float alt=angle+om/0.024;
        float bend=0.045*field.z+0.22*field.y;
        float e1=fbm(9.0*cos(angle)+16.0*u+0.65*z,8.0*sin(angle)-5.0*u+z,4);
        float e2=fbm(9.0*cos(alt)+16.0*u+0.65*z,8.0*sin(alt)-5.0*u+z,4);
        float eddy=mix(e1,e2,fractPhase*fractPhase*(3.0-2.0*fractPhase))-0.5;
        float ridge=u+0.078*eddy+0.056*bend+0.012*sin(phi*6.0+u*8.0-0.081*te);
        float grain=fbm(43.0*ridge+3.0*cos(phi)+1.1*z,11.0*sin(phi-0.018*te)+3.0*u+2.2*eddy,4)-0.5;
        float filament=fbm(128.0*ridge+2.7*grain,17.0*cos(phi-0.021*te)+16.0*u+z,3)-0.5;
        float lace=fbm(68.0*cos(phi-0.027*te)+27.0*u+3.0*eddy,71.0*sin(phi-0.027*te)+45.0*ridge+0.71*field.z+2.3*z,4)-0.5;
        float rho=max(0.01,field.x);
        float sheet=exp(-2.1*sq(z-0.13*field.y));
        float tau=1.24*edge*rho*sheet*exp(1.40*eddy+1.27*grain)/(max(0.08,grazing)*float(count));
        float w=1.0-exp(-tau);
        float heat=1.04*field.y+0.10*log(rho)+0.036*abs(field.z)+0.47*eddy+0.52*grain+0.31*filament+0.40*lace-0.062*z*z;
        float temp=5930.0*pow(max(0.001,radialFlux),0.205)*exp(clamp(heat,-0.53,0.57));
        vec3 source=lightSource(temp,shift);
        if(p[21]<0.5){
            float power=0.214*source.x+0.707*source.y+0.079*source.z;
            source=mix(source,vec3(power),0.32);
            float hot=sat((temp*shift-3900.0)/5600.0);
            source=vec3(source.x*(1.34-0.30*hot),source.y*(0.67+0.23*hot),source.z*(0.32+0.43*hot));
        }
        c=c+source*(w*remain);
        remain*=1.0-w;
    }
    alpha=1.0-remain;
    return c*(p[12]/max(1.e-7,alpha));
}
