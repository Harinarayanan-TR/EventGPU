#version 430
layout(local_size_x=16,local_size_y=8) in;
layout(location=0) uniform float a[16];
layout(std430,binding=2) readonly buffer Low { uint low[]; };
layout(std430,binding=3) readonly buffer Past { uint past[]; };
layout(std430,binding=4) writeonly buffer Output { uint outputRGB[]; };

vec3 tap(ivec2 p,ivec2 dims,bool second) {
    ivec2 xy=clamp(p,ivec2(0),dims-1);
    int i=xy.y*dims.x+xy.x;
    return unpackUnorm4x8(second?past[i]:low[i]).rgb;
}
vec3 gatherRGB(vec2 pos,ivec2 dims,bool second,out vec3 lo,out vec3 hi){
    ivec2 xy=ivec2(floor(pos));vec2 f=fract(pos);
    vec3 p=tap(xy,dims,second),q=tap(xy+ivec2(1,0),dims,second);
    vec3 r=tap(xy+ivec2(0,1),dims,second),s=tap(xy+1,dims,second);
    lo=min(min(p,q),min(r,s));hi=max(max(p,q),max(r,s));
    return mix(mix(p,q,f.x),mix(r,s,f.x),f.y);
}
// Map an output direction to another pinhole at the very same observation event.
vec2 project(vec2 uv,float yaw,float pitch,float tangent,vec2 dims){
    vec3 ray=vec3(-cos(a[7]),sin(a[7]),0.0)*(cos(a[8])-uv.y*sin(a[8]))
            +vec3(sin(a[7]),cos(a[7]),0.0)*uv.x+vec3(0.,0.,sin(a[8])+uv.y*cos(a[8]));
    float horizontal=dot(ray.xy,vec2(-cos(yaw),sin(yaw)));
    float depth=horizontal*cos(pitch)+ray.z*sin(pitch);
    vec2 screen=vec2(dot(ray.xy,vec2(sin(yaw),cos(yaw))),horizontal*sin(pitch)-ray.z*cos(pitch));
    return 0.5*(dims+screen*dims.y/(max(0.01,depth)*tangent))-0.5;
}
vec4 cubic(float t){
    float v=t*t,u=v*t;
    return vec4(-0.5*t+v-0.5*u,1.-2.5*v+1.5*u,0.5*t+2.*v-1.5*u,-0.5*v+0.5*u);
}
void main(){
    ivec2 xy=ivec2(gl_GlobalInvocationID.xy);
    ivec2 src=ivec2(a[0],a[1]),dims=ivec2(a[2],a[3]);
    if(any(greaterThanEqual(xy,dims)))return;
    vec2 p=vec2(xy)+0.5;
    vec2 ray=(2.0*p-vec2(dims))*vec2(1.,-1.)*(a[9]/float(dims.y));
    int mode=int(a[4]);
    vec2 uv=p*vec2(src)/vec2(dims)-vec2(a[5],a[6]);
    if(mode==3)uv=project(ray,a[13],a[14],a[15],vec2(src));
    vec3 lo,hi;
    vec3 col=gatherRGB(uv,src,false,lo,hi);
    if(mode==1||mode==2){
        // Bounded local contrast. Strongest on edges, no overshoot across the shadow.
        float span=max(max(hi.x-lo.x,hi.y-lo.y),hi.z-lo.z);
        col=clamp(col+(col-0.5*(lo+hi))*(0.18*smoothstep(0.04,0.44,span)),lo,hi);
    }
    if(mode==5){
        // Stationary accumulation only. Signed lobes recover contrast. Limit
        // each spatial estimate to its four surrounding rays, then average.
        vec4 wx=cubic(fract(uv.x)),wy=cubic(fract(uv.y));
        ivec2 start=ivec2(floor(uv))-1;
        vec3 value=vec3(0.);
        for(int y=0;y<4;y++)for(int x=0;x<4;x++){
            value+=tap(start+ivec2(x,y),src,false)*wx[x]*wy[y];
        }
        col=clamp(value,lo,hi);
        if(a[10]>0.)col=mix(col,tap(xy,dims,true),a[10]);
    }
    if(mode==2||mode==3){
        vec2 old=project(ray,a[10],a[11],a[12],vec2(dims));
        vec3 hmin,hmax;
        vec3 history=gatherRGB(old,dims,true,hmin,hmax);
        bool valid=all(greaterThanEqual(old,vec2(0.)))&&all(lessThan(old,vec2(dims-1)));
        if(mode==2&&valid){
            vec3 bounded=clamp(history,lo-0.02,hi+0.02);
            float rejection=length(bounded-history);
            float confidence=1.0-smoothstep(0.02,0.21,rejection);
            // History retains subpixel structure only within the measured footprint.
            col=mix(col,bounded,0.72*confidence);
        }else if(mode==3&&valid){
            bool covered=all(greaterThanEqual(uv,vec2(0.)))&&all(lessThan(uv,vec2(src-1)));
            float weight=0.5*(1.0-smoothstep(0.24,0.56,length(history-col)));
            col=mix(col,history,covered?weight:1.0);
        }
    }
    outputRGB[xy.y*dims.x+xy.x]=packUnorm4x8(vec4(col,1.0));
}
