// Reuse EventRay's shared material, geodesic operators and compute dispatch.
// This translation unit is separate from the workstation's exterior solver.
#include "../native/engine.cpp"
static thread_local double *diag;
#define OUT(name) double &name
#define float double
#include "doran.glsl"
#undef float
extern "C" int film_start(const char* source) {
  return er_start(source) && er_config(2,131072);
}
extern "C" void film_ray(const double *params, double x, double y, double z, double *out){
  p=params; diag=out; fill(diag,diag+17,0.);
  vec3 col=journey(normalize(vec3(x,y,z)));
  out[14]=col.x;out[15]=col.y;out[16]=col.z;
  diag=nullptr;p=nullptr;
}
extern "C" void film_pixel(const double *params,int x,int y,double *out){
  p=params;diag=out;fill(diag,diag+17,0.);
  auto col=framePixel(x,y);
  out[14]=col.x;out[15]=col.y;out[16]=col.z;
  diag=nullptr;p=nullptr;
}
