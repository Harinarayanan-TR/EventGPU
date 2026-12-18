use std::ffi::{c_void, CString};
extern "C" {
    fn er_inspect(settings: *const f64, x: i32, y: i32, out: *mut f64);
    fn er_start(src: *const i8) -> i32;
    fn er_gpu(p: *const f64, out: *mut f32) -> i32;
    fn er_cpu(
        p: *const f64,
        out: *mut f32,
        threads: i32,
        revision: u64,
        obsolete: extern "C" fn(u64) -> i32,
    ) -> i32;
    pub fn cairo_image_surface_create_for_data(
        data: *mut u8,
        format: i32,
        w: i32,
        h: i32,
        stride: i32,
    ) -> *mut c_void;
    pub fn cairo_surface_write_to_png(surface: *mut c_void, name: *const i8) -> i32;
    pub fn cairo_surface_destroy(surface: *mut c_void);
}
#[derive(Clone, Debug, PartialEq)]
pub struct Scene {
    pub radius: f64,
    pub lat: f64,
    pub lon: f64,
    pub yaw: f64,
    pub tilt: f64,
    pub fov: f64,
    pub spin: f64,
    pub mass: f64,
    pub time: f64,
    pub outer: f64,
    pub thick: f64,
    pub light: f64,
    pub exposure: f32,
    pub sky: f64,
    pub preset: usize,
    pub step: f64,
    pub layers: usize,
    pub beta: f64,
    pub delay: bool,
    pub solver: usize,
}
impl Default for Scene {
    fn default() -> Self {
        Self {
            radius: 46.,
            lat: 2.6,
            lon: 0.,
            yaw: 0.,
            tilt: 0.,
            fov: 31.,
            spin: 0.46,
            mass: 1e8,
            time: 0.,
            outer: 24.,
            thick: 0.023,
            light: 1.12,
            exposure: 1.,
            sky: 1.,
            preset: 0,
            step: 0.052,
            layers: 5,
            beta: 0.,
            delay: false,
            solver: 0,
        }
    }
}
fn halton(mut k: usize, base: usize) -> f64 {
    let mut s = 0.;
    let mut f = 1.;
    while k > 0 {
        f /= base as f64;
        s += f * (k % base) as f64;
        k /= base;
    }
    s
}
impl Scene {
    pub fn inspect(&self, w: usize, h: usize, x: i32, y: i32) -> [f64; 10] {
        let mut values = [0.; 10];
        let mut params = self.params(w, h, 0);
        params[14] = self.step.min(0.012);
        params[19] = self.layers.max(6) as f64;
        unsafe {
            er_inspect(params.as_ptr(), x, y, values.as_mut_ptr());
        }
        values
    }
    pub fn isco(&self) -> f64 {
        let a = self.spin;
        let z = 1. + (1. - a * a).cbrt() * ((1. + a).cbrt() + (1. - a).cbrt());
        let y = (3. * a * a + z * z).sqrt();
        3. + y - a.signum() * ((3. - z) * (3. + z + 2. * y)).max(0.).sqrt()
    }
    pub fn params(&self, w: usize, h: usize, i: usize) -> [f64; 24] {
        let (dx, dy) = if i == 0 {
            (0.5, 0.5)
        } else {
            (halton(i + 1, 2), halton(i + 1, 3))
        };
        [
            w as f64,
            h as f64,
            self.radius,
            self.lat.to_radians(),
            self.lon.to_radians(),
            self.yaw.to_radians(),
            self.tilt.to_radians(),
            (self.fov.to_radians() / 2.).tan(),
            self.spin,
            self.isco(),
            self.outer,
            self.thick,
            self.light,
            self.time / (self.mass * 4.92549095e-6),
            self.step,
            self.preset as f64,
            dx,
            dy,
            self.sky,
            self.layers as f64,
            (1e8 / self.mass).powf(0.12),
            self.beta,
            self.delay as u8 as f64,
            self.solver as f64,
        ]
    }
    pub fn pass(&self, w: usize, h: usize, i: usize, threads: i32) -> Result<Vec<f32>, String> {
        self.pass_for(w, h, i, threads, 0)
    }
    pub fn pass_for(
        &self,
        w: usize,
        h: usize,
        i: usize,
        threads: i32,
        revision: u64,
    ) -> Result<Vec<f32>, String> {
        if w == 0
            || h == 0
            || w > 8192
            || h > 8192
            || w * h > 16777216
            || !(0..=64).contains(&threads)
        {
            return Err("Invalid dispatch dimensions".into());
        }
        let p = self.params(w, h, i);
        let mut buf = vec![0.; w * h * 3];
        unsafe {
            if threads == 0 {
                if er_gpu(p.as_ptr(), buf.as_mut_ptr()) == 0 {
                    return Err("GPU dispatch failed".into());
                }
            } else {
                if er_cpu(
                    p.as_ptr(),
                    buf.as_mut_ptr(),
                    threads,
                    revision,
                    crate::worker::obsolete,
                ) == 0
                {
                    return Err("stale CPU frame".into());
                }
            }
        }
        if !buf.iter().all(|x| x.is_finite()) {
            return Err("Nonfinite radiance".into());
        }
        Ok(buf)
    }
}
pub use crate::tonemap::convert as display;
pub fn save(name: &str, img: &[u32], w: usize, h: usize) -> Result<(), String> {
    assert_eq!(img.len(), w * h);
    let path = CString::new(name).map_err(|e| e.to_string())?;
    unsafe {
        let s = cairo_image_surface_create_for_data(
            img.as_ptr() as *mut u8,
            1,
            w as i32,
            h as i32,
            (4 * w) as i32,
        );
        let code = cairo_surface_write_to_png(s, path.as_ptr());
        cairo_surface_destroy(s);
        if code != 0 {
            return Err(format!("PNG error {code} writing {name}"));
        }
    }
    Ok(())
}
// Build a radiance pyramid and reconstruct with bilinear taps.
pub fn bloom(img: &mut [f32], w: usize, h: usize, strength: f32) {
    if strength <= 0. || w < 8 || h < 8 {
        return;
    }
    let mut levels: Vec<(usize, usize, Vec<f32>)> = vec![];
    let (mut a, mut b) = (w, h);
    while a >= 8 && b >= 8 {
        let (nw, nh) = (a / 2, b / 2);
        let src = levels.last().map_or(&img[..], |x| &x.2[..]);
        let mut v = Vec::with_capacity(nw * nh * 3);
        for y in 0..nh {
            for x in 0..nw {
                for c in 0..3 {
                    let j = (2 * y * a + 2 * x) * 3 + c;
                    let val = (src[j] + src[j + 3] + src[j + 3 * a] + src[j + 3 * a + 3]) * 0.25;
                    v.push(val.min(10.));
                }
            }
        }
        levels.push((nw, nh, v));
        a = nw;
        b = nh;
    }
    while let Some((sw, sh, v)) = levels.pop() {
        let (dw, dh, dst, weight) = if let Some((dw, dh, dst)) = levels.last_mut() {
            (*dw, *dh, &mut dst[..], 0.88)
        } else {
            (w, h, &mut img[..], strength)
        };
        for y in 0..dh {
            let sy = ((y as f32 + 0.5) * sh as f32 / dh as f32 - 0.5).max(0.);
            let y1 = sy as usize;
            let y2 = (y1 + 1).min(sh - 1);
            let fy = sy - y1 as f32;
            for x in 0..dw {
                let sx = ((x as f32 + 0.5) * sw as f32 / dw as f32 - 0.5).max(0.);
                let x1 = sx as usize;
                let x2 = (x1 + 1).min(sw - 1);
                let fx = sx - x1 as f32;
                for c in 0..3 {
                    let tap =
                        |yy| v[(yy * sw + x1) * 3 + c] * (1. - fx) + v[(yy * sw + x2) * 3 + c] * fx;
                    dst[(y * dw + x) * 3 + c] += weight * (tap(y1) * (1. - fy) + tap(y2) * fy);
                }
            }
        }
    }
}
pub fn start_gpu() -> bool {
    let src = concat!(include_str!("../native/ray.glsl"), "\0");
    unsafe { er_start(src.as_ptr().cast()) != 0 }
}

