// Minimize the separated inverse-radius potential on the exterior branch.
// At an unstable spherical orbit both potential and derivative vanish.
static double criticality(double b,double q,double a){
 double k=a*a-b*b-q,c=(b-a)*(b-a)+q,aq=a*a*q;
 double d=36*c*c+32*aq*k;
 if(k>=0 || c<=0 || d<0)return 10;
 double u=-4*k/(6*c+sqrt(d));
 if(u<=0||u>=1/(1+sqrt(1-a*a)))return 10;
 return abs(1+u*u*(k+u*(2*c-aq*u)));
}
extern "C" int er_refine(const double *settings,int first,int rows,float *out,double tolerance){
 double local[24];copy(settings,settings+24,local);p=local;
 int count=0;
 const int width=p[0],height=p[1];
 if(first<0||rows<=0||first+rows>height)return -1;
 local[14]=min(local[14],0.009);local[23]=1;
 const double r=p[2],a=p[8],s=sin(p[3]),ct=cos(p[3]);
 const double sigma=r*r+a*a*s*s,delta=r*r-2*r+a*a,A=sq(r*r+a*a)-a*a*delta*ct*ct;
 const double lapse=sqrt(delta*sigma/A),dragRate=2*a*r/A,l=-sqrt(A/sigma)*ct;
 const double cy=cos(p[5]),sy=sin(p[5]),ce=cos(p[6]),se=sin(p[6]),boost=sqrt(1-sq(p[21]));
 for(int y=first;y<first+rows;y++){
  double v=(1-2*(y+p[17])/height)*p[7];
  double m=ce-v*se,z=se+v*ce;
  for(int x=0;x<width;x++){
   double u=(2*(x+p[16])-width)*p[7]/height;
   double dx=-cy*m+sy*u,dy=sy*m+cy*u;
   double inv=boost/(sqrt(1+u*u+v*v)-p[21]*dx);
   double L=l*dy*inv,E=lapse+dragRate*L,b=L/E;
   double q=sigma*sq(z*inv/E)+s*s*(sq(b/ct)-a*a);
   if(criticality(b,q,a)>tolerance)continue;
   auto rgb=pixel(x,y);int j=3*((y-first)*width+x);
   out[j]=rgb.x;out[j+1]=rgb.y;out[j+2]=rgb.z;count++;
  }
 }
 p=nullptr;
 return count;
}
