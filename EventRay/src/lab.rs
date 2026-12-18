use crate::{desktop::Canvas, render::Scene};
use std::io::Write;
const LINE: u32 = 0x33404a;
const TEXT: u32 = 0xe9edf2;
const COOL: u32 = 0x80deca;
const HOT: u32 = 0xffbc83;
extern "C" {
    fn er_path(s: *const f64, x: i32, y: i32, out: *mut f64, xyz: *mut f64) -> i32;
}

pub struct Ray {
    pub m: [f64; 17],
    pub path: Vec<[f64; 4]>,
}
pub fn ray(s: &Scene, w: usize, h: usize, x: i32, y: i32, step: f64) -> Ray {
    let mut p = s.params(w, h, 0);
    p[14] = step;
    p[19] = 6.;
    p[23] = s.solver as f64;
    let mut out = Ray {
        m: [0.; 17],
        path: vec![[0.; 4]; 4096],
    };
    let n = unsafe {
        er_path(
            p.as_ptr(),
            x,
            y,
            out.m.as_mut_ptr(),
            out.path.as_mut_ptr().cast(),
        )
    };
    out.path.truncate(n as usize);
    out
}
fn orbit(a: f64) -> f64 {
    2. * (1. + ((2. / 3.) * (-a).acos()).cos())
}
pub fn lapse(a: f64, lat: f64, r: f64) -> (f64, f64) {
    let q = a * a;
    let d = r * r - 2. * r + q;
    let area = (r * r + q).powi(2) - q * d * lat.cos().powi(2);
    (
        (d * (r * r + q * lat.sin().powi(2)) / area).sqrt(),
        2. * a * r / area,
    )
}
// Equatorial coordinate projection. Limit radial extent without distorting
// the local path or suggesting that the image-plane shadow is the horizon.
pub fn panel(c: &Canvas, s: &Scene, at: i32, px: i32, py: i32, vh: i32, kind: usize) {
    let a = s.spin;
    let horizon = 1. + (1. - a * a).sqrt();
    let center = at + 116;
    let top = 147;
    let mut rows = vec![];
    let scale = s.mass * 4.92549095e-6;
    if kind == 0 {
        let r = ray(s, at as usize - 17, vh as usize, px, py, 0.009);
        let m = r.m;
        let cy = 210;
        let zoom = 83. / s.radius.clamp(11., 60.);
        for i in [-2, -1, 0, 1, 2] {
            c.line(center + i * 44, 139, center + i * 44, 281, LINE, 0.6);
            c.line(
                center - 103,
                cy + i * 33,
                center + 103,
                cy + i * 33,
                LINE,
                0.6,
            );
        }
        for (radius, col) in [(s.outer, LINE), (s.isco(), HOT), (horizon, 0x000000)] {
            if radius * zoom < 71. {
                c.circle(center, cy, radius * zoom, col, radius == horizon);
            }
        }
        let project = |p: &[f64; 4]| {
            (
                center + (zoom * p[0]).round() as i32,
                cy - (zoom * p[1]).round() as i32,
            )
        };
        let inside = |(x, y): (i32, i32)| (x - center).abs() < 110 && (y - cy).abs() < 72;
        for pair in r.path.windows(2) {
            let u = project(&pair[0]);
            let v = project(&pair[1]);
            if inside(u) && inside(v) && u != v {
                c.line(u.0, u.1, v.0, v.1, COOL, 1.7);
            }
        }
        if let Some(p) = r.path.first() {
            let u = project(p);
            if inside(u) {
                c.circle(u.0, u.1, 3.5, TEXT, true);
            }
        }
        let outcome = match m[7] as i32 {
            -1 => "CAPTURE",
            1 => "ESCAPE",
            _ => "STEP CAP",
        };
        c.text(
            at,
            301,
            11,
            COOL,
            &format!("X–Y    {outcome}    {} steps", r.path.len()),
        );
        rows.push(format!("Closest sample  {:.4} M", m[10]));
        rows.push(format!("Disk crossings  {:.0}", m[12]));
        rows.push(if m[3] > 0. {
            format!("Peak g {:.3} at {:.2} M", m[4], m[3])
        } else {
            "Peak gas        —".into()
        });
        rows.push(if m[3] > 0. {
            format!("Peak delay      {:.2} M", m[14])
        } else {
            "Peak delay      —".into()
        });
        rows.push(format!("Radial error    {:.2e}", m[11]));
        if m[7] == 1. {
            rows.push(format!("Direction turn  {:.2}°", m[15].to_degrees()));
        }
    } else if kind == 1 {
        let (alpha, omega) = lapse(a, s.lat.to_radians(), s.radius);
        c.text(at, top + 6, 11, COOL, "COORDINATE RADII  /  M");
        for (j, (name, q, color)) in [
            ("Horizon", horizon, HOT),
            ("Static limit · eq", 2., TEXT),
            ("Photon +", orbit(a), COOL),
            ("Photon −", orbit(-a), COOL),
            ("ISCO", s.isco(), HOT),
        ]
        .iter()
        .enumerate()
        {
            let y = top + 27 + j as i32 * 28;
            c.text(at, y, 11, TEXT, &format!("{name:<17}  {q:.4}"));
            c.rect(at, y + 5, 230, 2, LINE);
            c.rect(at, y + 5, (q * 24.) as i32, 2, *color);
        }
        rows.push(format!("ZAMO dτ/dt    {alpha:.6}"));
        rows.push(format!(
            "At 10 M       {:.6}",
            lapse(a, s.lat.to_radians(), 10.).0
        ));
        rows.push(format!("Drag ω        {omega:.2e}/M"));
        rows.push(format!("Observer β    {:+.2} c", s.beta));
        rows.push(format!("1 M           {:.3e} s", scale));
        rows.push("Shadow ≠ coordinate horizon".into());
    } else {
        // Flamm's paraboloid, exterior equatorial t=constant slice at a=0.
        let f = |r: f64, t: f64| {
            (
                center + (r * t.cos() * 6.) as i32,
                top + 101 + (r * t.sin() * 1.9 - 5.5 * (8. * (r - 2.)).sqrt()) as i32,
            )
        };
        for j in 0..16 {
            for i in 1..=88 {
                let t = i as f64 * std::f64::consts::TAU / 88.;
                let r = 2. + j as f64;
                let p = f(r, t);
                let q = f(r, t - std::f64::consts::TAU / 88.);
                c.line(p.0, p.1, q.0, q.1, if j == 0 { HOT } else { 0x437d79 }, 1.);
                if i % 4 == 0 && j > 0 {
                    let prev = f(r - 1., t);
                    c.line(p.0, p.1, prev.0, prev.1, 0x437d79, 0.8);
                }
            }
        }
        c.text(at, top + 139, 11, COOL, "SCHWARZSCHILD SLICE  /  t fixed");
        let r = s.radius;
        rows.push("From rest at infinity".into());
        rows.push(format!("At r = {:.2} M", r));
        rows.push(format!("Local β       −{:.4} c", (2. / r).sqrt()));
        rows.push(format!(
            "τ to 2 M      {:.3e} s",
            2. * scale * (r.powf(1.5) - 2f64.powf(1.5)) / (3. * 2f64.sqrt())
        ));
        rows.push(format!(
            "Tide Δa/L     {:.2e}/s²",
            2. / (r.powi(3) * scale * scale)
        ));
        rows.push("Spatial shape only · a = 0".into());
    }
    for (i, line) in rows.iter().enumerate() {
        c.text(at, 321 + 17 * i as i32, 11, TEXT, line);
    }
}
pub fn validate() -> Result<(), String> {
    let mut s = Scene::flagship();
    let mut csv = std::fs::File::create("evidence/v3/photon.csv").map_err(|e| e.to_string())?;
    writeln!(csv, "x,y,z,lookback_M").map_err(|e| e.to_string())?;
    for (x, y) in [(480, 162), (594, 242), (308, 289), (480, 270)] {
        for h in [0.055, 0.018, 0.009, 0.005] {
            let r = ray(&s, 960, 540, x, y, h);
            let m = r.m;
            report!("pixel {x} {y} h {h} steps {} fate {} rmin {:.6} residual {:.4e} crossings {} g {:.6} t {:.5}",r.path.len(),m[7],m[10],m[11],m[12],m[4],m[14]);
            if x == 480 && y == 162 && h == 0.005 {
                for p in r.path {
                    writeln!(csv, "{},{},{},{}", p[0], p[1], p[2], p[3])
                        .map_err(|e| e.to_string())?;
                }
            }
        }
    }
    s.spin = 0.;
    s.yaw = 0.;
    s.lat = 0.;
    s.light = 0.;
    // Radial null time from 49 to an actual integration sample near 10M.
    let r = ray(&s, 101, 101, 50, 50, 0.005);
    let a = r.path.iter().find(|p| p[0] < 10.).unwrap();
    let exact = s.radius - a[0] + 2. * ((s.radius - 2.) / (a[0] - 2.)).ln();
    report!(
        "Radial travel numeric {:.10} analytical {:.10} error {:.4e}",
        a[3],
        exact,
        (a[3] - exact).abs()
    );
    if (a[3] - exact).abs() > 0.001 {
        return Err("Radial delay".into());
    }
    Ok(())
}
#[test]
fn schwarzschild() {
    assert_eq!(orbit(0.), 3.);
    assert!((lapse(0., 0., 8.).0 - 0.75f64.sqrt()).abs() < 1e-12);
    let mut s = Scene::flagship();
    s.spin = 0.;
    s.lat = 0.;
    s.yaw = 0.;
    let a = ray(&s, 101, 101, 60, 50, 0.01);
    s.beta = 0.3;
    let b = ray(&s, 101, 101, 60, 50, 0.01);
    assert!(b.m[0].abs() < a.m[0].abs());
}
