#version 430
// One source footprint covers a 4-by-4 block for exactly 4x magnification
// with centered, non-jittered samples. Border invocations clamp and clip.
layout(local_size_x=16,local_size_y=8) in;
layout(location=0) uniform float a[16];
layout(std430,binding=2) readonly buffer Low { uint low[]; };
layout(std430,binding=4) writeonly buffer Output { uint result[]; };
vec3 tap(ivec2 xy,ivec2 size){
    xy=clamp(xy,ivec2(0),size-1);
    return unpackUnorm4x8(low[xy.y*size.x+xy.x]).rgb;
}
void main(){
    ivec2 xy=ivec2(gl_GlobalInvocationID.xy)-1;
    ivec2 src=ivec2(a[0],a[1]),size=ivec2(a[2],a[3]);
    if(any(greaterThanEqual(xy,src)))return;
    vec3 p=tap(xy,src),q=tap(xy+ivec2(1,0),src);
    vec3 r=tap(xy+ivec2(0,1),src),s=tap(xy+1,src);
    vec3 lo=min(min(p,q),min(r,s)),hi=max(max(p,q),max(r,s));
    vec3 range=hi-lo;
    float k=0.18*smoothstep(0.04,0.44,max(max(range.x,range.y),range.z));
    for(int j=0;j<4;j++){
        int y=xy.y*4+2+j;
        if(y<0 || y>=size.y)continue;
        float fy=0.125+0.25*j;
        vec3 u=mix(p,r,fy),v=mix(q,s,fy);
        for(int i=0;i<4;i++){
            int x=xy.x*4+2+i;
            if(x<0 || x>=size.x)continue;
            vec3 c=mix(u,v,0.125+0.25*i);
            result[y*size.x+x]=packUnorm4x8(vec4(clamp(c+(c-0.5*(lo+hi))*k,lo,hi),1.0));
        }
    }
}
