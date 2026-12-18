// Standalone CPU comparison. Use only on CPUs with SSSE3.
#include "fit.inc"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <random>
#include <tmmintrin.h>
#include <vector>
using namespace std;
struct GB {
  float g, b;
};
template <class T> GB exact(T x) {
  T t = 1550 + 20450 * x;
  T red = T(28.125) / (exp(T(22135) / t) - 1);
  return {float(T(56.99) / ((exp(T(26400) / t) - 1) * red)),
          float(T(128.65) / ((exp(T(31621) / t) - 1) * red))};
}
template <int N> GB lookup(float x) {
  auto p = N == 32 ? table32 : table128;
  float u = x * (N - 1);
  int k = min(N - 2, int(u));
  u -= k;
  p += 2 * k;
  return {p[0] + u * (p[2] - p[0]), p[1] + u * (p[3] - p[1])};
}
GB net(float x) {
  GB c{o[0], o[1]};
  for (int j = 0; j < 16; j++) {
    float h = max(0.f, x * w[j] + b[j]);
    c.g += h * v[j];
    c.b += h * v[16 + j];
  }
  return c;
}
GB quant(float x) {
  __m128i r[4];
  for (int k = 0; k < 4; k++)
    r[k] = _mm_cvtps_epi32(
        _mm_add_ps(_mm_mul_ps(_mm_set1_ps(x), _mm_load_ps(qw + 4 * k)),
                   _mm_load_ps(qb + 4 * k)));
  auto h = _mm_packus_epi16(_mm_packs_epi32(r[0], r[1]),
                            _mm_packs_epi32(r[2], r[3]));
  auto dot = [&](int j) {
    auto pair =
        _mm_maddubs_epi16(h, _mm_load_si128((const __m128i *)(qv + j * 16)));
    auto a = _mm_madd_epi16(pair, _mm_set1_epi16(1));
    a = _mm_hadd_epi32(a, a);
    a = _mm_hadd_epi32(a, a);
    return o[j] + qs[j] * _mm_cvtsi128_si32(a);
  };
  return {dot(0), dot(1)};
}
template <int N> float horner(float x, const float *p) {
  float y = p[N - 1];
  for (int i = N - 2; i >= 0; i--)
    y = x * y + p[i];
  return y;
}
GB rational(float x) {
  auto ratio = [&](const float *p) {
    return horner<4>(x, p) / (1 + x * horner<3>(x, p + 4));
  };
  return {ratio(rat), ratio(rat + 7)};
}
int main() {
  vector<float> x(262144);
  mt19937 gen(196);
  for (auto &t : x)
    t = (gen() % 262144 + 0.5f) / 262144.f;
  vector<GB> ref, y(x.size());
  for (auto t : x)
    ref.push_back(exact(double(t)));
  auto bench = [&](const char *name, auto run) {
    vector<double> ms;
    for (int i = 0; i < 13; i++) {
      auto start = chrono::steady_clock::now();
      transform(x.begin(), x.end(), y.begin(), run);
      asm volatile("" ::"r"(y.data()) : "memory");
      ms.push_back(
          chrono::duration<double, nano>(chrono::steady_clock::now() - start)
              .count() /
          x.size());
    }
    sort(ms.begin(), ms.end());
    double rms = 0, worst = 0;
    for (int i = 0; i < int(x.size()); i++)
      for (double d : {y[i].g - ref[i].g, y[i].b - ref[i].b}) {
        rms += d * d;
        worst = max(worst, abs(d));
      }
    printf("%-14s median %7.3f ns/pair   RMS %.7g   max %.7g\n", name, ms[6],
           sqrt(rms / (2 * x.size())), worst);
  };
  bench("Planck32", exact<float>);
  bench("MLP16", net);
  bench("SSSE3_U8xS8", quant);
  bench("polynomial5", [](float t) {
    return GB{horner<6>(t, poly), horner<6>(t, poly + 6)};
  });
  bench("rational3/3", rational);
  bench("LUT32", lookup<32>);
  bench("LUT128", lookup<128>);
}
