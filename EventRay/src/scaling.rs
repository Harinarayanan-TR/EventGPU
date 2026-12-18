// Screen-space reconstruction for the compute worker. No inferred samples are
// ever handed to the scientific observer or native accumulation buffer.
use crate::{compute, render::*, system};
use std::time::Instant;
extern "C" {
    fn er_scale(
        source: *const i8,
        params: *const f32,
        low: *const u32,
        history: *const u32,
        dst: *mut u32,
    ) -> i32;
}
fn camera(s: &Scene) -> [f32; 3] {
    [
        s.yaw.to_radians() as f32,
        s.tilt.to_radians() as f32,
        (s.fov.to_radians() * 0.5).tan() as f32,
    ]
}
fn compatible(a: &Scene, b: &Scene) -> bool {
    // Only a pinhole rotation/zoom around an unchanged ZAMO is exact. A different
    // radius or latitude generally changes the entire lens equation.
    let mut test = a.clone();
    test.time = b.time;
    test.yaw = b.yaw;
    test.tilt = b.tilt;
    test.fov = b.fov;
    test == *b
        && (a.time - b.time).abs() <= a.mass * 4.92549095e-6 * 0.7
        && (a.yaw - b.yaw).abs() < 2.
        && (a.tilt - b.tilt).abs() < 2.
        && (a.fov - b.fov).abs() < 2.
}
pub struct View<'a> {
    pub rgb: &'a [u32],
    pub scene: &'a Scene,
    pub w: usize,
    pub h: usize,
}
pub fn scale(
    view: View,
    output: (usize, usize),
    target: &Scene,
    old: Option<View>,
    sample: usize,
    mode: usize,
) -> Result<Vec<u32>, String> {
    let (w, h) = output;
    if w == 0
        || h == 0
        || w > 8192
        || h > 8192
        || w * h > 16777216
        || view.rgb.len() != view.w * view.h
        || view.w == 0
        || view.h == 0
        || mode > 5
        || (mode == 4 && (w != 4 * view.w || h != 4 * view.h || sample != 0))
    {
        return Err("Invalid reconstruction dimensions".into());
    }
    let mut a = [0f32; 16];
    let jitter = view.scene.params(view.w, view.h, sample);
    a[..7].copy_from_slice(&[
        view.w as f32,
        view.h as f32,
        w as f32,
        h as f32,
        mode as f32,
        jitter[16] as f32,
        jitter[17] as f32,
    ]);
    a[7..10].copy_from_slice(&camera(target));
    a[13..16].copy_from_slice(&camera(view.scene));
    let mut previous = std::ptr::null();
    if mode == 5 {
        if let Some(prev) = old.as_ref().filter(|f| {
            f.w == w
                && f.h == h
                && f.rgb.len() == w * h
                && target == f.scene
                && target == view.scene
        }) {
            previous = prev.rgb.as_ptr();
            a[10] = sample as f32 / (sample + 1) as f32;
        }
    }
    if mode == 2 || mode == 3 {
        if let Some(prev) = old.filter(|f| {
            f.w == w
                && f.h == h
                && f.rgb.len() == w * h
                && compatible(target, f.scene)
                && compatible(target, view.scene)
        }) {
            a[10..13].copy_from_slice(&camera(prev.scene));
            previous = prev.rgb.as_ptr();
        } else if mode == 3 {
            return Err("Low prediction confidence".into());
        } else {
            a[4] = 1.;
        }
    }
    let mut result = vec![0; w * h];
    let source = if mode == 4 {
        concat!(include_str!("../native/quad.glsl"), "\0")
    } else {
        concat!(include_str!("../native/scale.glsl"), "\0")
    };
    if unsafe {
        er_scale(
            source.as_ptr().cast(),
            a.as_ptr(),
            view.rgb.as_ptr(),
            previous,
            result.as_mut_ptr(),
        )
    } == 0
    {
        return Err("GL reconstruction failed".into());
    }
    Ok(result)
}
// Spatial-only reconstruction also supports an exact 4x footprint kernel.
// It is deliberately excluded from subpixel history and interpolation.
pub fn spatial(v: View, size: (usize, usize)) -> Result<Vec<u32>, String> {
    let source = v.scene;
    if size == (v.w * 4, v.h * 4) {
        let copy = View {
            rgb: v.rgb,
            scene: v.scene,
            w: v.w,
            h: v.h,
        };
        if let Ok(frame) = scale(copy, size, source, None, 0, 4) {
            return Ok(frame);
        }
    }
    scale(v, size, source, None, 0, 1)
}
#[derive(Default)]
pub struct History {
    last: Option<(Scene, usize, usize, Vec<u32>)>,
}
impl History {
    pub fn clear(&mut self) {
        self.last = None;
    }
    pub fn upsample(
        &mut self,
        v: View,
        size: (usize, usize),
        n: usize,
    ) -> Result<Vec<u32>, String> {
        let past = self.last.as_ref().map(|(s, w, h, rgb)| View {
            rgb,
            scene: s,
            w: *w,
            h: *h,
        });
        let s = v.scene.clone();
        let method = if n > 0 && past.as_ref().is_some_and(|p| *p.scene == s) {
            5
        } else {
            2
        };
        let frame = scale(v, size, &s, past, n, method)?;
        self.last = Some((s, size.0, size.1, frame.clone()));
        Ok(frame)
    }
}
fn luma(x: u32) -> f64 {
    (0.2126 * ((x >> 16) & 255) as f64
        + 0.7152 * ((x >> 8) & 255) as f64
        + 0.0722 * (x & 255) as f64)
        / 255.
}
pub fn score(refs: &[u32], out: &[u32], w: usize, h: usize) -> (f64, f64) {
    // Display-referred luma, disjoint 8x8 windows with population variance.
    let (mut err, mut total, mut windows) = (0., 0., 0.);
    for y in (0..h).step_by(8) {
        for x in (0..w).step_by(8) {
            let (mut a, mut b, mut aa, mut bb, mut ab, mut n) = (0., 0., 0., 0., 0., 0.);
            for row in y..(y + 8).min(h) {
                for col in x..(x + 8).min(w) {
                    let j = row * w + col;
                    let u = luma(refs[j]);
                    let v = luma(out[j]);
                    a += u;
                    b += v;
                    aa += u * u;
                    bb += v * v;
                    ab += u * v;
                    err += (u - v).powi(2);
                    n += 1.;
                }
            }
            a /= n;
            b /= n;
            total += ((2. * a * b + 1e-4) * (2. * (ab / n - a * b) + 9e-4))
                / ((a * a + b * b + 1e-4) * (aa / n - a * a + bb / n - b * b + 9e-4));
            windows += 1.;
        }
    }
    (-10. * (err / (w * h) as f64).log10(), total / windows)
}
fn assessment(name: &str, truth: &[u32], frame: &[u32], w: usize, h: usize) -> Result<(), String> {
    let (psnr, ssim) = score(truth, frame, w, h);
    report!("{name} {w}x{h} PSNR-Y {psnr:.3} SSIM-Y {ssim:.6}");
    save(&format!("evidence/v3/{name}.png"), frame, w, h)
}
pub fn lab() -> Result<(), String> {
    if !start_gpu() {
        return Err("Compute unavailable".into());
    }
    compute::Tuning::load().apply(true);
    let mut s = Scene::flagship();
    s.quality(1);
    let (w, h) = (960, 540);
    let (iw, ih) = (w / 2, h / 2);
    let mut reference = s.clone();
    reference.step = 0.018;
    reference.layers = 5;
    let mut truth = vec![];
    for i in 0..6 {
        system::cool();
        if system::stopped() {
            return Err("Interrupted".into());
        }
        accumulate(&mut truth, reference.pass(w, h, i, 0)?, i);
    }
    let truth = s.compose(&truth, w, h);
    save("evidence/v3/ground.png", &truth, w, h)?;
    let mut history = History::default();
    let mut prev: Option<Vec<u32>> = None;
    let mut original: Option<Vec<u32>> = None;
    for n in 0..6 {
        let input = s.compose(&s.pass(iw, ih, n, 0)?, iw, ih);
        let view = || View {
            scene: &s,
            w: iw,
            h: ih,
            rgb: &input,
        };
        if n == 0 {
            for (mode, name) in [(0, "bilinear"), (1, "spatial")] {
                let out = scale(view(), (w, h), &s, None, n, mode)?;
                assessment(name, &truth, &out, w, h)?;
            }
        }
        let old = original.as_ref().map(|rgb| View {
            rgb,
            w,
            h,
            scene: &s,
        });
        original = Some(scale(view(), (w, h), &s, old, n, 2)?);
        let output = history.upsample(view(), (w, h), n)?;
        if let Some(old) = prev {
            report!(
                "static jitter {n} frame delta {:.6}",
                output
                    .iter()
                    .zip(old)
                    .map(|(&x, y)| (luma(x) - luma(y)).abs())
                    .sum::<f64>()
                    / (w * h) as f64
            );
        }
        if n == 5 {
            assessment("history-old", &truth, original.as_ref().unwrap(), w, h)?;
            assessment("temporal", &truth, &output, w, h)?;
        }
        prev = Some(output);
    }
    let mut left = s.clone();
    left.yaw -= 0.17;
    left.time -= 55.;
    let mut right = s.clone();
    right.yaw += 0.17;
    right.time += 55.;
    let img = |scene: &Scene| -> Result<Vec<u32>, String> {
        Ok(scene.compose(&scene.pass(w, h, 0, 0)?, w, h))
    };
    let a = img(&left)?;
    let b = img(&right)?;
    let actual = img(&s)?;
    let frame = || {
        scale(
            View {
                rgb: &a,
                w,
                h,
                scene: &left,
            },
            (w, h),
            &s,
            Some(View {
                rgb: &b,
                w,
                h,
                scene: &right,
            }),
            0,
            3,
        )
    };
    let mut times = vec![];
    let mut generated = frame()?;
    for _ in 0..9 {
        let t = Instant::now();
        generated = frame()?;
        times.push(t.elapsed().as_secs_f64() * 1e3);
    }
    times.sort_by(f64::total_cmp);
    report!("EventFrame synthetic midpoint p50 {:.3} p89 {:.3} ms (two required source images excluded)",times[4],times[7]);
    assessment("held", &actual, &a, w, h)?;
    assessment("interpolated", &actual, &generated, w, h)?;
    assessment("midpoint", &actual, &actual, w, h)?;
    let mut changed = s.clone();
    changed.radius += 0.1;
    assert!(!compatible(&changed, &s));
    let mut s = s.clone();
    s.quality(0);
    for (iw, ih, w, h, count) in [
        (480, 270, 1920, 1080, 12),
        (960, 540, 3840, 2160, 5),
        (1920, 1080, 1920, 1080, 4),
    ] {
        let mut full = vec![];
        let mut post = vec![];
        let mut trace = vec![];
        let mut monitor = system::Monitor::new();
        system::cool();
        for i in 0..=count {
            if system::stopped() {
                return Err("Interrupted".into());
            }
            s.time = i as f64 * 50.;
            let t = Instant::now();
            let low = s.pass(iw, ih, 0, 0)?;
            let t1 = t.elapsed().as_secs_f64() * 1000.;
            let low = s.compose(&low, iw, ih);
            let before = Instant::now();
            let out = if iw == w {
                low
            } else {
                scale(
                    View {
                        scene: &s,
                        w: iw,
                        h: ih,
                        rgb: &low,
                    },
                    (w, h),
                    &s,
                    None,
                    0,
                    1,
                )?
            };
            let total = t.elapsed().as_secs_f64() * 1000.;
            if i > 0 {
                post.push(before.elapsed().as_secs_f64() * 1000.);
                trace.push(t1);
                full.push(total);
            }
            if i == count {
                save(
                    &format!("renders/blackwell-lab-{iw}-to-{w}.png"),
                    &out,
                    w,
                    h,
                )?;
            }
        }
        full.sort_by(f64::total_cmp);
        post.sort_by(f64::total_cmp);
        trace.sort_by(f64::total_cmp);
        report!("{}x{} -> {}x{}   n {} rays/frame {}   median trace {:.3} ms scale {:.3} ms full {:.3} ms max {:.3} ms effective {:.2} fps   {}",iw,ih,w,h,count,iw*ih,trace[count/2],post[count/2],full[count/2],full[count-1],count as f64*1000./full.iter().sum::<f64>(),monitor.snapshot());
    }
    Ok(())
}

