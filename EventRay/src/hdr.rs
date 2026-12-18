// Creative display mapping. Input scene-linear RGB with assumed Rec.709 primaries.
// A 1000 cd/m² shoulder feeds BT.2100 PQ. No physical luminance calibration.
use std::{
    fs::{self, File},
    io,
    process::{Command, Stdio},
};
fn pq(nits: f32) -> f32 {
    let m = (nits / 10000.).clamp(0., 1.).powf(2610. / 16384.);
    ((3424. / 4096. + 2413. / 128. * m) / (1. + 2392. / 128. * m)).powf(2523. / 32.)
}
fn map(x: f32) -> f32 {
    pq(1000. * x / (4. + x))
}
fn yuv(c: &[f32], ex: f32) -> [f32; 3] {
    let r = map(ex * (0.627404 * c[0] + 0.329283 * c[1] + 0.043313 * c[2]));
    let g = map(ex * (0.069097 * c[0] + 0.91954 * c[1] + 0.011363 * c[2]));
    let b = map(ex * (0.016391 * c[0] + 0.088013 * c[1] + 0.895596 * c[2]));
    let y = 0.2627 * r + 0.678 * g + 0.0593 * b;
    [y, (b - y) / 1.8814, (r - y) / 1.4746]
}
pub fn write(path: &str, rgb: &[f32], w: usize, h: usize, ex: f32) -> Result<(), String> {
    if rgb.len() != 3 * w * h || w % 2 + h % 2 != 0 {
        return Err("Bad PQ frame dimensions".into());
    }
    let px = w * h;
    let mut raw = vec![0u8; px * 3];
    let mut set = |index: usize, value: f32| {
        raw[2 * index..2 * index + 2].copy_from_slice(&(value.round() as u16).to_le_bytes())
    };
    for j in (0..h).step_by(2) {
        for i in (0..w).step_by(2) {
            let first = j * w + i;
            let (mut u, mut v) = (0., 0.);
            for ix in [first, first + 1, first + w, first + w + 1] {
                let [l, cb, cr] = yuv(&rgb[3 * ix..], ex);
                set(ix, 64. + 876. * l);
                u += cb;
                v += cr;
            }
            let k = px + (j / 2) * (w / 2) + i / 2;
            set(k, 512. + 224. * u);
            set(k + px / 4, 512. + 224. * v);
        }
    }
    let tmp = format!("{path}.part");
    fs::write(&tmp, raw)
        .and_then(|_| fs::rename(tmp, path))
        .map_err(|e| e.to_string())
}
pub fn encode(
    dir: &str,
    out: &str,
    w: usize,
    h: usize,
    fps: usize,
    count: usize,
) -> Result<(), String> {
    let tmp = format!("{out}.part.mp4");
    let mut encoder=Command::new("ffmpeg").args(["-loglevel","error","-y","-f","rawvideo","-pixel_format","yuv420p10le","-video_size",&format!("{w}x{h}"),"-framerate",&fps.to_string(),"-i","pipe:0","-c:v","libx265","-preset","fast","-crf","15","-threads","2","-x265-params","log-level=error:pools=1:frame-threads=1:numa-pools=none:colorprim=9:transfer=16:colormatrix=9","-tag:v","hvc1","-color_primaries","bt2020","-color_trc","smpte2084","-colorspace","bt2020nc","-color_range","tv","-movflags","+faststart",&tmp]).stdin(Stdio::piped()).spawn().map_err(|e|e.to_string())?;
    let feed = (|| -> Result<(), String> {
        let mut input = encoder.stdin.take().ok_or("Missing input")?;
        for i in 0..count {
            crate::system::cool();
            if crate::system::stopped() {
                return Err("Encode interrupted".into());
            }
            let mut frame = File::open(format!("{dir}/{i:06}.yuv")).map_err(|e| e.to_string())?;
            if io::copy(&mut frame, &mut input).map_err(|e| e.to_string())? != (3 * w * h) as u64 {
                return Err("Short PQ frame".into());
            }
        }
        Ok(())
    })();
    let status = encoder.wait().map_err(|e| e.to_string())?;
    feed?;
    if !status.success() {
        return Err("HEVC Main 10 encoding failed. Frame queue retained".into());
    }
    fs::rename(tmp, out).map_err(|e| e.to_string())
}
#[test]
fn neutral_and_pq() {
    assert!(pq(0.) < 1e-5);
    assert!((pq(100.) - 0.5080784).abs() < 1e-5);
    assert!((pq(1000.) - 0.7518271).abs() < 1e-5);
    let [_, u, v] = yuv(&[1., 1., 1.], 1.);
    assert!(u.abs() + v.abs() < 1e-5);
}
