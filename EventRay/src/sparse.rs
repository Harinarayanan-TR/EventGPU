use crate::{compute, render::*, scaling, system};
use std::time::Instant;
extern "C" {
    fn er_sparse(p: *const f64, ids: *const u32, count: i32, out: *mut f32) -> i32;
    fn er_selected_cpu(p: *const f64, ids: *const u32, count: i32, out: *mut f32);
}
// Pilot image drives importance. A weak central bias favors the observer's
// aim, while high contrast wins even for peripheral stars and thin arcs.
fn locations(img: &[f32], w: usize, h: usize) -> Vec<u32> {
    rank(img, w, h, 4)
}
fn rank(img: &[f32], w: usize, h: usize, divisor: usize) -> Vec<u32> {
    let lum = img
        .chunks_exact(3)
        .map(|x| {
            let y = 0.21 * x[0] + 0.72 * x[1] + 0.07 * x[2];
            (y / (0.18 + y)).sqrt()
        })
        .collect::<Vec<_>>();
    let mut ranks = Vec::with_capacity(w * h);
    for y in 0..h {
        for x in 0..w {
            let i = y * w + x;
            let a = lum[i];
            let near = [
                if y > 0 { i - w } else { i },
                if y + 1 < h { i + w } else { i },
                if x > 0 { i - 1 } else { i },
                if x + 1 < w { i + 1 } else { i },
            ];
            let contrast = near
                .iter()
                .map(|&j| (lum[j] - a).abs())
                .fold(0f32, f32::max);
            let r2 = ((x as f32 - 0.5 * w as f32).powi(2) + (y as f32 - 0.5 * h as f32).powi(2))
                / (h * h) as f32;
            let focus = 1. + 0.42 / (1. + 15. * r2);
            ranks.push(((contrast + 0.02 * a) * focus, i as u32));
        }
    }
    let limit = w * h / divisor;
    ranks.select_nth_unstable_by(limit, |a, b| b.0.total_cmp(&a.0));
    let mut items: Vec<_> = ranks[..limit].iter().map(|x| x.1).collect();
    items.sort_unstable();
    items
}
fn selected(
    s: &Scene,
    w: usize,
    h: usize,
    n: usize,
    index: &[u32],
    cpu: usize,
) -> Result<Vec<f32>, String> {
    let params = s.params(w, h, n);
    let mut data = vec![0.; index.len() * 3];
    let (first, last) = data.split_at_mut(cpu * 3);
    let (left, right) = index.split_at(cpu);
    let status = std::thread::scope(|scope| {
        if cpu > 0 {
            scope.spawn(|| unsafe {
                er_selected_cpu(
                    params.as_ptr(),
                    left.as_ptr(),
                    cpu as i32,
                    first.as_mut_ptr(),
                );
            });
        }
        unsafe {
            er_sparse(
                params.as_ptr(),
                right.as_ptr(),
                right.len() as i32,
                last.as_mut_ptr(),
            )
        }
    });
    if status == 0 || !data.iter().all(|v| v.is_finite()) {
        return Err("Sparse dispatch failed".into());
    }
    Ok(data)
}
pub fn test() -> Result<(), String> {
    if !start_gpu() {
        return Err("No GL context".into());
    }
    compute::Tuning::load().apply(true);
    let mut s = Scene::flagship();
    s.quality(1);
    let (w, h) = (480, 270);
    let pilot = s.pass(w, h, 0, 0)?;
    let indices = locations(&pilot, w, h);
    let warm = Instant::now();
    let a = selected(&s, w, h, 1, &indices, 0)?;
    report!(
        "{} prioritized rays, sparse cold {:.3} ms",
        indices.len(),
        warm.elapsed().as_secs_f64() * 1e3
    );
    let full = s.pass(w, h, 1, 0)?;
    let check = indices
        .iter()
        .flat_map(|&i| full[i as usize * 3..i as usize * 3 + 3].iter().copied())
        .collect::<Vec<_>>();
    let error = compute::rmse(&a, &check);
    report!("selected vs identical full dispatch linear RMSE {error:.7}");
    if error > 0.01 {
        return Err("invalid sparse correspondence".into());
    }
    let mut baseline = vec![];
    let mut monitor = system::Monitor::new();
    let mut detail = s.clone();
    detail.step = 0.02;
    detail.layers = 5;
    for i in 0..10 {
        system::cool();
        if system::stopped() {
            return Err("cancelled".into());
        }
        accumulate(&mut baseline, detail.pass(w, h, i, 0)?, i);
    }
    let reference = s.compose(&baseline, w, h);
    save("evidence/v3/adaptive-ref.png", &reference, w, h)?;
    for (label, cpu) in [
        ("two-uniform", 0),
        ("selective", 0),
        ("mixed", indices.len() / 64),
        ("hierarchy", 0),
        ("five-uniform", 0),
    ] {
        let mut timings = vec![];
        let mut frame = vec![];
        let sparse = label == "selective" || label == "mixed";
        let samples = if label == "two-uniform" { 2 } else { 5 };
        let mut rays = 0;
        for _ in 0..4 {
            system::cool();
            let start = Instant::now();
            frame = s.pass(w, h, 0, 0)?;
            rays = w * h;
            if label == "hierarchy" {
                rays += refine_levels(&s, w, h, &mut frame)?;
            } else if sparse {
                let list = locations(&frame, w, h);
                for n in 1..samples {
                    let samples = selected(&s, w, h, n, &list, cpu)?;
                    rays += list.len();
                    for (&idx, col) in list.iter().zip(samples.chunks_exact(3)) {
                        let j = idx as usize * 3;
                        for ch in 0..3 {
                            frame[j + ch] += (col[ch] - frame[j + ch]) / (n + 1) as f32;
                        }
                    }
                }
            } else {
                for n in 1..samples {
                    accumulate(&mut frame, s.pass(w, h, n, 0)?, n);
                    rays += w * h;
                }
            }
            timings.push(start.elapsed().as_secs_f64() * 1e3);
        }
        timings.sort_by(f64::total_cmp);
        let packed = s.compose(&frame, w, h);
        let (psnr, ssim) = scaling::score(&reference, &packed, w, h);
        report!("{label} {rays} rays CPU extra per pass {cpu} p50 {:.3} ms PSNR-Y {psnr:.3} SSIM-Y {ssim:.5} {}",(timings[1]+timings[2])*0.5,monitor.snapshot());
        save(&format!("evidence/v3/{label}.png"), &packed, w, h)?;
    }
    Ok(())
}
pub struct Plan {
    ids: Vec<u32>,
    pub key: u32,
}
impl Plan {
    pub fn new(buf: &[f32], w: usize, h: usize) -> Self {
        let ids = locations(buf, w, h);
        let key = ids
            .iter()
            .fold(2166136261u32, |sum, id| (sum ^ id).wrapping_mul(16777619));
        Self { ids, key }
    }
    pub fn update(
        &self,
        s: &Scene,
        w: usize,
        h: usize,
        n: usize,
        mean: &mut [f32],
    ) -> Result<usize, String> {
        let values = selected(s, w, h, n, &self.ids, 0)?;
        for (&idx, src) in self.ids.iter().zip(values.chunks_exact(3)) {
            let dst = &mut mean[3 * idx as usize..][..3];
            for i in 0..3 {
                dst[i] += (src[i] - dst[i]) / (n + 1) as f32;
            }
        }
        Ok(self.ids.len())
    }
}
#[test]
fn pilot_preserves_peripheral_detail() {
    let mut flat = vec![0.; 16 * 12 * 3];
    flat[15 * 3] = 10.;
    let ids = locations(&flat, 16, 12);
    assert_eq!(ids.len(), 48);
    assert!(ids.windows(2).all(|p| p[0] < p[1]));
    for i in [14, 15, 31] {
        assert!(ids.contains(&i))
    }
    assert_eq!(Plan::new(&flat, 16, 12).key, Plan::new(&flat, 16, 12).key);
}

