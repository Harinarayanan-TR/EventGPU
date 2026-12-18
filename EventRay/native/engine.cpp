#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <thread>
#include <vector>
using namespace std;
using uint = uint32_t;
struct vec3 {
  double x, y, z;
  explicit vec3(double a) : x(a), y(a), z(a) {}
  vec3(double x, double y, double z) : x(x), y(y), z(z) {}
  vec3 operator+(vec3 b) const { return {x + b.x, y + b.y, z + b.z}; }
  vec3 operator*(double b) const { return {x * b, y * b, z * b}; }
};
vec3 normalize(vec3 v) {
  return v * (1 / sqrt(v.x * v.x + v.y * v.y + v.z * v.z));
}
template <typename T> T mix(T a, T b, double t) { return a * (1 - t) + b * t; }
static thread_local const double *p;
// Per-thread instrument only used for a single cursor ray, never shared with
// tiles.
static thread_local double *reading = nullptr;
static thread_local double *pathPoints=nullptr;
static thread_local double *details=nullptr;
static thread_local int pathCount=0;
#define ER_CPU
#define OUT(name) double &name
#define float double
#include "ray.glsl"
#undef float
#undef OUT

extern "C" void er_inspect(const double *settings, int x, int y, double *out) {
  p = settings;
  reading = out;
  fill(out, out + 10, 0.);
  (void)pixel(x, y);
  reading = nullptr;
}

extern "C" int er_path(const double *settings,int x,int y,double *out,double *path) {
 p=settings; reading=out; details=out; pathPoints=path; pathCount=0;
 fill(out,out+17,0.);out[10]=settings[2];(void)pixel(x,y);
 reading=nullptr;details=nullptr;pathPoints=nullptr;return pathCount;
}
static thread_local int tw = 32, th = 8;
extern "C" void er_tile(int x, int y) {
  if (x >= 8 && x <= 128 && y >= 2 && y <= 32) {
    tw = x;
    th = y;
  }
}
extern "C" int er_cpu(const double *settings, float *out, int threads,
                      uint64_t revision, int (*obsolete)(uint64_t)) {
  const int tx = tw, ty = th;
  int width = settings[0], height = settings[1], cols = (width + tx - 1) / tx;
  atomic<int> next{0};
  atomic<bool> cancelled{false};
  auto worker = [&] {
    p = settings;
    while (true) {
      if (revision && obsolete(revision)) {
        cancelled = true;
        break;
      }
      int tile = next.fetch_add(1, memory_order_relaxed);
      int x0 = (tile % cols) * tx, y0 = (tile / cols) * ty;
      if (y0 >= height)
        break;
      for (int y = y0; y < min(height, y0 + ty); y++)
        for (int x = x0; x < min(width, x0 + tx); x++) {
          auto rgb = pixel(x, y);
          float *d = out + 3 * (y * width + x);
          d[0] = rgb.x;
          d[1] = rgb.y;
          d[2] = rgb.z;
        }
    }
  };
  vector<thread> pool;
  try {
    for (int i = 1; i < threads; i++)
      pool.emplace_back(worker);
  } catch (...) {
  }
  worker();
  for (auto &t : pool)
    t.join();
  return !cancelled;
}
#include "compute.hpp"
#include "critical.hpp"

#include <sys/statvfs.h>
extern "C" uint64_t er_free_disk(const char *directory) {
  struct statvfs info {};
  if (statvfs(directory, &info) != 0) return 0;
  return uint64_t(info.f_bavail) * info.f_frsize;
}