// Offline EventFrame example: synthesis uses an upcoming frame so it adds a
// frame of lookahead. Never route its pixels into the live scientific viewer.
pub fn interpolation_demo() -> Result<(), String> {
    use std::{
        fs,
        io::Write,
        process::{Command, Stdio},
    };
    if !start_gpu() {
        return Err("GL required".into());
    }
    compute::Tuning::load().apply(true);
    let (w, h) = (768, 432);
    let mut cmd = Command::new("ffmpeg")
        .args([
            "-loglevel",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgra",
            "-video_size",
            "768x432",
            "-framerate",
            "48",
            "-i",
            "-",
            "-threads",
            "2",
            "-c:v",
            "libx264",
            "-crf",
            "15",
            "-pix_fmt",
            "yuv420p",
            "renders/blackwell-frame.part.mp4",
        ])
        .stdin(Stdio::piped())
        .spawn()
        .map_err(|e| e.to_string())?;
    let mut clip = cmd.stdin.take().unwrap();
    let mut source_log = String::from("index,kind,compute_ms\n");
    let path = |j: usize| {
        let t = j as f64 / 48.;
        let mut s = Scene::flagship();
        s.quality(1);
        s.yaw += 4. * (t - 0.5);
        s.fov += 2. * (t - 0.5);
        s.time += 700. * t;
        s
    };
    let actual = |s: &Scene| -> Result<Vec<u32>, String> {
        let mut mean = vec![];
        for i in 0..2 {
            accumulate(&mut mean, s.pass(w, h, i, 0)?, i);
        }
        Ok(s.compose(&mean, w, h))
    };
    let mut previous: Option<(Scene, Vec<u32>)> = None;
    let mut emit = |j: usize, kind: &str, ms: f64, pix: &[u32]| -> Result<(), String> {
        source_log.push_str(&format!("{j},{kind},{ms:.3}\n"));
        let raw = unsafe { std::slice::from_raw_parts(pix.as_ptr().cast::<u8>(), pix.len() * 4) };
        clip.write_all(raw).map_err(|e| e.to_string())
    };
    for j in (0..=48).step_by(2) {
        system::cool();
        if system::stopped() {
            drop(clip);
            let _ = cmd.wait();
            return Err("Interrupted".into());
        }
        let next = path(j);
        let start = Instant::now();
        let real = actual(&next)?;
        let ms = start.elapsed().as_secs_f64() * 1e3;
        if let Some((ref past, ref pixels)) = previous {
            let mid = path(j - 1);
            let t = Instant::now();
            let predicted = scale(
                View {
                    rgb: pixels,
                    w,
                    h,
                    scene: past,
                },
                (w, h),
                &mid,
                Some(View {
                    rgb: &real,
                    w,
                    h,
                    scene: &next,
                }),
                0,
                3,
            )?;
            emit(
                j - 1,
                "generated",
                t.elapsed().as_secs_f64() * 1e3,
                &predicted,
            )?;
            if j == 24 {
                let check = actual(&mid)?;
                assessment("demo-predicted", &check, &predicted, w, h)?;
                assessment("demo-held", &check, pixels, w, h)?;
            }
        }
        emit(j, "traced", ms, &real)?;
        previous = Some((next, real));
    }
    drop(clip);
    if !cmd.wait().map_err(|e| e.to_string())?.success() {
        return Err("FFmpeg demo failed".into());
    }
    fs::rename(
        "renders/blackwell-frame.part.mp4",
        "renders/blackwell-frame.mp4",
    )
    .map_err(|e| e.to_string())?;
    fs::write("evidence/v3/eventframe.csv", source_log).map_err(|e| e.to_string())
}
#[test]
fn reject_unreliable_reprojection() {
    let a = Scene::flagship();
    let mut b = a.clone();
    b.yaw += 0.25;
    assert!(compatible(&a, &b));
    b.spin += 0.01;
    assert!(!compatible(&a, &b));
    b = a.clone();
    b.lat += 0.003;
    assert!(!compatible(&a, &b));
    b = a.clone();
    b.time += 600.;
    assert!(!compatible(&a, &b));
}

