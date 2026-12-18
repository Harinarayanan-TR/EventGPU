// CPU and EGL translations share the native EventRay vector and dispatch API.
#include "../native/engine.cpp"
#include <fstream>
#include <array>
extern "C" {
void glGenTextures(int,unsigned*);
void glActiveTexture(unsigned);
void glBindTexture(unsigned,unsigned);
void glTexParameteri(unsigned,unsigned,int);
void glTexImage3D(unsigned,int,int,int,int,int,int,unsigned,unsigned,const void*);
void glTexImage2D(unsigned,int,int,int,int,int,unsigned,unsigned,const void*);
}
static const float *fieldData=nullptr,*tableData=nullptr;
static thread_local double *diag;
static vec3 physicalField(double s,double u,double t){
    if(t < -160 || t>416)return vec3(1.,0.,0.);
    double x=(s-floor(s))*384-.5,y=clamp(u*128-.5,0.,127.),z=(t+160)*.5;
    int ix=floor(x),iy=floor(y),iz=floor(z);
    x-=ix;y-=iy;z-=iz;
    double q[4]={};
    for(int k=0;k<8;k++){
        int a=k&1,b=(k>>1)&1,c=k>>2;
        double weight=(a?x:1-x)*(b?y:1-y)*(c?z:1-z);
        int addr=((min(288,iz+c)*128+min(127,iy+b))*384+(ix+a+384)%384)*4;
        for(int j=0;j<4;j++)q[j]+=fieldData[addr+j]*weight;
    }
    return vec3(q[0],q[3],q[2]+.42*q[1]);
}
static vec3 lookup(double T){
    double x=clamp((T-500.)*(4096./47500.),0.,4096.);
    int i=min(4095,int(x));
    auto q=tableData+3*i;
    return mix(vec3(q[0],q[1],q[2]),vec3(q[3],q[4],q[5]),x-i);
}
#define OUT(name) double &name
#define float double
#include "thermal.glsl"
#include "raw.glsl"
#include "flight.glsl"
#undef float
#undef OUT
extern "C" int init4(const char* shader,int shape,const float* field,const void* half,const float* lut){
    fieldData=field;tableData=lut;
    if(!shader)return 1;
    gpu.shape=shape;
    if(!gpu.init(shader))return 0;
    unsigned ids[2];glGenTextures(2,ids);
    for(int i=0;i<2;i++){
        unsigned mode=i?0x0de1:0x806f;
        glActiveTexture(0x84c0+2+i);
        glBindTexture(mode,ids[i]);
        glTexParameteri(mode,0x2801,0x2601);
        glTexParameteri(mode,0x2800,0x2601);
        glTexParameteri(mode,0x2802,i?0x812f:0x2901);
        glTexParameteri(mode,0x2803,0x812f);
        if(!i){
            glTexParameteri(mode,0x8072,0x812f);
            glTexImage3D(mode,0,0x881a,384,128,289,0,0x1908,0x140b,half);
        }else glTexImage2D(mode,0,0x8815,4097,1,0,0x1907,0x1406,lut);
    }
    return glGetError()==0;
}
extern "C" void probe4(double* args,int x,int y,double* out){
    p=args;diag=out;fill(out,out+17,0.);
    auto v=framePixel(x,y);
    out[14]=v.x;out[15]=v.y;out[16]=v.z;
    p=nullptr;diag=nullptr;
}
extern "C" void trace4(double* args,float* out,int y0,int count,int threads){
    atomic<int> row{y0};
    auto render=[&]{
        double scratch[17];p=args;diag=scratch;
        int w=args[0];
        for(;;){
            int y=row.fetch_add(1);if(y>=y0+count)break;
            for(int x=0;x<w;x++){
                fill(diag,diag+17,0.);
                auto col=framePixel(x,y);
                int i=3*((y-y0)*w+x);
                out[i]=col.x;out[i+1]=col.y;out[i+2]=col.z;
            }
        }
        p=nullptr;diag=nullptr;
    };
    vector<thread> pool;
    for(int j=1;j<min(4,threads);j++)pool.emplace_back(render);
    render();
    for(auto& worker:pool)worker.join();
}
// Direct scalar quadrature for timing and comparison with the emitted code.
static vec3 direct(double T,const double* w){
    double a[3]={};
    for(int i=0;i<41;i++){
        double energy=1./expm1(w[4*i]/T);
        for(int k=0;k<3;k++)a[k]+=energy*w[4*i+1+k];
    }
    return vec3(max(0.,3.2406*a[0]-1.5372*a[1]-.4986*a[2]),
        max(0.,-.9689*a[0]+1.8758*a[1]+.0415*a[2]),
        max(0.,.0557*a[0]-.2040*a[1]+1.0570*a[2]));
}
extern "C" void bench4(int mode,int n,const double *w,double *out){
    for(int i=0;i<n;i++){
        double x=1000.+i%20000;
        vec3 c=mode==0?direct(x,w):mode==1?rawSpectrum(x,1.):mode==2?eventSpectrum(x,1.):lookup(x);
        out[3*i]=c.x;out[3*i+1]=c.y;out[3*i+2]=c.z;
    }
}
extern "C" void glUniform3fv(int,int,const float*);
extern "C" void pose4(const float *m){
    for(int i=0;i<3;i++)glUniform3fv(28+i,1,m+i*3);
}
