// Bounded two-generation search for moving views. No generated shell commands.
// Profiles are data; the shader and device are part of the compatibility key.
use crate::{compute, lab, render::*, scaling, system};
use std::{
    collections::hash_map::DefaultHasher,
    fs,
    hash::{Hash, Hasher},
    time::Instant,
};
extern "C" {
    fn er_packed(p: *const f64, exposure: f32, dst: *mut u32) -> i32;
    fn er_device() -> u32;
}
pub fn packed(s: &Scene, w: usize, h: usize) -> Result<Vec<u32>, String> {
    if s.preset != 4 || s.layers != 1 || w == 0 || h == 0 || w > 4096 || h > 4096 || w * h > 2097152
    {
        return Err("Unsupported packed view".into());
    }
    let mut dst = vec![0; w * h];
    let p = s.params(w, h, 0);
    if unsafe { er_packed(p.as_ptr(), s.exposure, dst.as_mut_ptr()) } == 0 {
        return Err("Packed dispatch failed".into());
    }
    Ok(dst)
}
fn token() -> u64 {
    let mut hash = DefaultHasher::new();
    include_str!("../native/ray.glsl").hash(&mut hash);
    include_str!("../native/compute.hpp").hash(&mut hash);
    unsafe { er_device() }.hash(&mut hash);
    hash.finish()
}
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Profile {
    pub width: usize,
    pub step: f64,
    pub solver: usize,
    pub fused: bool,
}
impl Profile {
    pub fn default() -> Self {
        Self {
            width: 480,
            step: 0.135,
            solver: 0,
            fused: false,
        }
    }
    pub fn load() -> Self {
        let mut p = Self::default();
        if let Ok(file) = fs::read_to_string("eventtune.cfg") {
            let fields: Vec<_> = file.split_whitespace().collect();
            if let [key, w, t, k, flag] = fields.as_slice() {
                if let (Ok(id), Ok(width), Ok(step), Ok(solver)) = (
                    key.parse::<u64>(),
                    w.parse::<usize>(),
                    t.parse::<f64>(),
                    k.parse::<usize>(),
                ) {
                    if (320..=576).contains(&width)
                        && (0.08..=0.16).contains(&step)
                        && solver <= 2
                        && id == token()
                    {
                        p = Self {
                            width,
                            step,
                            solver,
                            fused: *flag == "true",
                        };
                    }
                }
            }
        }
        p
    }
    fn apply(self, s: &mut Scene) {
        s.quality(0);
        s.step = self.step;
        s.solver = self.solver;
    }
}
struct ResultRow {
    p: Profile,
    ms: f64,
    ssim: f64,
    bytes: usize,
    valid: bool,
    score: f64,
}
fn image(s: &Scene, p: Profile, w: usize, h: usize) -> Result<Vec<u32>, String> {
    if p.fused {
        packed(s, w, h)
    } else {
        Ok(s.compose(&s.pass(w, h, 0, 0)?, w, h))
    }
}
fn check(
    p: Profile,
    scenes: &[(Scene, Vec<u32>, Vec<u32>, Vec<u32>)],
    monitor: &mut system::Monitor,
) -> Result<ResultRow, String> {
    let (w, h) = (p.width, p.width * 9 / 16);
    let mut times = vec![];
    let mut worst = 1f64;
    let mut psnr = 100f64;
    let mut rms = 0f64;
    let mut radial = 0f64;
    let mut flips = 0;
    let mut temperature = 0;
    let mut peak_error = 0f64;
    let mut quality_gap = 0f64;
    let mut db_gap = 0f64;
    for (input, truth, cpu, baseline) in scenes {
        let mut s = input.clone();
        p.apply(&mut s);
        let mut vanilla = p;
        vanilla.fused = false;
        let direct = image(&s, vanilla, w, h)?;
        let out = image(&s, p, w, h)?;
        for (a, b) in direct.iter().zip(&out) {
            for sh in [0, 8, 16] {
                peak_error =
                    peak_error.max(((a >> sh) & 255u32).abs_diff((b >> sh) & 255u32) as f64);
            }
        }
        let check = image(&s, p, 128, 72)?;
        let cpuerr = scaling::score(cpu, &check, 128, 72).0;
        rms = rms.max(10f64.powf(-cpuerr / 20.));
        for y in (4..72).step_by(9) {
            for x in (4..128).step_by(8) {
                let a = lab::ray(&s, 128, 72, x, y, p.step);
                let b = lab::ray(input, 128, 72, x, y, 0.009);
                radial = radial.max(a.m[11]);
                flips += (a.m[7] != b.m[7]) as usize;
            }
        }
        for i in 0..5 {
            if system::stopped() {
                return Err("Cancelled".into());
            }
            system::cool();
            let t = Instant::now();
            let grid = image(&s, p, w, h)?;
            let pixels = if w == 480 {
                grid
            } else {
                scaling::spatial(
                    scaling::View {
                        scene: &s,
                        rgb: &grid,
                        w,
                        h,
                    },
                    (480, 270),
                )?
            };
            times.push(t.elapsed().as_secs_f64() * 1e3);
            temperature = temperature.max(system::temp());
            if i == 0 {
                let (db, ssim) = scaling::score(truth, &pixels, 480, 270);
                let (base_db, base_q) = scaling::score(truth, baseline, 480, 270);
                quality_gap = quality_gap.max(base_q - ssim);
                db_gap = db_gap.max(base_db - db);
                worst = worst.min(ssim);
                psnr = psnr.min(db);
            }
        }
    }
    times.sort_by(f64::total_cmp);
    let ms = (times[4] + times[5]) * 0.5;
    let bytes = w * h * if p.fused { 8 } else { 28 } + 480 * 270 * 8;
    let valid = ms.is_finite()
        && quality_gap <= 0.005
        && db_gap <= 0.2
        && rms < 0.04
        && flips == 0
        && radial < 0.003
        && temperature < 93
        && peak_error <= 2.;
    let score = ms * (1. + 8. * (1. - worst)) + 0.4 * (times[9] - ms);
    report!("width {w} step {:.4} solver {} fused {} ms {ms:.3} max {:.3} SSIM {worst:.6} dB {psnr:.3} SSIM_loss {quality_gap:.5} dB_loss {db_gap:.4} CPU-Y-RMS {rms:.6} flips {flips} residual {radial:.3e} maxPackDiff {peak_error} bytes {bytes} peak {temperature} valid {valid} score {score:.2}  {}",p.step,p.solver,p.fused,times[9],monitor.snapshot());
    Ok(ResultRow {
        p,
        ms,
        ssim: worst,
        bytes,
        valid,
        score,
    })
}
pub fn run() -> Result<(), String> {
    if !start_gpu() {
        return Err("GPU required".into());
    }
    compute::Tuning::load().apply(true);
    let mut monitor = system::Monitor::new();
    let _lock = system::Inhibit::active();
    let mut scenes = vec![];
    for t in [0.35, 0.72] {
        system::cool();
        let mut s = Scene::flagship();
        s.track(1, t);
        s.time = t * 5000.;
        s.quality(6);
        let mut reference = vec![];
        for i in 0..4 {
            system::cool();
            if system::stopped() {
                return Err("Cancelled".into());
            }
            accumulate(&mut reference, s.pass(480, 270, i, 0)?, i);
        }
        let truth = s.compose(&reference, 480, 270);
        let mut low = s.clone();
        Profile::default().apply(&mut low);
        let baseline = image(&low, Profile::default(), 480, 270)?;
        low.step = 0.009;
        let cpu = low.compose(&low.pass(128, 72, 0, 2)?, 128, 72);
        save(&format!("evidence/v3/im{t}.png"), &truth, 480, 270)?;
        save(&format!("evidence/v3/preview{t}.png"), &baseline, 480, 270)?;
        scenes.push((s, truth, cpu, baseline));
    }
    let mut results = vec![];
    let base = Profile::default();
    for (width, step, solver, fused) in [
        (480, 0.135, 0, false),
        (480, 0.135, 0, true),
        (384, 0.135, 0, true),
        (480, 0.135, 2, true),
        (480, 0.16, 1, true),
        (384, 0.105, 0, false),
        (352, 0.16, 0, true),
        (480, 0.09, 0, true),
    ] {
        results.push(check(
            Profile {
                width,
                step,
                solver,
                fused,
            },
            &scenes,
            &mut monitor,
        )?);
    }
    let seed = results
        .iter()
        .filter(|r| r.valid)
        .min_by(|a, b| a.score.total_cmp(&b.score))
        .map_or(base, |a| a.p);
    report!("Second generation around {seed:?}");
    for candidate in [
        Profile {
            width: seed.width - 32,
            ..seed
        },
        Profile {
            width: seed.width + 32,
            ..seed
        },
        Profile { step: 0.12, ..seed },
        Profile {
            fused: !seed.fused,
            ..seed
        },
        Profile { solver: 1, ..seed },
    ] {
        if results.iter().all(|a| a.p != candidate) {
            results.push(check(candidate, &scenes, &mut monitor)?);
        }
    }
    let mut csv = String::from("width,step,solver,fused,p50_ms,min_ssim,buffer_estimate_bytes\n");
    let mut front = vec![];
    for a in results.iter().filter(|a| a.valid) {
        if results.iter().any(|b| {
            b.valid
                && b.ms <= a.ms
                && b.ssim >= a.ssim
                && b.bytes <= a.bytes
                && (b.ms < a.ms || b.ssim > a.ssim || b.bytes < a.bytes)
        }) {
            continue;
        }
        csv += &format!(
            "{},{},{},{},{:.4},{:.6},{}\n",
            a.p.width, a.p.step, a.p.solver, a.p.fused, a.ms, a.ssim, a.bytes
        );
        front.push(a);
    }
    fs::write("evidence/v3/frontier.csv", csv).map_err(|e| e.to_string())?;
    let best = front
        .iter()
        .filter(|a| a.ssim >= results[0].ssim - 0.028)
        .min_by(|a, b| a.score.total_cmp(&b.score))
        .ok_or("No qualifying candidate. Kept current settings.")?;
    let p = best.p;
    let mut hold = Scene::flagship();
    hold.track(1, 0.55);
    hold.time = 2750.;
    hold.quality(6);
    let gold = hold.compose(&hold.pass(480, 270, 0, 0)?, 480, 270);
    let mut s = hold.clone();
    p.apply(&mut s);
    let h = p.width * 9 / 16;
    let raw = image(&s, p, p.width, h)?;
    let full = if p.width == 480 {
        raw
    } else {
        scaling::spatial(
            scaling::View {
                scene: &s,
                rgb: &raw,
                w: p.width,
                h,
            },
            (480, 270),
        )?
    };
    let (db, q) = scaling::score(&gold, &full, 480, 270);
    save("evidence/v3/held-reference.png", &gold, 480, 270)?;
    save("evidence/v3/held-candidate.png", &full, 480, 270)?;
    report!("Proposed {p:?} held out dB {db:.3} SSIM {q:.5}");
    let mut control = hold.clone();
    Profile::default().apply(&mut control);
    let (db0, q0) = scaling::score(
        &gold,
        &image(&control, Profile::default(), 480, 270)?,
        480,
        270,
    );
    report!("Control dB {db0:.3} SSIM {q0:.5}");
    if q < q0 - 0.005 || db < db0 - 0.2 || system::stopped() {
        return Err("Rejected on held-out view".into());
    }
    let profile = format!(
        "{} {} {} {} {}\n",
        token(),
        p.width,
        p.step,
        p.solver,
        p.fused
    );
    fs::write("eventtune.cfg.part", &profile).map_err(|e| e.to_string())?;
    fs::rename("eventtune.cfg.part", "eventtune.cfg").map_err(|e| e.to_string())?;
    report!("Selected {p:?}");
    Ok(())
}