// Half, quarter, eighth, eighth. Nested sampling keeps the per-pixel
// estimator denominator equal to n+1 without a separate count buffer.
fn refine_levels(s: &Scene, w: usize, h: usize, mean: &mut [f32]) -> Result<usize, String> {
    let mut list = rank(mean, w, h, 2);
    let mut shots = 0;
    let lum = |c: &[f32]| {
        let v = 0.21 * c[0] + 0.72 * c[1] + 0.07 * c[2];
        (v / (0.18 + v)).sqrt()
    };
    for n in 1..=4 {
        let batch = selected(s, w, h, n, &list, 0)?;
        shots += list.len();
        let mut next = Vec::with_capacity(list.len());
        for (&pos, src) in list.iter().zip(batch.chunks_exact(3)) {
            let dest = &mut mean[3 * pos as usize..][..3];
            if n <= 2 {
                next.push(((lum(src) - lum(dest)).abs(), pos));
            }
            for ch in 0..3 {
                dest[ch] += (src[ch] - dest[ch]) / (n + 1) as f32;
            }
        }
        if n <= 2 {
            let cut = list.len() / 2;
            next.select_nth_unstable_by(cut, |a, b| b.0.total_cmp(&a.0));
            list = next[..cut].iter().map(|x| x.1).collect();
            list.sort_unstable();
        }
    }
    Ok(shots)
}
