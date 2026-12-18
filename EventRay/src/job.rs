use crate::{render::*, system::*};
use std::{
    fs::{self, File},
    io::{Read, Write},
    path::Path,
    process::Command,
    time::Instant,
};
pub const HELP: &str = "EVENT HORIZON  /  EventRay 4.0
./run.sh singularity | experience | singularity-film | probe | eventisa | tune4 | queue
event-horizon                              native workstation
event-horizon render OUT.png [options]     progressive still
event-horizon movie OUT.mp4 [options]      resumable flyby
event-horizon resume OUT.png|OUT.mp4        resume a desktop job
event-horizon bench [options]              compare CPU and GL
event-horizon discover | endurance | cache-test | lab-test | tune | reuse-test | sparse-test | scale-test | playback-test | frame-demo
--size WxH  --samples N  --backend auto|cpu|gpu  --threads 1..64  --overdrive
--mode explore|cinema|science|extreme|performance|ultra|imax   --style gargantua|eclipse|active|spectral|classic|infrared|radio|xray|polar|realism|cosmic|science|cinema
--spin -0.98..0.98  --mass solar_masses  --radius M  --lat deg  --lon deg
--yaw deg  --tilt deg  --fov deg  --outer M  --thick H/R  --light X  --sky X
--beta -0.95..0.95  --delay 0|1  --solver 0..2  --exposure X  --time seconds  --step 0.005..0.2  --layers 1..16  --adaptive  --tiles  --resume
--track flyby|arc|orbit|fall|flare  --seconds N  --fps N  --shutter 0..1  --speed X  --path-fraction 0..1  --keys PATH.csv  --hdr";
#[derive(Clone)]
pub struct Job {
    pub scene: Scene,
    pub w: usize,
    pub h: usize,
    pub samples: usize,
    pub scale_to: Option<(usize, usize)>,
    pub shutter: f64,
    pub adaptive: bool,
    pub imax: bool,
    pub tiles: bool,
    pub backend: String,
    pub threads: i32,
    pub out: String,
    pub keys: Option<Vec<crate::path::Key>>,
    pub hdr: bool,
    pub resume: bool,
    pub fps: usize,
    pub seconds: f64,
    pub speed: f64,
    pub fraction: f64,
    pub track: usize,
}
fn pick(x: &str, options: &[&str]) -> Result<usize, String> {
    options
        .iter()
        .position(|v| *v == x)
        .ok_or_else(|| format!("Invalid choice {x}"))
}
fn number(x: &str, min: f64, max: f64) -> Result<f64, String> {
    x.parse()
        .ok()
        .filter(|n| (min..=max).contains(n))
        .ok_or_else(|| format!("Expected {min}..{max}, got {x}"))
}
fn integer(x: &str, min: usize, max: usize) -> Result<usize, String> {
    x.parse()
        .ok()
        .filter(|n| (min..=max).contains(n))
        .ok_or_else(|| format!("Expected integer {min}..{max}, got {x}"))
}
pub fn cores() -> i32 {
    std::thread::available_parallelism()
        .map_or(1, |n| n.get() as i32)
        .min(64)
}
impl Job {
    pub fn parse(args: &[String]) -> Result<Self, String> {
        let movie = args[0] == "movie";
        let bench = args[0] == "bench";
        let mut it = args[1..].iter();
        let out = if bench {
            "".to_owned()
        } else {
            it.next().ok_or(HELP)?.clone()
        };
        if !bench && !out.ends_with(if movie { ".mp4" } else { ".png" }) {
            return Err("Output must end in .png or .mp4 for the selected command".into());
        }
        let mut scene = if !bench && !args.iter().any(|v| v == "--style") {
            Scene::flagship()
        } else {
            Scene::default()
        };
        if movie && scene.preset < 4 {
            scene.spin = 0.72;
        }
        let mut j = Self {
            scene,
            scale_to: None,
            shutter: 0.,
            adaptive: false,
            imax: false,
            tiles: false,
            w: if bench { 480 } else { 1920 },
            h: if bench { 270 } else { 1080 },
            samples: if movie || bench { 3 } else { 8 },
            backend: "auto".into(),
            threads: (cores() - 1).max(1),
            out,
            keys: None,
            hdr: false,
            resume: false,
            fps: 30,
            seconds: 20.,
            speed: 1600.,
            fraction: 1.,
            track: 0,
        };
        let mut mode = if movie || bench { 1 } else { 3 };
        let mut step = None;
        let mut layers = None;
        // Set style defaults before explicit overrides, independent of flag order.
        for pair in args.windows(2) {
            if pair[0] == "--style" {
                j.scene.style(pick(
                    &pair[1],
                    &[
                        "realism",
                        "cosmic",
                        "science",
                        "cinema",
                        "gargantua",
                        "active",
                        "spectral",
                        "classic",
                        "infrared",
                        "radio",
                        "xray",
                        "polar",
                        "eclipse",
                    ],
                )?);
            }
        }
        while let Some(k) = it.next() {
            if k == "--tiles" && !movie && !bench {
                j.tiles = true;
                continue;
            }
            if k == "--adaptive" && !movie && !bench {
                j.adaptive = true;
                continue;
            }
            if k == "--hdr" && !bench {
                j.hdr = true;
                continue;
            }
            if k == "--resume" {
                j.resume = true;
                continue;
            }
            if k == "--overdrive" {
                j.threads = crate::compute::Tuning::load().workers;
                continue;
            }
            let v = it.next().ok_or_else(|| format!("Missing value for {k}"))?;
            let s = &mut j.scene;
            match k.as_str() {
                "--track" if movie => j.track = pick(v, &crate::path::TRACK_KEYS)?,
                "--keys" if movie => j.keys = Some(crate::path::read(v)?),
                "--size" => {
                    let (a, b) = v.split_once('x').ok_or("Use WxH")?;
                    j.w = integer(a, 16, 8192)?;
                    j.h = integer(b, 16, 8192)?;
                }
                "--samples" => j.samples = integer(v, 1, 65536)?,
                "--threads" => j.threads = integer(v, 1, 64)? as i32,
                "--backend" => {
                    pick(v, &["cpu", "gpu", "auto"])?;
                    j.backend = v.clone();
                }
                "--mode" => {
                    mode = pick(
                        v,
                        &[
                            "explore",
                            "cinema",
                            "science",
                            "extreme",
                            "performance",
                            "ultra",
                            "imax",
                        ],
                    )?
                }
                "--style" => (),
                "--beta" => s.beta = number(v, -0.95, 0.95)?,
                "--delay" => s.delay = integer(v, 0, 1)? != 0,
                "--solver" => s.solver = integer(v, 0, 2)?,
                "--step" => step = Some(number(v, 0.005, 0.2)?),
                "--layers" => layers = Some(integer(v, 1, 16)?),
                "--spin" => s.spin = number(v, -0.98, 0.98)?,
                "--mass" => s.mass = number(v, 1., 1e11)?,
                "--time" => s.time = number(v, -1e10, 1e10)?,
                "--lat" => s.lat = number(v, -89.9, 89.9)?,
                "--lon" => s.lon = number(v, -360., 360.)?,
                "--yaw" => s.yaw = number(v, -360., 360.)?,
                "--tilt" => s.tilt = number(v, -90., 90.)?,
                "--radius" => s.radius = number(v, 3., 1000.)?,
                "--fov" => s.fov = number(v, 1., 140.)?,
                "--outer" => s.outer = number(v, 10., 150.)?,
                "--thick" => s.thick = number(v, 0.002, 0.25)?,
                "--light" => s.light = number(v, 0., 100.)?,
                "--sky" => s.sky = number(v, 0., 100.)?,
                "--exposure" => s.exposure = number(v, 0.001, 100.)? as f32,
                "--seconds" => j.seconds = number(v, 0.1, 600.)?,
                "--fps" => j.fps = integer(v, 1, 120)?,
                "--shutter" if movie => j.shutter = number(v, 0., 1.)?,
                "--speed" => j.speed = number(v, -1e7, 1e7)?,
                "--path-fraction" => j.fraction = number(v, 0., 1.)?,
                _ => return Err(format!("Unknown option {k}")),
            }
        }
        j.imax = mode == 6;
        j.tiles =
            j.tiles || !movie && !bench && ((j.imax && j.backend != "cpu") || j.w * j.h > 16777216);
        if j.tiles {
            if j.adaptive
                || j.backend == "cpu"
                || mode == 2
                || mode == 4
                || mode == 5
                || j.w * j.h > 33554432
            {
                return Err(
                    "Native tiled export requires GL, uniform samples and at most 32 Mi pixels"
                        .into(),
                );
            }
            j.backend = "gpu".into();
        }
        if !j.tiles && j.w * j.h > 16777216 {
            return Err("Image exceeds 16 megapixel memory budget".into());
        }
        if movie && (j.w % 2 + j.h % 2 != 0) {
            return Err("Video dimensions must be even".into());
        }
        if j.keys.is_some() && j.track > 0 {
            return Err("Choose either track or CSV keys".into());
        }
        if j.adaptive {
            if j.backend == "cpu" || mode == 2 {
                return Err("Adaptive pilot requires GL outside Science".into());
            }
            j.backend = "gpu".into();
        }
        if mode == 4 || mode == 5 {
            if bench || j.hdr || j.backend == "cpu" {
                return Err("Use scale-test for benchmarks. Reconstructed exports require GL and 8-bit output.".into());
            }
            j.scale_to = Some((j.w, j.h));
            let factor = if mode == 4 { 4 } else { 2 };
            j.w = (j.w + factor - 1) / factor;
            j.h = (j.h + factor - 1) / factor;
            j.backend = "gpu".into();
        }
        j.scene.quality(mode);
        if let Some(x) = step {
            j.scene.step = x;
        }
        if let Some(x) = layers {
            j.scene.layers = x;
        }
        if mode == 2 && j.backend == "auto" {
            j.backend = "cpu".into();
        }
        Ok(j)
    }
    pub fn backend(&self) -> Result<i32, String> {
        if self.backend != "cpu" && start_gpu() {
            crate::compute::Tuning::load().apply(true);
            return Ok(0);
        }
        if self.backend == "gpu" {
            return Err("OpenGL compute unavailable".into());
        }
        crate::compute::Tuning::load().apply(false);
        Ok(self.threads)
    }
    fn finish(&self, path: &str, s: &Scene, mean: &[f32]) -> Result<(), String> {
        let image = s.compose(mean, self.w, self.h);
        if let Some((w, h)) = self.scale_to {
            let src = crate::scaling::View {
                scene: s,
                w: self.w,
                h: self.h,
                rgb: &image,
            };
            let out = crate::scaling::spatial(src, (w, h))?;
            png(path, &out, w, h)
        } else {
            png(path, &image, self.w, self.h)
        }
    }
    fn signature(&self, threads: i32) -> String {
        let mut key = format!(
            "EventRay-blackwell-1 {}x{} {:?} gpu={}",
            self.w,
            self.h,
            self.scene,
            threads == 0
        );
        if self.imax {
            key.push_str(" IMAX");
        }
        if let Some((w, h)) = self.scale_to {
            key.push_str(&format!(" scale {w}x{h}"));
        }
        if self.shutter > 0. {
            key.push_str(&format!(" shutter {}", self.shutter));
        }
        key
    }
    fn still(&self, threads: i32) -> Result<(), String> {
        let checkpoint = format!("{}.ehr", self.out);
        let mut sig = self.signature(threads);
        let mut pilot = None;
        let plan = if self.adaptive {
            cool();
            let t = Instant::now();
            let frame = self.scene.pass(self.w, self.h, 0, threads)?;
            let selection = crate::sparse::Plan::new(&frame, self.w, self.h);
            sig.push_str(&format!(" adaptive {}", selection.key));
            report!("Adaptive pilot and selection {} rays {:.3} ms. Remaining passes sample one quarter.",self.w*self.h,t.elapsed().as_secs_f64()*1e3);
            pilot = Some(frame);
            Some(selection)
        } else {
            None
        };
        let (start, mut mean) = if self.resume {
            load(&checkpoint, &sig, self.w * self.h * 3)?
        } else {
            (0, vec![])
        };
        if start > 0 {
            drop(pilot.take());
        }
        if start > self.samples {
            return Err("Checkpoint already exceeds requested sample count".into());
        }
        let now = Instant::now();
        let mut monitor = Monitor::new();
        for n in start..self.samples {
            cool();
            if stopped() {
                if n > 0 {
                    checkpoint_write(&checkpoint, &sig, n, &mean)?;
                }
                break;
            }
            let t = Instant::now();
            let rays = if let Some(ref plan) = plan {
                if n == 0 {
                    mean = pilot.take().unwrap();
                    0
                } else {
                    plan.update(&self.scene, self.w, self.h, n, &mut mean)?
                }
            } else {
                accumulate(&mut mean, self.scene.pass(self.w, self.h, n, threads)?, n);
                self.w * self.h
            };
            let dt = t.elapsed().as_secs_f64();
            let i = n + 1;
            if rays == 0 {
                report!(
                    "pass 1/{} pilot complete, time reported above   {}",
                    self.samples,
                    monitor.snapshot()
                );
            } else {
                report!(
                    "pass {i}/{} {:.2} ms {:.3} Mray/s ETA {:.1}s   {}",
                    self.samples,
                    dt * 1000.,
                    rays as f64 / dt.max(1e-9) / 1e6,
                    now.elapsed().as_secs_f64() * (self.samples - i) as f64 / (i - start) as f64,
                    monitor.snapshot()
                );
            }
            if i == 1 || i % 4 == 0 || i == self.samples || stopped() {
                checkpoint_write(&checkpoint, &sig, i, &mean)?;
            }
            if i == 1 || i % 4 == 0 || stopped() {
                let scale = (self.w.max(self.h) / 800).max(1);
                let (w, h) = (self.w / scale, self.h / scale);
                let mut preview = vec![0.; 3 * w * h];
                for y in 0..h {
                    for x in 0..w {
                        let idx = 3 * scale * (y * self.w + x);
                        let j = 3 * (y * w + x);
                        preview[j..j + 3].copy_from_slice(&mean[idx..idx + 3]);
                    }
                }
                png(
                    &format!("{}.preview.png", self.out),
                    &self.scene.compose(&preview, w, h),
                    w,
                    h,
                )?;
            }
            if stopped() {
                break;
            }
        }
        if stopped() {
            return Err("Cancelled. Resume from the last saved pass with --resume".into());
        }
        self.still_finish(&mean)
    }
    fn still_finish(&self, mean: &[f32]) -> Result<(), String> {
        if self.hdr {
            let path = format!("{}.pfm", self.out);
            let tmp = format!("{path}.part");
            let mut out = std::io::BufWriter::new(File::create(&tmp).map_err(err)?);
            write!(out, "PF\n{} {}\n-1.0\n", self.w, self.h).map_err(err)?;
            for line in mean.chunks_exact(self.w * 3).rev() {
                for value in line {
                    out.write_all(&value.to_le_bytes()).map_err(err)?;
                }
            }
            out.flush().map_err(err)?;
            fs::rename(tmp, path).map_err(err)?;
        }
        self.finish(&self.out, &self.scene, &mean)
    }
    fn movie(&self, threads: i32) -> Result<(), String> {
        let dir = format!("{}.frames", self.out);
        let count = ((self.seconds * self.fps as f64).round() as usize).max(1);
        let manifest = format!("{dir}/config");
        let mut sig = format!(
            "{} {} {} {} {} {}",
            self.signature(threads),
            count,
            self.fps,
            self.samples,
            self.speed,
            self.fraction
        );
        sig.push_str(&format!(" track {}", self.track));
        if self.hdr {
            sig.push_str(" PQ1");
            report!(
                "PQ BT.2020 Main10 source frames require {} MiB",
                self.w * self.h * 3 * count >> 20
            );
        }
        if let Some(ref keys) = self.keys {
            sig.push_str(&format!(" {:?}", keys));
        }
        if self.resume {
            if fs::read_to_string(&manifest).map_err(err)? != sig {
                return Err("Frame queue settings differ".into());
            }
        } else {
            fs::create_dir(&dir)
                .map_err(|e| format!("{dir}: {e}. Use --resume for matching jobs"))?;
            fs::write(&manifest, sig).map_err(err)?;
        }
        extern "C" {
            fn er_free_disk(path: *const i8) -> u64;
        }
        let disk = std::ffi::CString::new(dir.as_str()).map_err(|e| e.to_string())?;
        let pixels = self.scale_to.map_or(self.w * self.h, |(w, h)| w * h);
        let reserve = (1u64 << 30) + pixels as u64 * 5;
        let mut done = 0;
        let now = Instant::now();
        let mut monitor = Monitor::new();
        for f in 0..count {
            let path = format!("{dir}/{f:06}.{}", if self.hdr { "yuv" } else { "png" });
            if self.resume
                && Path::new(&path).exists()
                && (!self.hdr
                    || fs::metadata(&path).map_err(err)?.len() == (self.w * self.h * 3) as u64)
            {
                continue;
            }
            if unsafe { er_free_disk(disk.as_ptr()) } < reserve {
                return Err("Less than 1 GiB free after next frame. Queue retained".into());
            }
            let mut scene = self.scene.clone();
            let t = self.fraction * f as f64 / ((count - 1).max(1) as f64);
            if let Some(ref keys) = self.keys {
                scene.follow(t, keys);
            } else {
                scene.track(self.track, t);
            }
            scene.time += self.speed * f as f64 / self.fps as f64;
            let mut mean = vec![];
            for n in 0..self.samples {
                cool();
                if stopped() {
                    return Err("Cancelled at frame boundary. Use --resume".into());
                }
                let mut at = scene.clone();
                if self.shutter > 0. {
                    let offset = ((n as f64 + 0.5) / self.samples as f64 - 0.5) * self.shutter;
                    let fraction = self.fraction * (f as f64 + offset) / (count - 1).max(1) as f64;
                    if let Some(ref keys) = self.keys {
                        at.follow(fraction, keys);
                    } else {
                        at.track(self.track, fraction);
                    }
                    at.time += offset * self.speed / self.fps as f64;
                }
                let mut block = if threads == 0 && self.w * self.h > 262144 {
                    crate::imax::movie_pass(&at, self.w, self.h, n)?
                } else {
                    at.pass(self.w, self.h, n, threads)?
                };
                if self.imax && threads == 0 {
                    crate::imax::refine(&at, self.w, self.h, 0, n, &mut block);
                }
                accumulate(&mut mean, block, n);
            }
            if self.hdr {
                crate::hdr::write(&path, &mean, self.w, self.h, scene.exposure)?;
            } else {
                self.finish(&path, &scene, &mean)?;
            }
            done += 1;
            report!(
                "frame {}/{} ETA {:.1}s   {}",
                f + 1,
                count,
                now.elapsed().as_secs_f64() * (count - f - 1) as f64 / done as f64,
                monitor.snapshot()
            );
        }
        if self.hdr {
            return crate::hdr::encode(&dir, &self.out, self.w, self.h, self.fps, count);
        }
        let path = format!("{}.part.mp4", self.out);
        let ok = Command::new("ffmpeg")
            .args([
                "-loglevel",
                "error",
                "-y",
                "-framerate",
                &self.fps.to_string(),
                "-i",
                &format!("{dir}/%06d.png"),
                "-frames:v",
                &count.to_string(),
                "-c:v",
                "libx264",
                "-threads",
                "3",
                "-crf",
                "16",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                &path,
            ])
            .status()
            .map_err(err)?
            .success();
        if !ok {
            return Err("FFmpeg failed. Frames retained".into());
        }
        fs::rename(path, &self.out).map_err(err)
    }
    pub fn run(&self, cmd: &str) -> Result<(), String> {
        headroom(self.w * self.h * if self.adaptive { 72 } else { 48 })?;
        let _lock = Inhibit::active();
        if cmd == "bench" {
            return self.bench();
        }
        let threads = self.backend()?;
        if let Some((w, h)) = self.scale_to {
            headroom(w * h * 40)?;
            report!("EventScale spatial reconstruction to {w}x{h}, internal ray grid follows");
        }
        report!(
            "{}x{} {} | {} | {:?}",
            self.w,
            self.h,
            if self.adaptive {
                let pixels = self.w * self.h;
                let rays = pixels + (self.samples - 1) * (pixels / 4);
                format!(
                    "{} passes, {:.3} mean spp, {rays} image rays",
                    self.samples,
                    rays as f64 / pixels as f64
                )
            } else {
                format!("{} spp", self.samples)
            },
            if threads == 0 {
                "GPU".into()
            } else {
                format!("CPU x{threads}")
            },
            self.scene
        );
        if cmd == "movie" {
            self.movie(threads)
        } else if self.tiles {
            let mean = crate::imax::tiled(self, &self.signature(threads))?;
            self.still_finish(&mean)
        } else {
            self.still(threads)
        }
    }
    fn bench(&self) -> Result<(), String> {
        let gpu = self.backend()? == 0;
        let mut reference = vec![];
        report!(
            "{}x{} {} frames {:?} cores={}",
            self.w,
            self.h,
            self.samples,
            self.scene,
            cores()
        );
        let mut backends = vec![self.threads];
        if gpu {
            backends.push(0);
        }
        for threads in backends {
            cool();
            let first = self.scene.pass(self.w, self.h, 0, threads)?;
            if threads > 0 {
                reference = first;
            } else {
                let rms = |a: &[f32], b: &[f32]| {
                    (a.iter()
                        .zip(b)
                        .map(|(a, b)| (*a as f64 - *b as f64).powi(2))
                        .sum::<f64>()
                        / a.len() as f64)
                        .sqrt()
                };
                let channels = |x: &[f32]| {
                    display(x, self.scene.exposure)
                        .iter()
                        .flat_map(|c| [c & 255, (c >> 8) & 255, (c >> 16) & 255])
                        .map(|v| v as f32 / 255.)
                        .collect::<Vec<_>>()
                };
                report!(
                    "GPU/CPU linear RMSE {:.7}   display RMSE {:.7}",
                    rms(&first, &reference),
                    rms(&channels(&first), &channels(&reference))
                );
            }
            let mut monitor = Monitor::new();
            let mut times = vec![];
            let mut peak = temp();
            for i in 0..self.samples {
                cool();
                if stopped() {
                    return Err("Cancelled".into());
                }
                let start = Instant::now();
                let frame = self.scene.pass(self.w, self.h, i, threads)?;
                let trace = start.elapsed().as_secs_f64();
                std::hint::black_box(self.scene.compose(&frame, self.w, self.h));
                times.push((trace, start.elapsed().as_secs_f64()));
                peak = peak.max(temp());
            }
            let dt = times.iter().map(|x| x.0).sum::<f64>() / self.samples as f64;
            let full = times.iter().map(|x| x.1).sum::<f64>() / self.samples as f64;
            report!("{}   rays {}   mean trace {:.3} ms   with post {:.3} ms   {:.2} fps   {:.3} Mray/s   peak {} C   {}",if threads==0{"GL".into()}else{format!("CPU x{threads}")},self.w*self.h*self.samples,dt*1e3,full*1e3,1./full,(self.w*self.h)as f64/dt/1e6,peak,monitor.snapshot());
        }
        Ok(())
    }
}
fn err(e: std::io::Error) -> String {
    e.to_string()
}
pub fn png(path: &str, buf: &[u32], w: usize, h: usize) -> Result<(), String> {
    let temp = format!("{path}.part");
    save(&temp, buf, w, h)?;
    fs::rename(temp, path).map_err(err)
}
pub(crate) fn checksum(bytes: &[u8]) -> u32 {
    extern "C" {
        fn crc32(seed: u64, data: *const u8, len: u32) -> u64;
    }
    unsafe { crc32(0, bytes.as_ptr(), bytes.len() as u32) as u32 }
}
pub(crate) fn checkpoint_write(
    path: &str,
    sig: &str,
    n: usize,
    mean: &[f32],
) -> Result<(), String> {
    let tmp = format!("{path}.part");
    let mut file = File::create(&tmp).map_err(err)?;
    let bytes = unsafe { std::slice::from_raw_parts(mean.as_ptr().cast::<u8>(), mean.len() * 4) };
    file.write_all(sig.as_bytes())
        .and_then(|_| file.write_all(&(n as u32).to_le_bytes()))
        .and_then(|_| file.write_all(&checksum(bytes).to_le_bytes()))
        .and_then(|_| file.write_all(bytes))
        .and_then(|_| file.sync_all())
        .map_err(err)?;
    fs::rename(tmp, path).map_err(err)
}
pub(crate) fn load(path: &str, sig: &str, len: usize) -> Result<(usize, Vec<f32>), String> {
    let mut file = File::open(path).map_err(err)?;
    let mut head = vec![0; sig.len()];
    file.read_exact(&mut head).map_err(err)?;
    if head != sig.as_bytes() {
        return Err("Scene, backend or resolution changed".into());
    }
    let mut word = [0; 4];
    file.read_exact(&mut word).map_err(err)?;
    let n = u32::from_le_bytes(word) as usize;
    file.read_exact(&mut word).map_err(err)?;
    let mut mean = vec![0f32; len];
    let data = unsafe { std::slice::from_raw_parts_mut(mean.as_mut_ptr().cast::<u8>(), len * 4) };
    file.read_exact(data).map_err(err)?;
    if n == 0 || checksum(data) != u32::from_le_bytes(word) || !mean.iter().all(|x| x.is_finite()) {
        return Err("Damaged checkpoint".into());
    }
    Ok((n, mean))
}

pub fn resume_desktop(path: &str) -> Result<(), String> {
    let cmd = if path.ends_with(".mp4") {
        "movie"
    } else {
        "render"
    };
    let mut args = vec![cmd.to_owned(), path.to_owned()];
    let data = fs::read_to_string(format!("{path}.job")).map_err(err)?;
    // The user-selected path is the only export destination. Revalidate every option.
    args.extend(data.lines().map(str::to_owned));
    let mut job = Job::parse(&args)?;
    job.resume = if cmd == "movie" {
        Path::new(&format!("{path}.frames/config")).exists()
    } else {
        Path::new(&format!("{path}.ehr")).exists()
            || Path::new(&format!("{path}.tiles/config")).exists()
    };
    if Path::new(path).exists() {
        return Err("Output already exists. Select an unfinished desktop export.".into());
    }
    job.run(cmd)
}
