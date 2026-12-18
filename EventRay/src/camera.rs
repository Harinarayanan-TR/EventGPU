use crate::render::Scene;
type V = [f64; 3];
fn dot(a: V, b: V) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn add(a: V, b: V, s: f64) -> V {
    [a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s]
}
impl Scene {
    fn basis(&self) -> [V; 3] {
        let (s, c) = self.lat.to_radians().sin_cos();
        let (l, m) = self.lon.to_radians().sin_cos();
        [[c * m, c * l, s], [-l, m, 0.], [-s * m, -s * l, c]]
    }
    fn facing(&self) -> (V, V) {
        let [n, e, u] = self.basis();
        let (y, x) = self.yaw.to_radians().sin_cos();
        let (s, c) = self.tilt.to_radians().sin_cos();
        (
            add(add(add([0.; 3], n, -x * c), e, y * c), u, s),
            add(add([0.; 3], n, y), e, x),
        )
    }
    pub fn fly_step(&mut self, forward: f64, strafe: f64, lift: f64) {
        let (f, right) = self.facing();
        let pos = add(
            add(
                add(add([0.; 3], self.basis()[0], self.radius), f, forward),
                right,
                strafe,
            ),
            [0., 0., 1.],
            lift,
        );
        let r = dot(pos, pos).sqrt();
        if !(3.0..=1000.).contains(&r) {
            return;
        }
        self.radius = r;
        self.lon = pos[1].atan2(pos[0]).to_degrees();
        self.lat = (pos[2] / r)
            .clamp(-1., 1.)
            .asin()
            .to_degrees()
            .clamp(-89.9, 89.9);
        let [n, e, u] = self.basis();
        self.yaw = dot(f, e).atan2(-dot(f, n)).to_degrees();
        self.tilt = dot(f, u).clamp(-1., 1.).asin().to_degrees();
    }
}
#[test]
fn cartesian_flight_preserves_view() {
    let mut s = Scene::default();
    s.yaw = 32.;
    s.tilt = -4.;
    let f = s.facing().0;
    s.fly_step(4., 7., -1.);
    assert!((dot(f, s.facing().0) - 1.).abs() < 1e-12);
    s.fly_step(-4., -7., 1.);
    assert!(s.radius.is_finite());
}
