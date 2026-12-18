// Lossless event compaction. Keep b, E, count, sky and outgoing direction,
// then five floats per used event. Long paths are always retraced.
use crate::{compute, job, render::*, system};
use std::{
    collections::hash_map::DefaultHasher,
    fs,
    hash::{Hash, Hasher},
    time::Instant,
};
extern "C" {
    fn er_table_io(data: *mut f32, pixels: i32, upload: i32, misses: u32) -> i32;
    fn er_device() -> u32;
}
const ROOT: &str = "renders/eventcache";
fn token(key: &[f64; 24]) -> String {
    let mut h = DefaultHasher::new();
    for k in key {
        k.to_bits().hash(&mut h)
    }
    include_str!("../native/ray.glsl").hash(&mut h);
    include_str!("../native/compute.hpp").hash(&mut h);
    unsafe { er_device() }.hash(&mut h);
    format!("ER3a-{:016x}", h.finish())
}
fn name(key: &[f64; 24]) -> String {
    format!("{ROOT}/{}.evt", token(key))
}
fn addr(n: usize, i: usize, j: usize) -> usize {
    if j < 4 {
        32 * n + 4 * i + j
    } else if j == 4 {
        4 * i + 3
    } else {
        36 * n + 4 * i + 3
    }
}
fn pack(raw: &[f32], n: usize) -> Vec<u8> {
    let mut out = Vec::with_capacity(n * 80);
    let mut put = |x: f32| out.extend_from_slice(&x.to_le_bytes());
    for i in 0..n {
        for plane in [0, 1, 9] {
            for ch in 0..3 {
                put(raw[4 * (plane * n + i) + ch]);
            }
        }
        let count = raw[4 * i + 2] as usize;
        if count <= 6 {
            for j in 0..count {
                for ch in 0..4 {
                    put(raw[4 * ((2 + j) * n + i) + ch]);
                }
                put(raw[addr(n, i, j)]);
            }
        }
    }
    out
}
fn unpack(buf: &[u8], n: usize) -> Option<(Vec<f32>, u32)> {
    if buf.len() % 4 != 0 || buf.len() > 156 * n || buf.len() < 36 * n {
        return None;
    }
    let mut xs = buf.chunks_exact(4);
    let mut get = || {
        let x = f32::from_le_bytes(xs.next()?.try_into().ok()?);
        x.is_finite().then_some(x)
    };
    let mut raw = vec![0f32; 40 * n];
    let mut misses = 0;
    for i in 0..n {
        for plane in [0, 1, 9] {
            for ch in 0..3 {
                raw[4 * (plane * n + i) + ch] = get()?;
            }
        }
        let z = raw[4 * i + 2];
        if z.fract() != 0. || !(0. ..=327680.).contains(&z) {
            return None;
        }
        if z > 6. {
            misses += 1;
            continue;
        }
        for j in 0..z as usize {
            for ch in 0..4 {
                raw[4 * ((2 + j) * n + i) + ch] = get()?;
            }
            raw[addr(n, i, j)] = get()?;
        }
    }
    if xs.next().is_some() {
        return None;
    }
    Some((raw, misses))
}
fn decode(buf: &[u8], expected: &[u8], n: usize) -> Option<(Vec<f32>, u32)> {
    let payload = buf.strip_prefix(expected)?;
    let crc = u32::from_le_bytes(payload.get(..4)?.try_into().ok()?);
    let body = payload.get(4..)?;
    if job::checksum(body) != crc {
        return None;
    }
    unpack(body, n)
}
pub fn restore(key: &[f64; 24]) -> bool {
    let file = name(key);
    let n = key[0] as usize * key[1] as usize;
    let Ok(m) = fs::symlink_metadata(&file) else {
        return false;
    };
    if !m.is_file()
        || m.len() as usize > n * 156 + 64
        || system::headroom(n * 512).is_err()
        || system::pressured()
    {
        return false;
    }
    let Ok(buf) = fs::read(file) else {
        return false;
    };
    let Some((mut raw, misses)) = decode(&buf, token(key).as_bytes(), n) else {
        return false;
    };
    unsafe { er_table_io(raw.as_mut_ptr(), n as i32, 1, misses) == 1 }
}
fn save_table(key: &[f64; 24]) -> Result<usize, String> {
    let n = key[0] as usize * key[1] as usize;
    system::headroom(n * 640)?;
    let mut raw = vec![0f32; 40 * n];
    if unsafe { er_table_io(raw.as_mut_ptr(), n as i32, 0, 0) } == 0 {
        return Err("table readback".into());
    }
    let packed = pack(&raw, n);
    drop(raw);
    let mut file = token(key).into_bytes();
    file.extend_from_slice(&job::checksum(&packed).to_le_bytes());
    file.extend_from_slice(&packed);
    fs::create_dir_all(ROOT).map_err(|e| e.to_string())?;
    let path = name(key);
    let tmp = format!("{path}.{}.part", std::process::id());
    fs::write(&tmp, &file).map_err(|e| e.to_string())?;
    fs::rename(tmp, &path).map_err(|e| e.to_string())?;
    // Limit only files with our own cache prefix, extension and header.
    let mut files = vec![];
    for item in fs::read_dir(ROOT).map_err(|e| e.to_string())?.flatten() {
        let filename = item.file_name().to_string_lossy().to_string();
        if filename.len() != 25
            || !filename.starts_with("ER3a-")
            || !filename.ends_with(".evt")
            || !filename.as_bytes()[5..21]
                .iter()
                .all(|b| b.is_ascii_hexdigit())
        {
            continue;
        }
        let Ok(meta) = fs::symlink_metadata(item.path()) else {
            continue;
        };
        if !meta.is_file() {
            continue;
        }
        use std::io::Read;
        let mut header = [0; 21];
        if fs::File::open(item.path())
            .and_then(|mut f| f.read_exact(&mut header))
            .is_err()
            || !filename.as_bytes().starts_with(&header)
        {
            continue;
        }
        files.push((meta.modified().ok(), item.path(), meta.len()));
    }
    files.sort_by(|a, b| b.0.cmp(&a.0));
    let mut bytes = 0;
    for (i, (_, p, len)) in files.into_iter().enumerate() {
        bytes += len;
        if i >= 8 || bytes > 192 << 20 {
            let _ = fs::remove_file(p);
        }
    }
    Ok(file.len())
}
pub fn study() -> Result<(), String> {
    if !start_gpu() {
        return Err("GL required".into());
    }
    compute::Tuning::load().apply(true);
    let mut s = Scene::flagship();
    s.quality(0);
    for &(w, h) in &[(480, 270), (512, 283), (960, 540)] {
        system::cool();
        if system::stopped() {
            return Err("stopped".into());
        }
        s.lon = 0.;
        s.time = 0.;
        let k = s.params(w, h, 0);
        compute::evict();
        let t = Instant::now();
        let (a, _) = compute::transfer_inner(&s, w, h, false)?;
        let build = t.elapsed().as_secs_f64() * 1e3;
        let t = Instant::now();
        let bytes = save_table(&k)?;
        let save = t.elapsed().as_secs_f64() * 1e3;
        compute::evict();
        let t = Instant::now();
        let (b, hit) = compute::transfer(&s, w, h)?;
        let restore = t.elapsed().as_secs_f64() * 1e3;
        let err = compute::rmse(&a, &b);
        report!("{w}x{h} raw {} compact {bytes} build {build:.2} ms save {save:.2} ms restore+shade {restore:.2} ms disk={hit} RMS {err:.9}",160*w*h);
        if !hit || err > 0.00001 {
            return Err("Invalid round trip".into());
        }
        let mut baseline = vec![];
        let mut replay = vec![];
        let mut worst = 0f64;
        for i in 1..=12 {
            system::cool();
            if system::stopped() {
                return Err("stopped".into());
            }
            s.lon = i as f64 * 3.1;
            s.time = i as f64 * 55.;
            let t = Instant::now();
            let direct = s.pass(w, h, 0, 0)?;
            baseline.push(t.elapsed().as_secs_f64() * 1e3);
            let t = Instant::now();
            let (v, hit) = compute::transfer(&s, w, h)?;
            replay.push(t.elapsed().as_secs_f64() * 1e3);
            if !hit {
                return Err("rotation missed".into());
            }
            worst = worst.max(compute::rmse(&direct, &v));
            if w == 480 && i == 8 {
                for (label, pix) in [("fresh", direct), ("rotated", v)] {
                    crate::render::save(
                        &format!("evidence/v3/{label}.png"),
                        &s.compose(&pix, w, h),
                        w,
                        h,
                    )?;
                }
            }
        }
        baseline.sort_by(f64::total_cmp);
        replay.sort_by(f64::total_cmp);
        report!(
            "Rotation n=12 fresh p50 {:.3} cached p50 {:.3} ms RMS max {worst:.7} fallback {}",
            (baseline[5] + baseline[6]) * 0.5,
            (replay[5] + replay[6]) * 0.5,
            compute::overflow()
        );
        if worst > 0.005 {
            return Err("Unsafe rotation".into());
        }
        let mut moved = s.clone();
        moved.lat += 0.1;
        if compute::transfer(&moved, w, h)?.1 {
            return Err("missed invalidation".into());
        }
    }
    Ok(())
}
#[test]
fn malformed() {
    let mut raw = vec![0.; 80];
    raw[2] = 6.;
    raw[6] = 8.;
    raw[addr(2, 0, 5)] = 22.;
    let packed = pack(&raw, 2);
    let (b, n) = unpack(&packed, 2).unwrap();
    assert_eq!(n, 1);
    assert_eq!(b, raw);
    assert!(unpack(&packed[4..], 2).is_none());
    let mut file = b"example".to_vec();
    file.extend(job::checksum(&packed).to_le_bytes());
    file.extend(&packed);
    assert!(decode(&file, b"example", 2).is_some());
    file[18] ^= 1;
    assert!(decode(&file, b"example", 2).is_none());
}
