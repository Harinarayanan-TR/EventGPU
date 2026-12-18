#include "engine.cpp"
#include <cassert>
int main() {
  double par[24] = {};
  p = par;
  par[2] = 1e11;
  double bx, by, state;
  auto fire = [&](double impact, double step = 0.005) {
    par[14] = step;
    double d = -impact / par[2] * sqrt(1 - 2 / par[2]);
    traceRay({-sqrt(1 - d * d), d, 0}, state, bx, by);
    return state;
  };
  double crit = sqrt(27.);
  assert(fire(crit - 1e-6) == -1);
  assert(fire(crit + 1e-6) == 1);
  assert(fire(0) == -1);
  assert(fire(1000) == 1);
  double deflect = atan2(by, -bx);
  printf("bcrit %.10g +/- 1e-6. b=1000 deflection %.10g rad\n", crit, deflect);
  assert(abs(deflect - 0.00401182) < 2e-7);
  for (double a : {0., 0.5, 0.9, 0.98}) {
    par[8] = a;
    for (double sign : {-1., 1.}) {
      double r = 2 * (1 + cos(2. / 3 * acos(-sign * a)));
      double b = a + sign * pow(r, 1.5);
      assert(fire(b - sign * 1e-5) == -1);
      assert(fire(b + sign * 1e-5) == 1);
      printf("spin %.2f equatorial edge %.9f +/- 1e-5\n", a, b);
    }
  }

  // Inclined Kerr comparison with SciPy DOP853 in theta, phi
  // (scripts/reference.py).
  const double rays[][6] = {
      {0.8, 0.3, 0.16, 0.05, -0.4360588103719837, -0.8156429580851203},
      {-0.9, 0.8, -0.23, -0.12, -0.762416010566134, 0.17518941852328226},
      {0.98, -0.18, 0.09, 0.19, -0.9651534144202112, -0.11696731014499336}};
  par[2] = 46.;
  for (double step : {0.135, 0.055, 0.032, 0.012, 0.005}) {
    double worst = 0;
    for (const auto &ray : rays) {
      par[8] = ray[0];
      par[3] = ray[1];
      par[14] = step;
      traceRay({-sqrt(1 - sq(ray[2]) - sq(ray[3])), ray[2], ray[3]}, state, bx,
               by);
      assert(state == 1);
      worst = max(worst, hypot(bx - ray[4], by - ray[5]));
    }
    printf("step %.3f max escaped xy error %.9g\n", step, worst);
    assert(worst < (step <= 0.005 ? 5e-8 : step <= 0.012 ? 4e-7 : 4e-5));
  }

  assert(criticality(sqrt(27.), 0., 0.) < 1e-14);
  assert(criticality(4., 0., 0.) > 0.1);
  // Independent DOP853 direct-r first passage values in reference.py.
  double fixtures[][3] = {{0., 12.60292783711696, 37.55324415801177},
                          {0.9, 12.56526794928641, 37.56499200959302},
                          {-0.9, 12.59877876070877, 37.529947585600326}};
  vector<double> points(4096 * 4);
  par[3] = 0.2;
  par[9] = 6;
  par[10] = 26;
  par[14] = 0.005;
  for (auto &row : fixtures) {
    par[8] = row[0];
    double measure[17] = {};
    pathCount = 0;
    pathPoints = points.data();
    details = measure;
    reading = measure;
    traceRay({-sqrt(1. - sq(.12) - sq(.067)), .12, -.067}, state, bx, by);
    pathPoints = details = reading = nullptr;
    printf("inclined a=%g crossing dr %.9g dt %.9g\n", row[0],
           measure[13] - row[1], measure[16] - row[2]);
    assert(measure[12] > 0 && abs(measure[13] - row[1]) < .001 &&
           abs(measure[16] - row[2]) < .003);
  }
  par[8] = 0;
  par[11] = .017;
  par[12] = 1;
  par[15] = 4;
  par[19] = 8;
  par[20] = 1;
  double full, half;
  gas(11, .4, .12, 1., .97, .27, 2., full);
  gas(11, .4, .12, 1., .97, .135, 2., half);
  printf("slab opacity %.9g split residual %.4g\n", full,
         abs(1 - full - sq(1 - half)));
  assert(full > 0 && full < 1 && abs(1 - full - sq(1 - half)) < 1e-14);
  // Both axes deliberately cross a tile boundary by one pixel.
  double settings[24] = {33,   17,   46, 0.18,  0, 0,   0,   0.26, 0, 6, 27,
                         0.02, 1.12, 44, 0.055, 2, 0.5, 0.5, 1,    3, 1};
  vector<float> ref(33 * 17 * 3), tiled(ref.size());
  assert(er_cpu(settings, ref.data(), 1, 0, nullptr));
  for (int i = 0; i < 10; i++) {
    assert(er_cpu(settings, tiled.data(), 4, 0, nullptr));
    assert(ref == tiled);
  }
  assert(!er_cpu(settings, tiled.data(), 4, 152,
                 [](uint64_t id) { return int(id == 152); }));
  assert(all_of(ref.begin(), ref.end(),
                [](float v) { return isfinite(v) && v >= 0; }));
  puts("33x17 CPU tile boundaries, threaded determinism and cancellation "
       "passed");
}
