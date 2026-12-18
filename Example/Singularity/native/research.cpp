// Standalone harness, not linked into production. Toggle ER_GREAT_CIRCLE via
// g++.
#include <cassert>
#include <chrono>
static thread_local double maxRadial = 0, maxNorm = 0;
#define ER_RESIDUAL
#include "engine.cpp"
int main(int argc, char **argv) {
  double par[24] = {160,  90,  46, 0.11, 0., 0., 0., .25, 0, 6, 24,
                  .014, 1.3, 5,  .055, 0,  .5, .5, .7,  1, 1};
  p = par;
  for (double a : {0., 0.6, 0.98}) {
    par[8] = a;
    for (double step : {0.135, 0.032, 0.012}) {
      maxRadial = 0;
      maxNorm = 0;
      par[14] = step;
      for (int i = 0; i < 60; i++)
        for (int j = 0; j < 33; j++)
          pixel(2 * i + 20, 2 * j + 12);
      printf("a=%.2f step=%.3f max radial residual=%.6g norm=%.6g\n", a, step,
             maxRadial, maxNorm);
      if (step == 0.012)
        assert(maxRadial < 0.0001 && maxNorm < 0.00001);
    }
  }
  par[2] = 1e6;
  par[3] = 0;
  par[8] = 0;
  par[12] = 0;
  par[14] = .005;
  double impact = sqrt(27.) + 1e-5,
         d = impact * sqrt(1. - 2. / par[2]) / par[2], state, X, Y;
  double info[10] = {};
  reading = info;
  traceRay({-sqrt(1. - d * d), 0, d}, state, X, Y);
  reading = nullptr;
  printf(
      "near-critical escaped status %.0f, steps %.0f, plane crossings %.0f\n",
      state, info[5], info[6]);
  assert(state == 1. && info[6] >= 3);
  // Equatorial circular emitter at a finite static Schwarzschild observer.
  par[2] = 46;
  par[3] = 0.08;
  par[12] = 1;
  er_inspect(par, 79, 48, info);
  if (info[3] > 0) {
    double expected = sqrt(1 - 3 / info[3]) /
                      (sqrt(1 - 2. / 46.) * (1. - info[0] / pow(info[3], 1.5)));
    printf("frequency test r=%.6g b=%.6g g=%.9g error=%.4g\n", info[3], info[0],
           info[4], abs(info[4] - expected));
    assert(abs(info[4] - expected) < 1e-10);
  } else
    return 1;
  if (argc < 2)
    return 0;
  par[14] = .135;
  vector<float> v(160 * 90 * 3);
  FILE *file = fopen(argv[1], "wb");
  for (double a : {0., 0.6}) {
    par[8] = a;
    for (int i = 0; i < 4; i++) {
      auto start = chrono::steady_clock::now();
      er_cpu(par, v.data(), 1, 0, nullptr);
      double ms =
          chrono::duration<double, milli>(chrono::steady_clock::now() - start)
              .count();
      printf("a %.1f 160x90 %.3f ms\n", a, ms);
    }
    fwrite(v.data(), sizeof(float), v.size(), file);
  }
  fclose(file);
}
