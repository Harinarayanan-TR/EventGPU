use crate::{desktop::*, job, render::*, system, worker::*};
use std::{
    collections::HashSet,
    process::{Child, Command, Stdio},
    sync::mpsc,
    thread,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};
const BG: u32 = 0x101418;
const PANEL: u32 = 0x151a20;
const GRAY: u32 = 0x29313a;
const WHITE: u32 = 0xe9edf2;
const MUTE: u32 = 0x9ba7b4;
const WARM: u32 = 0xffbc83;
const ICE: u32 = 0x80deca;
const MODES: [&str; 6] = ["Explore", "Cinema", "Science", "Extreme", "Speed", "Ultra"];
const STYLES: [&str; 13] = [
    "Interstellar realism",
    "Cosmic spectacle",
    "Scientific visualization",
    "Cinematic exploration",
    "GARGANTUA",
    "Active nucleus · Jets",
    "Spectral disk",
    "GARGANTUA Classic",
    "Near IR  /  thermal",
    "Radio  /  synchrotron",
    "X-ray  /  corona",
    "Polarization proxy",
    "Eclipse  /  large format",
];
const LABELS: [&str; 18] = [
    "Spin",
    "Mass",
    "Disk radius",
    "Thickness",
    "Emission",
    "Starlight",
    "Exposure",
    "Elevation",
    "Azimuth",
    "Orbit radius",
    "Field of view",
    "Yaw",
    "Pitch",
    "Simulation time",
    "Step scale",
    "Layer samples",
    "Still samples",
    "Time rate",
];
#[derive(Copy, Clone, PartialEq, Debug)]
enum Action {
    Mode(usize),
    Tab(usize),
    Style,
    Hole,
    Panel,
    Play,
    Path,
    Full,
    Reset,
    Measure,
    Still,
    Movie,
    Overdrive,
    Slide(usize),
    Orbit,
    Look,
    Timeline,
    Cancel,
    Scale,
    LabView,
    Delay,
    Boost,
    Track,
    Imax,
    Length,
    Memory,
}
struct Button {
    action: Action,
    x: i32,
    y: i32,
    w: i32,
    h: i32,
}
struct Studio {
    scene: Scene,
    mode: usize,
    page: usize,
    panel: bool,
    full: bool,
    measure: bool,
    lab: usize,
    pin: Option<(i32, i32)>,
    track: usize,
    imax: bool,
    length: usize,
    drive: bool,
    playing: bool,
    path: bool,
    progress: f64,
    rate: f64,
    scale: usize,
    spp: usize,
    rev: u64,
    changed: Instant,
    frame: Option<Frame>,
    stats: String,
    fps: f64,
    buttons: Vec<Button>,
    drag: Option<Action>,
    last: (i32, i32),
    keys: HashSet<i32>,
    notice: String,
    export: Option<Child>,
    updates: Option<mpsc::Receiver<String>>,
    file: String,
}
impl Studio {
    fn new() -> Self {
        let mut scene = Scene::flagship();
        scene.quality(1);
        Self {
            scene,
            mode: 1,
            page: 0,
            panel: true,
            full: false,
            measure: false,
            lab: 0,
            pin: None,
            track: 1,
            imax: false,
            length: 0,
            drive: false,
            playing: false,
            path: false,
            progress: 0.,
            rate: 1600.,
            scale: 0,
            spp: 12,
            rev: 1,
            changed: Instant::now(),
            frame: None,
            stats: String::new(),
            fps: 0.,
            buttons: vec![],
            drag: None,
            last: (0, 0),
            keys: HashSet::new(),
            notice: String::new(),
            export: None,
            updates: None,
            file: String::new(),
        }
    }
    fn touch(&mut self) {
        self.rev += 1;
        LATEST.store(self.rev, std::sync::atomic::Ordering::Relaxed);
        self.changed = Instant::now();
    }
    fn dimensions(&self, (w, h): (i32, i32)) -> (i32, i32) {
        if self.full {
            (w, h)
        } else {
            (w - if self.panel { 268 } else { 0 }, h - 142)
        }
    }
    fn request(&self, size: (i32, i32), preview_width: f64) -> Option<Request> {
        let (vw, vh) = self.dimensions(size);
        let moving = self.changed.elapsed().as_millis() < 240 || self.playing;
        let fast = moving || self.mode == 0;
        let mut scene = self.scene.clone();
        if fast {
            scene.quality(0);
        }
        let use_table = self.playing
            && (!self.path || self.track == 2)
            && self.drag.is_none()
            && self.keys.is_empty()
            && scene.preset != 5;
        let width = if use_table {
            if self.mode == 5 {
                720
            } else if self.mode == 4 {
                if (1280..=2432).contains(&vw) && vw % 4 == 0 && vh % 4 == 0 {
                    vw as usize / 4
                } else {
                    416
                }
            } else {
                512
            }
        } else if fast {
            preview_width.min(vw as f64) as usize
        } else {
            (vw as usize).min([560, 1440, 720, 1920, 512, 896][self.mode])
        };
        let height = (width * vh as usize / vw as usize).max(1);
        let target = if fast {
            1
        } else {
            [1, 6, 2, self.spp, 4, 8][self.mode]
        };
        if let Some(f) = &self.frame {
            if f.revision == self.rev
                && f.internal == (width, height)
                && f.n >= target
                && f.gpu == (self.mode != 2 || moving)
            {
                return None;
            }
            if f.revision == self.rev && f.internal == (width, height) && f.n >= target && !f.gpu {
                return None;
            }
        }
        Some(Request {
            scene,
            w: width,
            h: height,
            cpu: self.mode == 2 && !moving,
            max: self.drive,
            use_table,
            motion: moving,
            output: if self.mode >= 4 {
                Some((vw as usize, vh as usize))
            } else {
                None
            },
            revision: self.rev,
        })
    }
    fn range(&self, id: usize) -> (f64, f64, f64, String) {
        let s = &self.scene;
        let (low, high, val, unit) = match id {
            0 => (-0.98, 0.98, s.spin, ""),
            1 => (4., 10., s.mass.log10(), ""),
            2 => (10., 60., s.outer, " M"),
            3 => (0.004, 0.12, s.thick, ""),
            4 => (0., 5., s.light, ""),
            5 => (0., 5., s.sky, ""),
            6 => (0.05, 3., s.exposure as f64, "×"),
            7 => (-89., 89., s.lat, "°"),
            8 => (-180., 180., s.lon, "°"),
            9 => (5., 110., s.radius, " M"),
            10 => (6., 105., s.fov, "°"),
            11 => (-180., 180., s.yaw, "°"),
            12 => (-89., 89., s.tilt, "°"),
            13 => (0., 60000., s.time, " s"),
            14 => (0.005, 0.18, s.step, ""),
            15 => (1., 12., s.layers as f64, ""),
            16 => (1., 64., self.spp as f64, ""),
            _ => (0., 6000., self.rate, "×"),
        };
        let label = match id {
            1 => format!("{:.2e} M☉", s.mass),
            3 | 14 => format!("{val:.3}"),
            13 | 15..=17 => format!("{val:.0}{unit}"),
            _ => format!("{val:.2}{unit}"),
        };
        (low, high, val, label)
    }
    fn set(&mut self, id: usize, t: f64) {
        let (min, max, _, _) = self.range(id);
        let x = min + (max - min) * t.clamp(0., 1.);
        let s = &mut self.scene;
        match id {
            0 => s.spin = x,
            1 => s.mass = 10f64.powf(x),
            2 => s.outer = x,
            3 => s.thick = x,
            4 => s.light = x,
            5 => s.sky = x,
            6 => s.exposure = x as f32,
            7 => s.lat = x,
            8 => s.lon = x,
            9 => s.radius = x,
            10 => s.fov = x,
            11 => s.yaw = x,
            12 => s.tilt = x,
            13 => s.time = x,
            14 => s.step = x,
            15 => s.layers = x.round() as usize,
            16 => self.spp = x.round() as usize,
            _ => self.rate = x,
        }
        self.touch();
    }
    fn hit(&mut self, action: Action, x: i32, y: i32, w: i32, h: i32) {
        self.buttons.push(Button { action, x, y, w, h });
    }
    fn button(
        &mut self,
        c: &Canvas,
        a: Action,
        x: i32,
        y: i32,
        w: i32,
        label: &str,
        selected: bool,
    ) {
        let hot =
            self.last.0 >= x && self.last.0 < x + w && self.last.1 >= y && self.last.1 < y + 28;
        c.rect(
            x,
            y,
            w,
            28,
            if selected {
                0x433329
            } else if hot {
                0x333e47
            } else {
                0x20272e
            },
        );
        c.text(
            x + 10,
            y + 19,
            13,
            if selected { WARM } else { WHITE },
            label,
        );
        self.hit(a, x, y, w, 28);
    }
    fn draw(&mut self, size: (i32, i32)) -> Canvas {
        let (w, h) = size;
        let (vw, vh) = self.dimensions(size);
        let c = Canvas::new(w, h);
        self.buttons.clear();
        let top = if self.full { 0 } else { 54 };
        if let Some(f) = &self.frame {
            c.image(&f.pixels, f.w, f.h, 0, top, vw, vh);
        }
        if self.full {
            return c;
        }
        c.rect(0, 0, w, 54, BG);
        c.rect(0, 53, w, 1, GRAY);
        c.circle(31, 26, 11., WARM, false);
        c.circle(31, 26, 7., WARM, false);
        c.line(13, 31, 49, 21, WHITE, 1.5);
        c.text(58, 32, 16, WHITE, "EVENT HORIZON");
        for (i, name) in MODES.iter().enumerate() {
            self.button(
                &c,
                Action::Mode(i),
                198 + i as i32 * 70,
                13,
                68,
                name,
                self.mode == i,
            );
        }
        self.button(
            &c,
            Action::Measure,
            w - 411,
            13,
            79,
            "Metrics",
            self.measure,
        );
        self.button(&c, Action::Full, w - 326, 13, 72, "Full  F", false);
        self.button(&c, Action::Panel, w - 248, 13, 75, "Panel", self.panel);
        self.button(&c, Action::Reset, w - 167, 13, 58, "Reset", false);
        self.button(
            &c,
            Action::Overdrive,
            w - 103,
            13,
            92,
            "Overdrive",
            self.drive,
        );
        if let Some(f) = &self.frame {
            let backend = if f.replay {
                "TABLE"
            } else if f.fused {
                "PACK"
            } else if f.gpu {
                "GL"
            } else {
                "CPU"
            };
            c.circle(22, 77, 3.2, ICE, true);
            c.text(
                34,
                81,
                11,
                WHITE,
                &format!(
                    "ER4   /   {backend}   {}×{}  {}   {} spp     G  Singularity",
                    f.internal.0,
                    f.internal.1,
                    if f.internal != (f.w, f.h) {
                        format!("→ {}×{}", f.w, f.h)
                    } else {
                        String::new()
                    },
                    f.n
                ),
            );
            let p = if f.revision != self.rev {
                0.
            } else {
                (f.n as f64 / [1, 6, 2, self.spp, 4, 8][self.mode] as f64).min(1.)
            };
            c.rect(0, top + vh - 2, (p * vw as f64) as i32, 2, ICE);
        }
        if self.measure && self.page != 3 {
            let s = &self.scene;
            let r = 1. + (1. - s.spin * s.spin).sqrt();
            let rg = s.mass * 1.476625;
            let (px, py) = self.last;
            let (x, y) = if px >= 0 && px < vw && py >= top && py < top + vh {
                (px, py - top)
            } else {
                (vw / 2, vh / 2)
            };
            let m = s.inspect(vw as usize, vh as usize, x, y);
            let status = match m[7] as i32 {
                -1 => "HORIZON",
                1 => "SKY",
                2 => "OPAQUE",
                _ => "STEP LIMIT",
            };
            c.circle(x, top + y, 6., ICE, false);
            c.rect(15, 96, 224, 267, BG);
            c.text(28, 119, 11, ICE, "BOYER-LINDQUIST   /   M");
            c.text(28, 245, 11, ICE, &format!("CURSOR RAY   /   {status}"));
            c.rect(28, 225, 194, 1, GRAY);
            for (i, line) in [
                format!("b  {:+.3}    q  {:.3}", m[0], m[1]),
                format!("RK4 steps  {:.0}", m[5]),
                format!("Equator    {:.0} crossings", m[6]),
                if m[3] > 0. {
                    format!("Peak gas   {:.3} M", m[3])
                } else {
                    "Peak gas   —".into()
                },
                if m[4] > 0. {
                    format!("Shift g    {:.4}", m[4])
                } else {
                    "Shift g    —".into()
                },
            ]
            .iter()
            .enumerate()
            {
                c.text(28, 266 + i as i32 * 19, 11, WHITE, line);
            }
            for (i, line) in [
                format!("Horizon    {r:.4} M"),
                format!("ISCO       {:.4} M", s.isco()),
                format!("GM/c²      {rg:.3e} km"),
                format!("GM/c³      {:.3} s", s.mass * 4.92549095e-6),
                format!("ZAMO lapse {:.5}", m[2]),
            ]
            .iter()
            .enumerate()
            {
                c.text(28, 141 + i as i32 * 19, 11, WHITE, line);
            }
        }
        if self.panel {
            c.rect(vw, 54, 268, vh, PANEL);
            c.rect(vw, 54, 1, vh, GRAY);
            let left = vw + 17;
            for (i, name) in ["Scene", "Camera", "Render", "Lab"].iter().enumerate() {
                self.button(
                    &c,
                    Action::Tab(i),
                    left + i as i32 * 59,
                    70,
                    57,
                    name,
                    self.page == i,
                );
            }
            let ids = match self.page {
                0 => {
                    self.button(
                        &c,
                        Action::Style,
                        left,
                        110,
                        234,
                        &format!("{}    ›", STYLES[self.scene.preset]),
                        false,
                    );
                    self.button(
                        &c,
                        Action::Hole,
                        left,
                        144,
                        234,
                        &format!(
                            "{}    ›",
                            if self.scene.spin == 0. {
                                "Schwarzschild"
                            } else {
                                "Kerr black hole"
                            }
                        ),
                        false,
                    );
                    0..7
                }
                1 => {
                    self.button(
                        &c,
                        Action::Path,
                        left,
                        110,
                        234,
                        if self.path {
                            "Follow selected track"
                        } else {
                            "Manual   /   Orbit + flight"
                        },
                        self.path,
                    );
                    c.text(left, 162, 11, MUTE, "L drag orbit    R drag look");
                    7..14
                }
                3 => {
                    self.button(
                        &c,
                        Action::LabView,
                        left,
                        105,
                        234,
                        [
                            "Photon explorer   ›",
                            "Anatomy & clocks   ›",
                            "Free fall   /   a = 0   ›",
                        ][self.lab],
                        true,
                    );
                    let (x, y) = self.pin.unwrap_or((vw / 2, vh / 3));
                    let (x, y) = (x.clamp(0, vw - 1), y.clamp(0, vh - 1));
                    if self.lab == 0 {
                        c.circle(x, y + 54, 7., ICE, false);
                        c.line(x - 13, y + 54, x + 13, y + 54, ICE, 1.);
                        c.line(x, y + 41, x, y + 67, ICE, 1.);
                    }
                    crate::lab::panel(&c, &self.scene, left, x, y, vh, self.lab);
                    self.button(
                        &c,
                        Action::Delay,
                        left,
                        430,
                        114,
                        if self.scene.delay {
                            "Slow light"
                        } else {
                            "Fast light"
                        },
                        self.scene.delay,
                    );
                    self.button(
                        &c,
                        Action::Boost,
                        left + 118,
                        430,
                        116,
                        &format!("β  {:+.2} c  ›", self.scene.beta),
                        false,
                    );
                    self.button(
                        &c,
                        Action::Track,
                        left,
                        464,
                        234,
                        &format!("Track    /    {}   ›", crate::path::TRACKS[self.track]),
                        self.path,
                    );
                    if vh > 475 {
                        c.text(
                            left,
                            515,
                            11,
                            MUTE,
                            if self.lab == 0 {
                                "Click image to select a ray"
                            } else {
                                "Space  /  play selected track"
                            },
                        );
                    }
                    0..0
                }
                _ => {
                    c.text(left, 126, 11, ICE, "INTEGRATION  /  RK4");
                    c.text(
                        left,
                        152,
                        12,
                        MUTE,
                        if self.mode == 2 {
                            "CPU   /   double precision"
                        } else {
                            "Auto   /   GPU preferred"
                        },
                    );
                    14..18
                }
            };
            let stride = ((vh - 132) / 7).min(49);
            for (i, id) in ids.enumerate() {
                let y = 195 + i as i32 * stride;
                let (a, b, val, label) = self.range(id);
                c.text(left, y, 13, WHITE, LABELS[id]);
                c.text(
                    left + 233 - label.chars().count() as i32 * 7,
                    y,
                    11,
                    WARM,
                    &label,
                );
                c.rect(left, y + 14, 232, 2, GRAY);
                let k = (((val - a) / (b - a)).clamp(0., 1.) * 232.) as i32;
                c.rect(left, y + 14, k, 2, 0xbb825c);
                c.circle(left + k, y + 15, 4., WARM, true);
                self.hit(Action::Slide(id), left - 4, y - 14, 240, 38);
            }
            if self.page == 2 {
                self.button(
                    &c,
                    Action::Scale,
                    left,
                    195 + 4 * stride,
                    234,
                    [
                        "1920 × 1080   ›",
                        "2560 × 1440   ›",
                        "3840 × 2160   ›",
                        "7680 × 4320   /   still",
                    ][self.scale],
                    false,
                );
                self.button(
                    &c,
                    Action::Imax,
                    left,
                    229 + 4 * stride,
                    114,
                    "IMAX   /  7",
                    self.imax,
                );
                self.button(
                    &c,
                    Action::Length,
                    left + 118,
                    229 + 4 * stride,
                    116,
                    ["20 s · 30 fps", "6 s · 24 fps", "4 s · 30 fps"][self.length],
                    false,
                );
                self.button(
                    &c,
                    Action::Memory,
                    left,
                    263 + 4 * stride,
                    234,
                    &format!("Budget  {} MiB    ›", system::budget() >> 20),
                    false,
                );
                if vh > 480 {
                    c.text(
                        left,
                        300 + 4 * stride,
                        11,
                        MUTE,
                        if self.imax {
                            "IMAX still   /   HDR + PNG"
                        } else {
                            "V   Eclipse     L   Lab     7   IMAX"
                        },
                    );
                }
                if vh > 505 {
                    if let Some(f) = &self.frame {
                        let status = if f.limited {
                            "Cooling"
                        } else if f.tuned {
                            "Tuned"
                        } else {
                            "Base"
                        };
                        let detail = if f.replay {
                            format!("Table {} MiB", f.internal.0 * f.internal.1 * 160 >> 20)
                        } else {
                            "Generated 0".into()
                        };
                        c.text(
                            left,
                            321 + 4 * stride,
                            11,
                            ICE,
                            &format!("{status}   /   {detail}"),
                        );
                    }
                }
            }
        }
        let y = h - 88;
        c.rect(0, y, w, 88, BG);
        c.rect(0, y, w, 1, GRAY);
        self.button(
            &c,
            Action::Play,
            16,
            y + 14,
            63,
            if self.playing { "Pause" } else { "Play" },
            self.playing,
        );
        self.button(
            &c,
            Action::Path,
            86,
            y + 14,
            78,
            if self.path {
                crate::path::TRACKS[self.track]
            } else {
                "Manual"
            },
            self.path,
        );
        c.text(
            181,
            y + 32,
            11,
            WARM,
            &format!("{:05.2} s", self.progress * self.duration()),
        );
        let span = w - 541;
        c.rect(252, y + 27, span, 2, GRAY);
        let k = (self.progress * span as f64) as i32;
        c.rect(252, y + 27, k, 2, WARM);
        for i in 0..=40 {
            let h = if i % 10 == 0 { 12 } else { 4 };
            c.rect(252 + span * i / 40, y + 28 - h / 2, 1, h, MUTE);
        }
        c.circle(252 + k, y + 28, 4.5, WARM, true);
        self.hit(Action::Timeline, 246, y + 6, span + 12, 40);
        if self.export.is_some() {
            self.button(
                &c,
                Action::Cancel,
                w - 267,
                y + 14,
                249,
                "Cancel export   /   keep progress",
                true,
            );
        } else {
            self.button(&c, Action::Still, w - 267, y + 14, 119, "Export PNG", false);
            self.button(&c, Action::Movie, w - 140, y + 14, 122, "Export MP4", true);
        }
        c.rect(0, h - 32, w, 1, GRAY);
        if let Some(f) = &self.frame {
            c.text(
                17,
                h - 12,
                11,
                ICE,
                &format!(
                    "{}  {:5.1} ms   {:.2} Mray/s",
                    if self.fps == 0. && f.revision == self.rev && !self.playing {
                        "Ready".into()
                    } else {
                        format!("{:4.1} FPS", self.fps)
                    },
                    f.ms,
                    f.rays as f64 / f.ms / 1000.
                ),
            );
        }
        c.text(282, h - 12, 11, MUTE, &self.stats);
        c.text(
            w - 326,
            h - 12,
            11,
            MUTE,
            if w < 1010 && self.notice.is_empty() {
                "WASD  Fly    P  Shot"
            } else if self.notice.is_empty() {
                "WASD  Fly    V  Eclipse    L  Lab    P  Shot"
            } else {
                &self.notice
            },
        );
        c
    }
    fn export(&mut self, movie: bool) -> Result<(), String> {
        if self.export.is_some() {
            return Ok(());
        }
        std::fs::create_dir_all("renders").map_err(|e| e.to_string())?;
        let stamp = timestamp();
        let path = format!("renders/{}.{}", stamp, if movie { "mp4" } else { "png" });
        let s = &self.scene;
        let mut cmd = Command::new(std::env::current_exe().map_err(|e| e.to_string())?);
        cmd.arg(if movie { "movie" } else { "render" })
            .arg(&path)
            .args([
                "--size",
                ["1920x1080", "2560x1440", "3840x2160", "7680x4320"][self.scale],
                "--style",
                [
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
                ][s.preset],
            ]);
        if movie && self.scale == 3 {
            return Err("8K available for stills only".into());
        }
        if movie {
            cmd.args([
                "--track",
                crate::path::TRACK_KEYS[self.track],
                "--shutter",
                "0.45",
                "--seconds",
                &self.duration().to_string(),
                "--fps",
                ["30", "24", "30"][self.length],
            ]);
        }
        cmd.env("EVENTRAY_MIB", (system::budget() >> 20).to_string());
        if self.imax {
            cmd.args(["--mode", "imax"]);
            if !movie {
                cmd.arg("--hdr").arg("--samples").arg(self.spp.to_string());
            }
        } else if self.mode >= 4 {
            cmd.args([
                "--mode",
                if self.mode == 4 {
                    "performance"
                } else {
                    "ultra"
                },
            ]);
        }
        if self.drive {
            cmd.arg("--overdrive");
        }
        if self.mode == 2 && !self.imax {
            cmd.args(["--backend", "cpu"]);
        }
        if !movie && !self.imax {
            cmd.arg("--samples")
                .arg(self.spp.to_string())
                .arg("--step")
                .arg(s.step.to_string())
                .arg("--layers")
                .arg(s.layers.to_string());
        }
        for (k, v) in [
            ("spin", s.spin),
            ("beta", s.beta),
            ("delay", s.delay as u8 as f64),
            ("mass", s.mass),
            ("radius", s.radius),
            ("lat", s.lat),
            ("lon", s.lon % 360.),
            ("yaw", s.yaw % 360.),
            ("tilt", s.tilt),
            ("fov", s.fov),
            ("outer", s.outer),
            ("thick", s.thick),
            ("light", s.light),
            ("sky", s.sky),
            ("exposure", s.exposure as f64),
            ("time", s.time),
            ("speed", self.rate),
        ] {
            cmd.arg(format!("--{k}")).arg(v.to_string());
        }
        // Keep exact slider values alongside the checkpoint. This is data, never a shell script.
        let options = cmd
            .get_args()
            .skip(2)
            .map(|v| v.to_string_lossy().into_owned())
            .collect::<Vec<_>>()
            .join("\n");
        std::fs::write(format!("{path}.job"), options).map_err(|e| e.to_string())?;
        eprintln!("To resume an interrupted export: ./run.sh resume {path}");
        let mut child = cmd
            .stdout(Stdio::piped())
            .spawn()
            .map_err(|e| e.to_string())?;
        let (send, read) = mpsc::channel();
        let log = child.stdout.take().unwrap();
        thread::spawn(move || {
            use std::io::{BufRead, BufReader};
            for line in BufReader::new(log).lines().map_while(Result::ok) {
                if line.starts_with("frame") || line.starts_with("pass") || line.starts_with("row")
                {
                    let _ = send.send(
                        line.split("   CPU")
                            .next()
                            .unwrap()
                            .chars()
                            .take(44)
                            .collect::<String>(),
                    );
                }
            }
        });
        self.playing = false;
        self.updates = Some(read);
        self.file = path;
        self.export = Some(child);
        self.notice = "Starting export".into();
        Ok(())
    }
    fn cancel(&mut self) {
        if let Some(child) = &mut self.export {
            extern "C" {
                fn kill(pid: i32, signal: i32) -> i32;
            }
            unsafe {
                kill(child.id() as i32, 2);
            }
            self.notice = "Stopping at a sample boundary".into();
        }
    }
    fn slide(&mut self, a: Action, x: i32, y: i32) {
        let (dx, dy) = (x - self.last.0, y - self.last.1);
        match a {
            Action::Orbit => {
                self.scene.lon = (self.scene.lon - dx as f64 * 0.25 + 540.) % 360. - 180.;
                self.scene.lat = (self.scene.lat + dy as f64 * 0.2).clamp(-89., 89.);
                self.path = false;
                self.touch();
            }
            Action::Look => {
                self.scene.yaw = (self.scene.yaw - dx as f64 * 0.12 + 540.) % 360. - 180.;
                self.scene.tilt = (self.scene.tilt + dy as f64 * 0.12).clamp(-89., 89.);
                self.path = false;
                self.touch();
            }
            Action::Slide(_) | Action::Timeline => {
                if let Some(b) = self.buttons.iter().find(|b| b.action == a) {
                    if let Action::Slide(id) = a {
                        self.set(id, (x - b.x - 4) as f64 / 232.);
                    } else {
                        self.progress = ((x - b.x - 6) as f64 / (b.w - 12) as f64).clamp(0., 1.);
                        self.scene.time = self.progress * self.duration() * self.rate;
                        if self.path {
                            self.scene.track(self.track, self.progress);
                        }
                        self.touch();
                    }
                }
            }
            _ => (),
        }
    }
    fn action(&mut self, a: Action, window: &Window) -> Result<(), String> {
        match a {
            Action::Mode(i) => {
                self.mode = i;
                self.scene.quality(i);
                self.touch();
            }
            Action::Tab(i) => self.page = i,
            Action::LabView => {
                self.lab = (self.lab + 1) % 3;
                if self.lab == 2 {
                    self.track = 3;
                    self.path = true;
                    self.progress = 0.;
                    self.scene.track(3, 0.);
                    self.touch();
                }
            }
            Action::Boost => {
                self.path = false;
                self.scene.beta = if self.scene.beta == 0. {
                    -0.3
                } else if self.scene.beta < 0. {
                    0.3
                } else {
                    0.
                };
                self.touch();
            }
            Action::Delay => {
                self.scene.delay = !self.scene.delay;
                self.touch();
            }
            Action::Track => {
                self.track = (self.track + 1) % 5;
                self.path = true;
                self.progress = 0.;
                self.scene.beta = 0.;
                self.scene.track(self.track, 0.);
                self.touch();
            }
            Action::Imax => {
                self.page = 2;
                self.panel = true;
                self.imax = !self.imax;
                if !self.imax && self.scale == 3 {
                    self.scale = 2;
                }
            }
            Action::Length => self.length = (self.length + 1) % 3,
            Action::Memory => system::cycle_budget(),
            Action::Panel => {
                self.panel = !self.panel;
                self.touch();
            }
            Action::Measure => self.measure = !self.measure,
            Action::Reset => {
                self.scene = Scene::flagship();
                self.scene.quality(self.mode);
                self.playing = false;
                self.pin = None;
                self.track = 1;
                self.lab = 0;
                self.progress = 0.;
                self.path = false;
                self.touch();
            }
            Action::Hole => {
                self.scene.spin = if self.scene.spin.abs() < 0.01 {
                    0.85
                } else if self.scene.spin > 0.8 {
                    0.46
                } else {
                    0.
                };
                self.touch();
            }
            Action::Style => {
                self.scene.style((self.scene.preset + 1) % STYLES.len());
                self.touch();
            }
            Action::Full => {
                window.full(!self.full)?;
                self.full = !self.full;
                self.touch();
            }
            Action::Overdrive => {
                self.drive = !self.drive;
                self.notice = if self.drive {
                    "Overdrive   /   all CPU workers"
                } else {
                    "Balanced   /   one CPU reserved"
                }
                .into();
                self.touch();
            }
            Action::Play => {
                self.playing = !self.playing;
                if self.progress >= 1. {
                    self.progress = 0.;
                    self.scene.time = 0.;
                }
                self.touch();
            }
            Action::Path => {
                self.path = !self.path;
                if self.path {
                    self.scene.track(self.track, self.progress);
                }
                self.touch();
            }
            Action::Scale => {
                self.scale = (self.scale + 1) % 4;
                if self.scale == 3 {
                    self.imax = true;
                }
            }
            Action::Still | Action::Movie => {
                if let Err(e) = self.export(a == Action::Movie) {
                    self.notice = e.chars().take(44).collect();
                }
            }
            Action::Cancel => self.cancel(),
            _ => (),
        }
        Ok(())
    }
    fn event(&mut self, event: Event, window: &Window) -> Result<bool, String> {
        let e = event.0;
        let (x, y) = (e[5], e[6]);
        match e[0] {
            0x100 => return Ok(false),
            0x200 => match e[3] & 255 {
                5 | 6 => self.touch(),
                13 => {
                    self.keys.clear();
                    self.drag = None;
                }
                14 => return Ok(false),
                _ => (),
            },
            0x300 => {
                self.keys.insert(x);
                if e[3] & 0xff00 == 0 {
                    match x {
                        27 => {
                            if self.full {
                                self.action(Action::Full, window)?
                            } else {
                                return Ok(false);
                            }
                        }
                        102 | 1073741892 => self.action(Action::Full, window)?,
                        32 => self.action(Action::Play, window)?,
                        9 => self.action(Action::Panel, window)?,
                        49..=54 => self.action(Action::Mode((x - 49) as usize), window)?,
                        103 => {
                            self.playing = false;
                            self.notice = match Command::new("./run.sh").arg("singularity").spawn()
                            {
                                Ok(mut lab) => {
                                    thread::spawn(move || {
                                        let _ = lab.wait();
                                    });
                                    "Opening Singularity lab".into()
                                }
                                Err(e) => format!("Launch failed, {e}"),
                            };
                        }
                        114 => self.action(Action::Reset, window)?,
                        55 => self.action(Action::Imax, window)?,
                        118 => {
                            self.scene
                                .style(if self.scene.preset == 12 { 4 } else { 12 });
                            self.scene.beta = 0.;
                            self.path = false;
                            self.playing = false;
                            self.touch();
                        }
                        108 => {
                            self.page = 3;
                            self.panel = true;
                            self.touch();
                        }
                        109 => self.action(Action::Measure, window)?,
                        112 => {
                            if let Some(f) = &self.frame {
                                let path = format!("renders/shot-{}.png", timestamp());
                                let result = std::fs::create_dir_all("renders")
                                    .map_err(|e| e.to_string())
                                    .and_then(|_| job::png(&path, &f.pixels, f.w, f.h));
                                self.notice = if result.is_ok() {
                                    path
                                } else {
                                    "Screenshot failed".into()
                                };
                            }
                        }
                        _ => (),
                    }
                }
            }
            0x301 => {
                self.keys.remove(&x);
            }
            0x400 => {
                if let Some(a) = self.drag {
                    self.slide(a, x, y);
                }
                self.last = (x, y);
            }
            0x401 => {
                self.last = (x, y);
                if let Some(a) = self
                    .buttons
                    .iter()
                    .find(|b| x >= b.x && x < b.x + b.w && y >= b.y && y < b.y + b.h)
                    .map(|b| b.action)
                {
                    if matches!(a, Action::Slide(_) | Action::Timeline) {
                        self.drag = Some(a);
                        self.slide(a, x, y);
                    } else {
                        self.action(a, window)?;
                    }
                } else {
                    let (w, h) = self.dimensions(window.size());
                    if !self.full
                        && self.page == 3
                        && self.panel
                        && self.lab == 0
                        && x < w
                        && y >= 54
                        && y < 54 + h
                        && e[4] & 255 == 1
                    {
                        self.pin = Some((x, y - 54));
                    } else if self.full || x < w && y >= 54 && y < 54 + h {
                        self.drag = Some(if e[4] & 255 == 3 {
                            Action::Look
                        } else {
                            Action::Orbit
                        });
                    }
                }
            }
            0x402 => self.drag = None,
            0x403 => {
                self.scene.fov = (self.scene.fov * 0.91f64.powi(x.clamp(-10, 10))).clamp(2., 130.);
                self.touch();
            }
            _ => (),
        }
        Ok(true)
    }
    fn duration(&self) -> f64 {
        [20., 6., 4.][self.length]
    }
    fn advance(&mut self, dt: f64) {
        if self.playing {
            self.progress = (self.progress + dt / self.duration()).min(1.);
            self.scene.time += dt * self.rate;
            if self.path {
                self.scene.track(self.track, self.progress);
            }
            if self.progress >= 1. {
                self.playing = false;
            }
            self.touch();
        }
        let d = |pos: u8, neg: u8| {
            ((self.keys.contains(&(pos as i32)) as i32 - self.keys.contains(&(neg as i32)) as i32)
                as f64)
                * dt
                * self.scene.radius
                * 0.45
        };
        let (f, r, h) = (d(b'w', b's'), d(b'd', b'a'), d(b'e', b'q'));
        if f != 0. || r != 0. || h != 0. {
            self.scene.fly_step(f, r, h);
            self.path = false;
            self.touch();
        }
    }
}
fn timestamp() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_millis()
}
pub fn run(smoke: bool) -> Result<(), String> {
    let mut window = Window::new(smoke)?;
    let mut s = Studio::new();
    let (sender, receiver) = crate::worker::start();
    let mut busy = false;
    let mut monitor = system::Monitor::new();
    let mut sample = Instant::now();
    let mut frames = 0;
    let start = Instant::now();
    let mut previous = start;
    let mut dirty = true;
    let mut width: f64 = 416.;
    let mut stage = if smoke && std::env::var_os("ER_LAB_TEST").is_some() {
        11
    } else {
        0
    };
    let mut cooling = false;
    let mut stage_at = start;
    let mut motion_frames = 0;
    let mut replay_frames = 0;
    let mut queued = Instant::now();
    let mut delays = vec![];
    let mut present_delays = vec![];
    let mut ready_stamp = None;
    let mut moving = false;
    while !system::stopped() {
        let size = window.size();
        if size.0 < 640 || size.1 < 420 {
            thread::sleep(Duration::from_millis(30));
            if let Some(ev) = poll() {
                if !s.event(ev, &window)? {
                    break;
                }
            }
            continue;
        }
        let mut quit = false;
        while let Some(ev) = poll() {
            if !s.event(ev, &window)? {
                quit = true;
                break;
            }
            dirty = true;
        }
        if quit {
            break;
        }
        let now = Instant::now();
        let dt = now.duration_since(previous).as_secs_f64().min(0.12);
        previous = now;
        s.advance(dt);
        if let Some(rx) = &s.updates {
            for line in rx.try_iter() {
                s.notice = line;
                dirty = true;
            }
        }
        if let Some(child) = &mut s.export {
            if let Some(status) = child.try_wait().map_err(|e| e.to_string())? {
                s.notice = if status.success() {
                    format!("Saved {}", s.file)
                } else {
                    format!("Stopped  /  {}", s.file)
                };
                s.export = None;
                s.updates = None;
                dirty = true;
            }
        }
        if sample.elapsed().as_secs_f64() >= 0.75 {
            s.stats = monitor.snapshot();
            let t = system::temp();
            cooling = t >= 85 || cooling && t > 80;
            if cooling {
                s.notice = "Cooling   /   render paused".into();
            } else if s.notice.starts_with("Cooling") {
                s.notice.clear();
            }
            s.fps = frames as f64 / sample.elapsed().as_secs_f64();
            frames = 0;
            sample = Instant::now();
            dirty = true;
        }
        if busy {
            match receiver.try_recv() {
                Ok(frame) => {
                    let f = match frame {
                        Err(e) if e == "stale CPU frame" => {
                            busy = false;
                            continue;
                        }
                        r => r?,
                    };
                    if moving && !f.replay {
                        let factor = (20. / f.ms).sqrt().clamp(0.86, 1.12);
                        width = (width * factor).clamp(192., (f.preferred + 128) as f64);
                    }
                    if stage == 7 {
                        motion_frames += 1;
                        replay_frames += f.replay as usize;
                        delays.push(queued.elapsed().as_secs_f64() * 1e3);
                    }
                    ready_stamp = Some(queued);
                    s.frame = Some(f);
                    frames += 1;
                    busy = false;
                    dirty = true;
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    return Err("Render worker disconnected".into())
                }
                Err(_) => (),
            }
        }
        let mut capture = None;
        if smoke {
            if start.elapsed().as_secs() > 190 {
                return Err(format!("Smoke timed out at {stage}"));
            }
            let ready = s.frame.as_ref().is_some_and(|f| f.revision == s.rev);
            let click = |x, y| {
                inject(0x401, x, y);
                inject(0x402, x, y);
            };
            let key = |k| {
                inject(0x300, k, 0);
                inject(0x301, k, 0);
            };
            let elapsed = stage_at.elapsed().as_millis();
            if (ready || stage == 7) && !busy {
                match stage {
                    11 if s.frame.as_ref().unwrap().n >= 2 => {
                        key(108);
                        stage = 12;
                    }
                    12 if s.page == 3 => {
                        click(636, 283);
                        stage = 13;
                    }
                    13 if s.pin.is_some() => {
                        capture = Some("evidence/v3/photon.png");
                        click(1130, 116);
                        stage = 14;
                    }
                    14 if s.lab == 1 => {
                        capture = Some("evidence/v3/anatomy.png");
                        click(1130, 116);
                        stage = 15;
                    }
                    15 if s.lab == 2 && s.frame.as_ref().unwrap().n >= 2 => {
                        capture = Some("evidence/v3/fall.png");
                        key(55);
                        stage = 16;
                    }
                    16 if s.imax => {
                        capture = Some("evidence/v3/studio.png");
                        click(1110, 390);
                        stage = 17;
                    }
                    17 => {
                        key(118);
                        stage = 18;
                    }
                    18 if s.scene.preset == 12 && s.frame.as_ref().unwrap().n >= 3 => {
                        capture = Some("evidence/v3/eclipse-ui.png");
                        stage = 19;
                    }
                    19 => {
                        stage = 10;
                        break;
                    }

                    0 if s.frame.as_ref().unwrap().n >= 3 && s.frame.as_ref().unwrap().w > 700 => {
                        capture = Some("evidence/v3/main.png");
                        click(250, 26);
                        stage = 1;
                    }
                    1 if s.mode == 0 => {
                        inject(0x401, 364, 237);
                        inject(0x400, 415, 293);
                        inject(0x402, 415, 293);
                        inject(0x403, 2, 0);
                        stage = 2;
                    }
                    2 if s.scene.lat > 10. && s.scene.fov < 31. => {
                        click(size.0 - 72, 208);
                        stage = 3;
                    }
                    3 if s.scene.spin > 0.50 => {
                        key(109);
                        key(51);
                        window.resize(1040, 624);
                        stage = 4;
                    }
                    4 if s.mode == 2 && size.0 == 1040 && !s.frame.as_ref().unwrap().gpu => {
                        capture = Some("evidence/v3/science.png");
                        key(52);
                        stage = 5;
                    }
                    5 if s.mode == 3 => {
                        key(102);
                        stage = 6;
                        stage_at = now;
                    }
                    6 if s.full && elapsed > 280 => {
                        capture = Some("evidence/v3/fullscreen.png");
                        key(102);
                        key(49);
                        key(9);
                        key(32);
                        stage = 7;
                        stage_at = now;
                    }
                    7 if !s.full && !s.panel && s.playing && elapsed >= 5200 => {
                        println!(
                            "motion {:.2} fps, final {}x{}, {:.2} ms",
                            motion_frames as f64 * 1000. / elapsed as f64,
                            s.frame.as_ref().unwrap().w,
                            s.frame.as_ref().unwrap().h,
                            s.frame.as_ref().unwrap().ms
                        );
                        delays.sort_by(f64::total_cmp);
                        if !delays.is_empty() {
                            report!("{} source updates including {} cached evaluations, queue-to-ready median {:.2} p95 {:.2} ms",delays.len(),replay_frames,delays[delays.len()/2],delays[delays.len()*95/100]);
                        }
                        present_delays.sort_by(f64::total_cmp);
                        if !present_delays.is_empty() {
                            report!(
                                "queue-to-SDL-present p50 {:.2} ms p95 {:.2} ms",
                                present_delays[present_delays.len() / 2],
                                present_delays[present_delays.len() * 95 / 100]
                            );
                        }
                        key(32);
                        key(53);
                        stage = 8;
                    }
                    8 if !s.playing && s.mode == 4 && s.frame.as_ref().unwrap().n >= 3 => {
                        capture = Some("evidence/v3/speed.png");
                        key(54);
                        stage = 9;
                    }
                    9 if s.mode == 5 && s.frame.as_ref().unwrap().n >= 2 => {
                        sender.submit(Request {
                            scene: s.scene.clone(),
                            w: 192,
                            h: 108,
                            cpu: false,
                            max: false,
                            revision: s.rev,
                            use_table: false,
                            motion: false,
                            output: None,
                        })?;
                        stage = 10;
                        println!("SDL controls exercised, shutting down with a queued request");
                        break;
                    }
                    _ => (),
                }
            }
        }
        let present = dirty || capture.is_some();
        // Submit before painting, so GPU work overlaps the previous frame's presentation.
        if !busy && !cooling {
            if let Some(req) = s.request(size, width) {
                moving = s.playing || !s.keys.is_empty() || s.drag.is_some();
                queued = Instant::now();
                sender.submit(req)?;
                busy = true;
            }
        }
        if present {
            window.present(s.draw(size), capture)?;
            if let Some(stamp) = ready_stamp.take() {
                if smoke && stage == 7 {
                    present_delays.push(stamp.elapsed().as_secs_f64() * 1e3);
                }
            }
            dirty = false;
        }
        thread::sleep(Duration::from_millis(if busy || s.playing {
            1
        } else {
            10
        }));
    }
    drop(sender);
    s.cancel();
    if let Some(mut child) = s.export.take() {
        let _ = child.wait();
    }
    drop(window);
    if smoke {
        if stage != 10 {
            return Err("Incomplete smoke run".into());
        }
        println!("SDL smoke passed including worker join and window teardown");
    }
    Ok(())
}
