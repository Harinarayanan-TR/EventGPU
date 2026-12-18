// EventCompute. The GL context and its geometry table live on one OS thread.
use crate::{job, render::*, system};
use std::{cell::Cell, fs, time::Instant};
extern "C" {
    fn er_evict();
    fn er_overflow() -> u32;
    fn er_config(shape: i32, chunk: i32) -> i32;
    fn er_tile(x: i32, y: i32);
    fn er_cached(params: *const f64, out: *mut f32, op: i32, delta: f32) -> i32;
}
thread_local! {static KEY:Cell<Option<[f64;24]>>=const{Cell::new(None)};}
pub fn overflow() -> usize {
    unsafe { er_overflow() as usize }
}
pub fn transfer(s: &Scene, w: usize, h: usize) -> Result<(Vec<f32>, bool), String> {
    transfer_inner(s, w, h, true)
}
pub fn evict() {
    KEY.with(|key| key.set(None));
    unsafe {
        er_evict();
    }
}
pub fn transfer_inner(
    s: &Scene,
    w: usize,
    h: usize,
    disk: bool,
) -> Result<(Vec<f32>, bool), String> {
    if w == 0 || h == 0 || w > 4096 || h > 4096 || w * h > 819200 || s.preset == 5 {
        return Err("Not cacheable".into());
    }
    let p = s.params(w, h, 0);
    let mut k = p;
    k[13] = 0.;
    let mut base = k;
    let mut delta = 0f32;
    let mut hit = KEY.with(|key| {
        if let Some(old) = key.get() {
            if s.beta == 0. && s.preset < 8 {
                base[4] = old[4];
            }
            if old == base {
                delta = (k[4] - base[4]) as f32;
                return true;
            }
        }
        false
    });
    if !hit {
        system::headroom(w * h * 172)?;
        base = k;
        hit = disk && crate::cache::restore(&k);
    }
    let mut data = vec![0.; w * h * 3];
    if unsafe {
        er_cached(
            p.as_ptr(),
            data.as_mut_ptr(),
            if hit { 2 } else { 1 },
            delta,
        )
    } == 0
    {
        KEY.with(|key| key.set(None));
        return Err("Transfer table unavailable".into());
    }
    if !data.iter().all(|x| x.is_finite()) {
        KEY.with(|key| key.set(None));
        return Err("Invalid table radiance".into());
    }
    KEY.with(|key| key.set(Some(if hit { base } else { k })));
    Ok((data, hit))
}
#[derive(Clone, Copy, Debug)]
pub struct Tuning {
    pub workers: i32,
    pub tile: i32,
    pub group: i32,
    pub band: i32,
}
impl Tuning {
    pub fn load() -> Self {
        let default = Self {
            workers: job::cores(),
            tile: 32,
            group: 0,
            band: 65536,
        };
        let Ok(s) = fs::read_to_string("eventray.cfg") else {
            return default;
        };
        let n = s
            .split_whitespace()
            .filter_map(|x| x.parse::<i32>().ok())
            .collect::<Vec<_>>();
        if n.len() != 4
            || !(1..=job::cores()).contains(&n[0])
            || ![16, 32, 64].contains(&n[1])
            || !(0..4).contains(&n[2])
            || ![65536, 262144, 1048576].contains(&n[3])
        {
            return default;
        }
        Self {
            workers: n[0],
            tile: n[1],
            group: n[2],
            band: n[3],
        }
    }
    pub fn apply(&self, gl: bool) {
        unsafe {
            er_tile(self.tile, 8);
            if gl {
                er_config(self.group, self.band);
            }
        }
    }
}
pub fn rmse(a: &[f32], b: &[f32]) -> f64 {
    assert_eq!(a.len(), b.len());
    (a.iter()
        .zip(b)
        .map(|(a, b)| (*a as f64 - *b as f64).powi(2))
        .sum::<f64>()
        / a.len() as f64)
        .sqrt()
}
pub fn tune() -> Result<(), String> {
    let mut s = Scene::flagship();
    s.quality(0);
    let gl = start_gpu();
    let mut best = Tuning::load();
    let mut mon = system::Monitor::new();
    let mut fastest = f64::MAX;
    let reference = s.pass(192, 108, 0, 1)?;
    for &(threads, tile) in &[(1, 32), (2, 32), (3, 32), (4, 32), (4, 16), (4, 64)] {
        if threads > job::cores() {
            continue;
        }
        std::thread::sleep(std::time::Duration::from_millis(500));
        system::cool();
        if system::stopped() {
            return Err("Stopped".into());
        }
        unsafe {
            er_tile(tile, 8);
        }
        let start = Instant::now();
        for _ in 0..3 {
            if reference != s.pass(192, 108, 0, threads)? {
                return Err("CPU mismatch".into());
            }
        }
        let ms = start.elapsed().as_secs_f64() * 1000. / 3.;
        report!("CPU {threads} {tile}x8 {ms:.3} ms   {}", mon.snapshot());
        if ms < fastest {
            fastest = ms;
            best.workers = threads;
            best.tile = tile;
        }
    }
    if gl {
        fastest = f64::MAX;
        let (w, h) = (512, 288);
        let cpu = s.pass(w, h, 0, best.workers)?;
        for &(group, band) in &[
            (0, 65536),
            (0, 262144),
            (1, 262144),
            (2, 262144),
            (3, 262144),
        ] {
            system::cool();
            if system::stopped() {
                return Err("Stopped".into());
            }
            if unsafe { er_config(group, band) } == 0 {
                continue;
            }
            let start = Instant::now();
            let gpu = s.pass(w, h, 0, 0)?;
            let compile = start.elapsed().as_secs_f64() * 1e3;
            let err = rmse(&cpu, &gpu);
            let mut times = vec![];
            for _ in 0..9 {
                let t = Instant::now();
                std::hint::black_box(s.pass(w, h, 0, 0)?);
                times.push(t.elapsed().as_secs_f64() * 1e3);
            }
            times.sort_by(f64::total_cmp);
            report!("GL shape {group} band {band} first {compile:.2} ms p50 {:.2} p89 {:.2} RMSE {err:.6}   {}",times[4],times[7],mon.snapshot());
            if err < 0.04 && times[4] < fastest {
                fastest = times[4];
                best.group = group;
                best.band = band;
            }
        }
    }
    report!("selected {best:?}");
    fs::write(
        "eventray.cfg",
        format!(
            "{} {} {} {}\n",
            best.workers, best.tile, best.group, best.band
        ),
    )
    .map_err(|e| e.to_string())
}
pub fn reuse_test() -> Result<(), String> {
    if !start_gpu() {
        return Err("GL unavailable".into());
    }
    Tuning::load().apply(true);
    let mut s = Scene::flagship();
    s.quality(0);
    let mut mon = system::Monitor::new();
    for &(w, h) in &[(480, 270), (960, 540)] {
        system::cool();
        let t = Instant::now();
        let (_, hit) = transfer_inner(&s, w, h, false)?;
        assert!(!hit);
        report!(
            "table {w}x{h} build {:.2}ms {} MiB",
            t.elapsed().as_secs_f64() * 1e3,
            w * h * 160 / 1048576
        );
        report!("overflow {} of {} paths", overflow(), w * h);
        let (mut direct, mut replay) = (vec![], vec![]);
        let mut error = 0f64;
        for i in 0..20 {
            system::cool();
            if system::stopped() {
                return Err("Stopped".into());
            }
            s.time = i as f64 * 92.;
            let t = Instant::now();
            let a = s.pass(w, h, 0, 0)?;
            direct.push(t.elapsed().as_secs_f64() * 1e3);
            let t = Instant::now();
            let (b, hit) = transfer(&s, w, h)?;
            replay.push(t.elapsed().as_secs_f64() * 1e3);
            assert!(hit);
            error = error.max(rmse(&a, &b));
            if i == 15 {
                for (name, buf) in [("direct", &a), ("replay", &b)] {
                    save(
                        &format!("evidence/v3/{name}-{w}.png"),
                        &s.compose(buf, w, h),
                        w,
                        h,
                    )?;
                }
            }
        }
        direct.sort_by(f64::total_cmp);
        replay.sort_by(f64::total_cmp);
        report!("direct p50 {:.3} p95 {:.3} ms | cached p50 {:.3} p95 {:.3} ms speedup {:.2} max rms {error:.8} {}",direct[10],direct[18],replay[10],replay[18],direct[10]/replay[10],mon.snapshot());
        s.spin += 0.001;
        assert!(!transfer(&s, w, h)?.1);
    }
    Ok(())
}