// Compare identical disk times and alternating dispatch order. Includes readback.
pub fn playback() -> Result<(), String> {
    if !start_gpu() {
        return Err("Compute unavailable".into());
    }
    compute::Tuning::load().apply(true);
    let mut s = Scene::flagship();
    s.quality(0);
    let (iw, ih, w, h) = (480, 270, 1920, 1080);
    let mut times: [Vec<f64>; 3] = Default::default();
    let mut stages: [Vec<f64>; 3] = Default::default();
    let mut mon = system::Monitor::new();
    let mut max_err = 0u32;
    for i in 0..=24 {
        system::cool();
        if system::stopped() {
            return Err("Interrupted".into());
        }
        s.time = i as f64 * 50.;
        let mut outputs: [Vec<u32>; 3] = Default::default();
        for j in 0..3 {
            let slot = (i + j) % 3;
            let start = Instant::now();
            let raw = if slot == 0 {
                s.pass(iw, ih, 0, 0)?
            } else {
                let (v, hit) = compute::transfer(&s, iw, ih)?;
                if i > 0 {
                    assert!(hit);
                }
                v
            };
            let input = s.compose(&raw, iw, ih);
            let t = Instant::now();
            outputs[slot] = scale(
                View {
                    scene: &s,
                    w: iw,
                    h: ih,
                    rgb: &input,
                },
                (w, h),
                &s,
                None,
                0,
                if slot == 2 { 4 } else { 1 },
            )?;
            if i > 0 {
                stages[slot].push(t.elapsed().as_secs_f64() * 1e3);
                times[slot].push(start.elapsed().as_secs_f64() * 1e3);
            }
        }
        for (a, b) in outputs[1].iter().zip(&outputs[2]) {
            for sh in [0, 8, 16] {
                max_err = max_err.max(((a >> sh) & 255u32).abs_diff((b >> sh) & 255u32));
            }
        }
        if max_err > 1 {
            return Err(format!("Quad difference {max_err}"));
        }
        if i == 24 {
            report!(
                "480x270 -> 1920x1080, replay exceptions {}, quad max channel delta {} /255 {}",
                compute::overflow(),
                max_err,
                mon.snapshot()
            );
            let truth = s.compose(&s.pass(w, h, 0, 0)?, w, h);
            let (psnr, ssim) = score(&truth, &outputs[2], w, h);
            report!("Against native one-sample Explore PSNR-Y {psnr:.3} SSIM-Y {ssim:.6}");
            save("renders/blackwell-playback-1080.png", &outputs[2], w, h)?;
        }
    }
    for (i, label) in ["fresh", "replay", "replay-quad"].iter().enumerate() {
        let t = &mut times[i];
        t.sort_by(f64::total_cmp);
        stages[i].sort_by(f64::total_cmp);
        report!(
            "{label} n={} p50 {:.3} p95 {:.3} ms scale p50 {:.3} ms effective {:.2} fps",
            t.len(),
            (t[11] + t[12]) * 0.5,
            t[22],
            (stages[i][11] + stages[i][12]) * 0.5,
            24000. / t.iter().sum::<f64>()
        );
    }
    Ok(())
}
