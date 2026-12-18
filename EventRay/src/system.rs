use std::{
    fs,
    process::{Child, Command, Stdio},
    sync::atomic::{AtomicBool, Ordering},
    thread,
    time::{Duration, Instant},
};
pub static STOP: AtomicBool = AtomicBool::new(false);
extern "C" fn stop(_: i32) {
    STOP.store(true, Ordering::Relaxed);
}
pub fn signals() {
    extern "C" {
        fn signal(n: i32, cb: extern "C" fn(i32)) -> usize;
    }
    unsafe {
        signal(2, stop);
        signal(15, stop);
    }
}
pub fn stopped() -> bool {
    STOP.load(Ordering::Relaxed)
}
fn read(path: &str) -> String {
    fs::read_to_string(path).unwrap_or_default()
}
fn field(s: &str, key: &str) -> u64 {
    s.lines()
        .find(|l| l.starts_with(key))
        .and_then(|l| l.split_whitespace().nth(1)?.parse().ok())
        .unwrap_or(0)
}
fn number(s: &str) -> u64 {
    read(s).trim().parse().unwrap_or(0)
}
pub fn temp() -> u64 {
    (0..16)
        .find_map(|i| {
            let path = format!("/sys/class/thermal/thermal_zone{i}");
            if read(&format!("{path}/type")).trim() == "x86_pkg_temp" {
                Some(number(&format!("{path}/temp")) / 1000)
            } else {
                None
            }
        })
        .unwrap_or(0)
}
pub fn throttle() -> u64 {
    number("/sys/devices/system/cpu/cpu0/thermal_throttle/package_throttle_count")
}
pub fn headroom(bytes: usize) -> Result<(), String> {
    let avail = field(&read("/proc/meminfo"), "MemAvailable:") * 1024;
    if bytes.saturating_add(192 << 20) > budget() {
        return Err("Request exceeds memory budget including driver reserve".into());
    }
    if avail != 0 && avail < (bytes as u64 + (1280 << 20)) {
        return Err("Too little free memory for this render".into());
    }
    Ok(())
}
pub fn cool() {
    if pressured() {
        thread::sleep(Duration::from_millis(250));
    }
    static PRIOR: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
    let current = throttle();
    let prior = PRIOR.swap(current, Ordering::Relaxed);
    let events = if prior == 0 {
        0
    } else {
        current.saturating_sub(prior)
    };
    let t = temp();
    if t >= 85 || events > 0 {
        eprintln!("Package at {t} C, cooling (throttle +{events})");
        if events > 0 {
            thread::sleep(Duration::from_millis(1500));
        }
        while temp() > 80 && !stopped() {
            thread::sleep(Duration::from_millis(400));
        }
    }
}
pub struct Inhibit(Option<Child>);
impl Inhibit {
    pub fn active() -> Self {
        let ch = Command::new("systemd-inhibit")
            .args([
                "--what=sleep",
                "--who=EventRay",
                "--why=Active frame render",
                "cat",
            ])
            .stdin(Stdio::piped())
            .stdout(Stdio::null())
            .spawn()
            .ok();
        Self(ch)
    }
}
impl Drop for Inhibit {
    fn drop(&mut self) {
        if let Some(c) = &mut self.0 {
            drop(c.stdin.take());
            let _ = c.wait();
        }
    }
}
fn busy() -> (u64, u64) {
    let numbers: Vec<u64> = read("/proc/stat")
        .lines()
        .next()
        .unwrap_or("")
        .split_whitespace()
        .skip(1)
        .take(8)
        .filter_map(|n| n.parse().ok())
        .collect();
    (
        numbers.iter().sum(),
        numbers.get(3).copied().unwrap_or(0) + numbers.get(4).copied().unwrap_or(0),
    )
}
fn gpu() -> Option<u64> {
    // i915 per-client engine time, de-duplicate file descriptors.
    let mut clients = std::collections::HashMap::new();
    for ent in fs::read_dir("/proc/self/fdinfo").ok()?.flatten() {
        let s = fs::read_to_string(ent.path()).unwrap_or_default();
        if s.contains("drm-engine-render:") {
            clients.insert(field(&s, "drm-client-id:"), field(&s, "drm-engine-render:"));
        }
    }
    if clients.is_empty() {
        None
    } else {
        Some(clients.values().sum())
    }
}
pub struct Monitor {
    at: Instant,
    cpu: (u64, u64),
    gpu: Option<u64>,
    throt: u64,
}
impl Monitor {
    pub fn new() -> Self {
        Self {
            at: Instant::now(),
            cpu: busy(),
            gpu: gpu(),
            throt: throttle(),
        }
    }
    pub fn snapshot(&mut self) -> String {
        let new = Self::new();
        let interval = new.cpu.0.saturating_sub(self.cpu.0).max(1);
        let cpu = 100u64.saturating_sub(new.cpu.1.saturating_sub(self.cpu.1) * 100 / interval);
        let gpu = match (self.gpu, new.gpu) {
            (Some(x), Some(y)) => format!(
                "{:.0}%",
                (y.saturating_sub(x) as f64 * 1e-7 / new.at.duration_since(self.at).as_secs_f64())
                    .min(100.)
            ),
            _ => "n/a".into(),
        };
        let ram = field(&read("/proc/self/status"), "VmRSS:") / 1024;
        let t = temp();
        let delta = new.throt.saturating_sub(self.throt);
        *self = new;
        format!("CPU {cpu}%   GPU {gpu}   {ram} MiB   {t}°C   THR +{delta}")
    }
}

static LIMIT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
pub fn budget() -> usize {
    let lim = LIMIT.load(Ordering::Relaxed);
    let mib = if lim == 0 {
        std::env::var("EVENTRAY_MIB")
            .ok()
            .and_then(|x| x.parse().ok())
            .unwrap_or(2500usize)
            .clamp(512, 3900)
    } else {
        lim
    };
    mib << 20
}
pub fn cycle_budget() {
    let mib = match budget() >> 20 {
        2500 => 3200,
        3200 => 3900,
        3900 => 1024,
        _ => 2500,
    };
    LIMIT.store(mib, Ordering::Relaxed);
}
pub fn available() -> usize {
    field(&read("/proc/meminfo"), "MemAvailable:") as usize * 1024
}
pub fn pressured() -> bool {
    let avail = available();
    let stall = read("/proc/pressure/memory")
        .lines()
        .find(|s| s.starts_with("full "))
        .and_then(|s| s.split_whitespace().nth(1))
        .and_then(|s| s.strip_prefix("avg10="))
        .and_then(|s| s.parse::<f64>().ok())
        .unwrap_or(0.);
    (avail != 0 && avail < 1280 << 20) || stall > 1.0
}
