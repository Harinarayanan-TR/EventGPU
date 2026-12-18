// Stripe dispatch keeps original camera coordinates and Halton indices.
// Each committed stripe is independent. Bloom only runs on the assembled HDR.
use crate::{job::*, render::*, system::*};
use std::{fs, path::Path, time::Instant};
extern "C" {
    fn er_strip(p: *const f64, dst: *mut f32, first: i32, count: i32) -> i32;
    fn er_refine(p: *const f64, first: i32, rows: i32, out: *mut f32, tolerance: f64) -> i32;
}
pub fn refine(s: &Scene, w: usize, h: usize, first: usize, idx: usize, buf: &mut [f32]) -> usize {
    let params = s.params(w, h, idx);
    assert_eq!(buf.len() % (3 * w), 0);
    unsafe {
        er_refine(
            params.as_ptr(),
            first as i32,
            (buf.len() / (3 * w)) as i32,
            buf.as_mut_ptr(),
            0.00065,
        ) as usize
    }
}
pub fn tiled(job: &Job, signature: &str) -> Result<Vec<f32>, String> {
    let (w, h) = (job.w, job.h);
    let dir = format!("{}.tiles", job.out);
    let manifest = format!("{dir}/config");
    if job.resume {
        if fs::read_to_string(&manifest).map_err(|e| e.to_string())? != signature {
            return Err("Strip settings differ".into());
        }
    } else {
        fs::create_dir(&dir).map_err(|e| format!("{e}. Choose a new name or --resume"))?;
        fs::write(&manifest, signature).map_err(|e| e.to_string())?;
    }
    let rows = 128;
    let mut mon = Monitor::new();
    let start = Instant::now();
    let mut finished = 0;
    let mut skipped = 0;
    let mut total = 0;
    let mut double = 0;
    for y in (0..h).step_by(rows) {
        let height = rows.min(h - y);
        let count = 3 * w * height;
        let file = format!("{dir}/{y:05}.ehr");
        let sig = format!("{signature} {y} {height}");
        let (done, mut mean) = if job.resume && Path::new(&file).is_file() {
            load(&file, &sig, count)?
        } else {
            (0, vec![])
        };
        if done > job.samples {
            return Err("Sample target reduced".into());
        }
        skipped += done * height;
        for i in done..job.samples {
            cool();
            if stopped() {
                return Err("Stopped before next strip. Repeat with --resume".into());
            }
            headroom(count * 8)?;
            let mut block = vec![0f32; count];
            let p = job.scene.params(w, h, i);
            if unsafe { er_strip(p.as_ptr(), block.as_mut_ptr(), y as i32, height as i32) } == 0 {
                return Err("Strip dispatch failed".into());
            }
            if job.imax {
                double += refine(&job.scene, w, h, y, i, &mut block);
            }
            if !block.iter().all(|x| x.is_finite()) {
                return Err("Nonfinite strip".into());
            }
            accumulate(&mut mean, block, i);
            checkpoint_write(&file, &sig, i + 1, &mean)?;
            finished += height;
            total += height * w;
            if i + 1 == job.samples || stopped() {
                report!(
                    "row {}/{}  spp {}  traced {}  double {}  elapsed {:.2}s  ETA {:.1}s  {}",
                    y + height,
                    h,
                    i + 1,
                    total,
                    double,
                    start.elapsed().as_secs_f64(),
                    start.elapsed().as_secs_f64() * (job.samples * h - finished - skipped) as f64
                        / finished as f64,
                    mon.snapshot()
                );
            }
        }
    }
    headroom(w * h * 36)?;
    let mut image = Vec::with_capacity(3 * w * h);
    for y in (0..h).step_by(rows) {
        let height = rows.min(h - y);
        let (n, strip) = load(
            &format!("{dir}/{y:05}.ehr"),
            &format!("{signature} {y} {height}"),
            3 * w * height,
        )?;
        if n != job.samples {
            return Err("Incomplete strip".into());
        }
        image.extend_from_slice(&strip);
    }
    Ok(image)
}

// A multi-second frame can heat up well before its next sample boundary.
// Permit cancellation and package backoff inside the image, without
// advancing shutter time or changing absolute pixel coordinates.
pub fn movie_pass(scene: &Scene, w: usize, h: usize, n: usize) -> Result<Vec<f32>, String> {
    let p = scene.params(w, h, n);
    let mut raw = vec![0.; 3 * w * h];
    let rows = (131072 / w / 8).max(1) * 8;
    for (i, strip) in raw.chunks_mut(3 * w * rows).enumerate() {
        cool();
        if stopped() {
            return Err("Movie stopped between bands. Use --resume".into());
        }
        let ok = unsafe {
            er_strip(
                p.as_ptr(),
                strip.as_mut_ptr(),
                (i * rows) as i32,
                (strip.len() / (3 * w)) as i32,
            )
        };
        if ok == 0 || !strip.iter().all(|v| v.is_finite()) {
            return Err("Invalid movie band".into());
        }
    }
    Ok(raw)
}
