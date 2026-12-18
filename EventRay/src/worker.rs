use crate::{compute, job, render::*, scaling, system};
use std::sync::{
    atomic::{AtomicU64, Ordering},
    mpsc::{channel, Receiver, Sender},
};
use std::time::Instant;
pub static LATEST: AtomicU64 = AtomicU64::new(1);
pub extern "C" fn obsolete(id: u64) -> i32 {
    (LATEST.load(Ordering::Relaxed) != id) as i32
}
#[derive(Clone, PartialEq)]
pub struct Request {
    pub scene: Scene,
    pub w: usize,
    pub h: usize,
    pub cpu: bool,
    pub max: bool,
    pub revision: u64,
    pub use_table: bool,
    pub motion: bool,
    pub output: Option<(usize, usize)>,
}
pub struct Frame {
    pub pixels: Vec<u32>,
    pub w: usize,
    pub h: usize,
    pub internal: (usize, usize),
    pub n: usize,
    pub ms: f64,
    pub gpu: bool,
    pub revision: u64,
    pub replay: bool,
    pub fused: bool,
    pub preferred: usize,
    pub tuned: bool,
    pub limited: bool,
    pub rays: usize,
}
// Keep the worker's EGL context lifetime strictly inside the SDL window
// lifetime, including error returns and cancellation during refinement.
pub struct Worker {
    input: Option<Sender<Request>>,
    handle: Option<std::thread::JoinHandle<()>>,
}
impl Worker {
    pub fn submit(&self, req: Request) -> Result<(), String> {
        self.input
            .as_ref()
            .unwrap()
            .send(req)
            .map_err(|_| "Render worker disconnected".into())
    }
}
impl Drop for Worker {
    fn drop(&mut self) {
        LATEST.fetch_add(1, Ordering::Relaxed);
        drop(self.input.take());
        if let Some(h) = self.handle.take() {
            if h.join().is_err() {
                eprintln!("EventRay rendering worker terminated unexpectedly");
            }
        }
    }
}
pub fn start() -> (Worker, Receiver<Result<Frame, String>>) {
    let (send, requests) = channel::<Request>();
    let (frames, recv) = channel();
    let handle = std::thread::spawn(move || {
        let mut available = start_gpu();
        let tuning = compute::Tuning::load();
        tuning.apply(available);
        let profile = if available {
            crate::discovery::Profile::load()
        } else {
            crate::discovery::Profile::default()
        };
        let mut previous = None;
        let mut mean = vec![];
        let mut n = 0;
        let mut history = scaling::History::default();
        let mut cache_possible = true;
        let mut hot = false;
        let mut low = false;
        let mut watch = Instant::now();
        let mut thr = system::throttle();
        for req in requests {
            if system::stopped() {
                break;
            }
            if previous.as_ref() != Some(&req) {
                n = 0;
            }
            if watch.elapsed().as_millis() > 600 {
                let counter = system::throttle();
                let t = system::temp();
                low = system::pressured();
                if low && available {
                    compute::evict();
                    history.clear();
                }
                hot = low || counter > thr || t >= 86 || (hot && t > 81);
                thr = counter;
                watch = Instant::now();
            }
            let Request {
                ref scene,
                w,
                h,
                cpu,
                max,
                revision,
                use_table,
                motion,
                output,
            } = req;
            let start = Instant::now();
            let mut threads = if max {
                tuning.workers
            } else {
                (job::cores() - 1).max(1)
            };
            if hot {
                threads = threads.min(2);
            }
            let mut gpu = available && !cpu;
            let mut replay = false;
            let id = if scene.layers > 1 { revision } else { 0 };
            let mut adjusted = scene.clone();
            let tuned = gpu && motion && !use_table && scene.preset == 4 && scene.layers == 1;
            if tuned {
                adjusted.step = profile.step;
                adjusted.solver = profile.solver;
            }
            let scene = &adjusted;
            let mut packed = if tuned && profile.fused && n == 0 {
                crate::discovery::packed(scene, w, h).ok()
            } else {
                None
            };
            let fused = packed.is_some();
            let mut pass = if fused {
                Ok(Vec::new())
            } else if gpu && !low && use_table && cache_possible && n == 0 {
                match compute::transfer(scene, w, h) {
                    Ok((v, hit)) => {
                        replay = hit;
                        Ok(v)
                    }
                    Err(_) => {
                        cache_possible = false;
                        scene.pass(w, h, n, 0)
                    }
                }
            } else {
                scene.pass_for(w, h, n, if gpu { 0 } else { threads }, id)
            };
            if gpu && pass.is_err() {
                available = false;
                gpu = false;
                n = 0;
                pass = scene.pass(w, h, n, threads);
            }
            let result = pass.map(|buf| {
                let internal = (w, h);
                let mut size = internal;
                let pixels = if let Some(out) = output.filter(|_| gpu) {
                    let rgb = packed.take().unwrap_or_else(|| scene.compose(&buf, w, h));
                    let view = scaling::View {
                        scene,
                        w,
                        h,
                        rgb: &rgb,
                    };
                    let reconstructed = if use_table && out == (w * 4, h * 4) {
                        history.clear();
                        scaling::spatial(view, out)
                    } else {
                        history.upsample(view, out, n)
                    };
                    match reconstructed {
                        Ok(pixels) => {
                            size = out;
                            pixels
                        }
                        Err(_) => {
                            history.clear();
                            rgb
                        }
                    }
                } else if let Some(rgb) = packed.take() {
                    history.clear();
                    rgb
                } else {
                    history.clear();
                    accumulate(&mut mean, buf, n);
                    scene.compose(&mean, w, h)
                };
                n += 1;
                Frame {
                    pixels,
                    w: size.0,
                    h: size.1,
                    internal,
                    n,
                    ms: start.elapsed().as_secs_f64() * 1000.,
                    gpu,
                    revision,
                    replay,
                    fused,
                    tuned: profile != crate::discovery::Profile::default(),
                    limited: hot,
                    preferred: if tuned { profile.width } else { 480 },
                    rays: if replay { compute::overflow() } else { w * h },
                }
            });
            previous = Some(req);
            if frames.send(result).is_err() {
                break;
            }
        }
    });
    (
        Worker {
            input: Some(send),
            handle: Some(handle),
        },
        recv,
    )
}