// Fixed-size work, frequent device synchronization, no interpolation or VSync.
// Alternate order every pair to reduce frequency/temperature bias.
pub fn endurance() -> Result<(), String> {
    if !start_gpu() {
        return Err("GPU required".into());
    }
    compute::Tuning::load().apply(true);
    let _lock = system::Inhibit::active();
    let mut monitor = system::Monitor::new();
    let mut peak = 0;
    let mut loose = 0;
    let mut max_d = 0;
    let mut p = Profile::load();
    report!("Selected {p:?} fixed 480×270 comparisons use its step and solver");
    p.width = 480;
    let mut times = [Vec::new(), Vec::new()];
    let mut scene = Scene::flagship();
    p.apply(&mut scene);
    for fused in [false, true] {
        let _ = image(&scene, Profile { fused, ..p }, 480, 270)?;
    }
    let start = Instant::now();
    let mut next = 2;
    while start.elapsed().as_secs() < 36 {
        if system::stopped() {
            return Err("Stopped".into());
        }
        system::cool();
        let n = times[0].len();
        let u = (n % 400) as f64 / 399.;
        scene.track(1, if n / 400 % 2 == 0 { u } else { 1. - u });
        scene.time = 11. * n as f64;
        let mut before: Option<Vec<u32>> = None;
        for k in [n % 2, 1 - n % 2] {
            let t = Instant::now();
            let frame = image(&scene, Profile { fused: k != 0, ..p }, 480, 270)?;
            times[k].push(t.elapsed().as_secs_f64() * 1000.);
            if let Some(prev) = before.take() {
                for (a, b) in frame.iter().zip(prev) {
                    if *a != b {
                        for shift in [0, 8, 16] {
                            let d = ((a >> shift) & 255u32).abs_diff((b >> shift) & 255u32);
                            max_d = max_d.max(d);
                            loose += (d > 2) as u64;
                        }
                    }
                }
            } else {
                before = Some(frame)
            }
        }
        peak = peak.max(system::temp());
        if start.elapsed().as_secs() >= next {
            report!(
                "{}s pairs {} {} available {} MiB",
                start.elapsed().as_secs(),
                n + 1,
                monitor.snapshot(),
                system::available() >> 20
            );
            next += 2;
        }
    }
    let seconds = start.elapsed().as_secs_f64();
    report!("wall {:.3} s, {:.3} combined fresh frames/s incl monitoring, paired channel differences >2 {} max {} peak {} C",seconds,2.*times[0].len() as f64/seconds,loose,max_d,peak);
    for (name, mut seq) in ["linear", "packed"].into_iter().zip(times) {
        seq.sort_by(f64::total_cmp);
        let n = seq.len();
        report!(
            "{name} n {n} median {:.3} ms p95 {:.3} ms p99 {:.3} ms mean {:.3} ms",
            seq[n / 2],
            seq[n * 95 / 100],
            seq[n * 99 / 100],
            seq.iter().sum::<f64>() / n as f64
        );
    }
    Ok(())
}