impl Scene {
    pub fn flagship() -> Self {
        let mut scene = Self::default();
        scene.style(4);
        scene
    }
    pub fn style(&mut self, id: usize) {
        if id >= 4 {
            self.spin = 0.6;
            self.mass = 1e8;
            self.lat = if id == 5 {
                12.
            } else if id >= 8 {
                26.
            } else {
                2.85
            };
            self.radius = 49.;
            self.fov = if id == 5 {
                50.
            } else if id >= 8 {
                39.
            } else {
                26.
            };
            self.outer = 26.;
            self.yaw = 1.15;
        }
        self.preset = id;
        self.delay = id == 4 || id >= 8;
        let (light, sky, thick, exposure) = [
            (1.12, 1., 0.023, 1.),
            (1.35, 3., 0.034, 1.15),
            (1., 0.55, 0.017, 0.9),
            (1.4, 1.5, 0.019, 1.),
            (1.28, 0.5, 0.014, 1.),
            (1.6, 1.3, 0.032, 1.),
            (1., 0.85, 0.019, 1.),
            (1.28, 0.5, 0.014, 1.),
            (1., 0.1, 0.024, 0.95),
            (1., 0., 0.11, 0.8),
            (1., 0., 0.055, 0.85),
            (1., 0., 0.09, 1.),
            (1.16, 0.76, 0.017, 0.97),
        ][id];
        if id == 12 {
            self.lat = 4.4;
            self.spin = 0.78;
            self.fov = 24.6;
            self.yaw = 1.56;
            self.tilt = 0.45;
        }
        self.light = light;
        self.sky = sky;
        self.thick = thick;
        self.exposure = exposure;
    }
    pub fn quality(&mut self, mode: usize) {
        (self.step, self.layers) = [
            (0.135, 1),
            (0.055, 3),
            (0.012, 6),
            (0.032, 7),
            (0.09, 2),
            (0.045, 4),
            (0.018, 8),
        ][mode];
    }
    pub fn compose(&self, img: &[f32], w: usize, h: usize) -> Vec<u32> {
        if self.preset == 2
            || self.preset == 6
            || (8..12).contains(&self.preset)
            || self.layers <= 1
        {
            return display(img, self.exposure);
        }
        let mut hdr = img.to_vec();
        bloom(
            &mut hdr,
            w,
            h,
            if self.preset == 1 {
                0.064
            } else if self.preset == 12 {
                0.073
            } else {
                0.042
            },
        );
        if self.preset == 12 {
            lens(&mut hdr, w, h);
        }
        display(&hdr, self.exposure)
    }
}
pub fn accumulate(mean: &mut Vec<f32>, next: Vec<f32>, n: usize) {
    if n == 0 {
        *mean = next;
        return;
    }
    assert_eq!(mean.len(), next.len());
    let alpha = 1. / (n + 1) as f32;
    for (a, b) in mean.iter_mut().zip(next) {
        *a += (b - *a) * alpha;
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn inspect_radial_and_disk() {
        let mut s = Scene {
            spin: 0.,
            light: 0.,
            lat: 0.,
            ..Default::default()
        };
        let m = s.inspect(97, 55, 48, 27);
        assert_eq!(m[0], 0.);
        assert_eq!(m[1], 0.);
        assert!((m[2] - (1. - 2. / s.radius).sqrt()).abs() < 1e-12);
        assert_eq!(m[7], -1.);
        s = Scene::default();
        let gas = s.inspect(97, 55, 48, 28);
        assert!(gas[3] >= s.isco() && gas[3] <= s.outer && gas[4] > 0.);
        assert!(gas[5] > 0.);
    }
    #[test]
    fn orbit_edges() {
        let mut s = Scene {
            spin: 0.,
            ..Default::default()
        };
        assert_eq!(s.isco(), 6.);
        s.spin = 0.9;
        assert!((s.isco() - 2.320883).abs() < 1e-6);
        s.spin = -0.9;
        assert!((s.isco() - 8.717352).abs() < 1e-6);
    }
    #[test]
    fn ffi_tiles_and_shadow() {
        let s = Scene {
            light: 0.,
            spin: 0.,
            ..Default::default()
        };
        let img = s.pass(65, 39, 0, 1).unwrap();
        assert_eq!(img, s.pass(65, 39, 0, 4).unwrap());
        assert_eq!(img[3 * (19 * 65 + 32)], 0.);
        assert!(img[0] > 0.);
        assert!(s.pass(usize::MAX, 16, 0, 2).is_err());
        assert!(s.pass_for(40, 40, 0, 2, u64::MAX).is_err());
    }
    #[test]
    fn regression() {
        let s = Scene::default();
        let frame = s.pass(97, 55, 0, 2).unwrap();
        let px = s.compose(&frame, 97, 55);
        let rgb = |x: usize, y: usize| ((px[y * 97 + x] >> 16) & 255) as i32;
        assert!(rgb(48, 27) < 30);
        assert!(rgb(48, 28) > 195);
        assert!(rgb(48, 20) < 120);
        assert!(rgb(48, 12) > 130);
        assert!(rgb(48, 28) > rgb(96, 4) + 120);
    }
    #[test]
    fn sampling() {
        let mut mean = vec![];
        for i in 0..10 {
            accumulate(&mut mean, vec![i as f32], i);
        }
        assert_eq!(mean, vec![4.5]);
        let s = Scene::default();
        for n in 0..128 {
            let p = s.params(32, 18, n);
            assert!((0.0..1.0).contains(&p[16]) && (0.0..1.0).contains(&p[17]));
        }
    }
    #[test]
    fn flyby_endpoints() {
        let mut s = Scene::default();
        s.fly(0.);
        assert_eq!(s.radius, 64.);
        s.fly(1.);
        assert_eq!(s.lon, 67.);
        for i in 0..600 {
            s.fly(i as f64 / 599.);
            assert!(s.radius > s.outer);
        }
    }
}

// A small lens scatter term along the horizontal axis. The exponential
// kernel is evaluated by forward and reverse recurrences at two scales.
fn lens(img: &mut [f32], w: usize, h: usize) {
    let mut energy: Vec<f32> = img
        .chunks_exact(3)
        .map(|c| (0.3 * c[0] + 0.6 * c[1] + 0.1 * c[2] - 0.43).clamp(0., 7.))
        .collect();
    let q = 1. - (-1. / (0.003 * h as f32)).exp();
    for y in 1..h {
        for i in y * w..(y + 1) * w {
            energy[i] = q * energy[i] + (1. - q) * energy[i - w];
        }
    }
    for y in (0..h - 1).rev() {
        for i in y * w..(y + 1) * w {
            energy[i] = q * energy[i] + (1. - q) * energy[i + w];
        }
    }
    for (y, line) in img.chunks_exact_mut(w * 3).enumerate() {
        let v = 2. * (y as f32 + 0.5) / h as f32 - 1.;
        let light = &energy[y * w..(y + 1) * w];
        for (length, gain) in [(0.033, 0.065), (0.115, 0.04)] {
            let k = 1. - (-1. / (w as f32 * length)).exp();
            let (mut a, mut b) = (0., 0.);
            for x in 0..w {
                let j = w - 1 - x;
                a += k * (light[x] - a);
                b += k * (light[j] - b);
                for (ch, c) in [1., 0.71, 0.49].iter().enumerate() {
                    line[x * 3 + ch] += a * gain * c;
                    line[j * 3 + ch] += b * gain * c;
                }
            }
        }
        for x in 0..w {
            let u = 2. * (x as f32 + 0.5) / w as f32 - 1.;
            let falloff = 1. / (1. + 0.19 * (u * u + v * v).powi(2));
            for c in &mut line[3 * x..3 * x + 3] {
                *c *= falloff;
            }
        }
    }
}
