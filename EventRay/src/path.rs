// Equal-time, uniform Catmull-Rom control points, angles in degrees.
use crate::render::Scene;
pub type Key = [f64; 6];
pub const GARGANTUA: [Key; 5] = [
    [59., 11.3, -31., 28., -2.8, 0.9],
    [54., 7.1, -15., 27., -1.3, 0.52],
    [49., 3.5, -1., 26., 0.8, 0.1],
    [45., 2.35, 14., 27., 1.5, 0.],
    [42., 1.6, 27., 28., 2.1, -0.18],
];
pub const FLYBY: [Key; 5] = [
    [64., 17., -48., 32., -4., 2.],
    [51., 8., -27., 30., -1., 0.8],
    [38., 2.1, 0., 33., 2., 0.],
    [31., -3.5, 36., 43., 4., -1.],
    [49., -13., 67., 35., 1., -1.5],
];
pub fn read(path: &str) -> Result<Vec<Key>, String> {
    let text = std::fs::read_to_string(path).map_err(|e| e.to_string())?;
    let mut keys = vec![];
    for line in text.lines() {
        let data = line.split('#').next().unwrap().trim();
        if data.is_empty() {
            continue;
        }
        let values = data
            .split(',')
            .map(|t| t.trim().parse::<f64>())
            .collect::<Result<Vec<_>, _>>()
            .map_err(|e| e.to_string())?;
        let key: Key = values
            .try_into()
            .map_err(|_| "Need radius, latitude, longitude, FOV, yaw, tilt")?;
        for (i, &(lo, hi)) in [
            (3., 1000.),
            (-89.9, 89.9),
            (-3600., 3600.),
            (1., 140.),
            (-3600., 3600.),
            (-90., 90.),
        ]
        .iter()
        .enumerate()
        {
            if !(lo..=hi).contains(&key[i]) {
                return Err(format!("Invalid keyframe value {}", key[i]));
            }
        }
        keys.push(key);
    }
    if !(2..=1000).contains(&keys.len()) {
        return Err("Expected 2 to 1000 camera keys".into());
    }
    Ok(keys)
}
impl Scene {
    pub fn fly(&mut self, t: f64) {
        self.follow(t, if self.preset == 4 { &GARGANTUA } else { &FLYBY });
    }
    pub fn follow(&mut self, t: f64, keys: &[Key]) {
        let u = t.clamp(0., 1.) * (keys.len() - 1) as f64;
        let i = (u as usize).min(keys.len() - 2);
        let f = u - i as f64;
        let value = |j: usize| {
            let a = keys[i.saturating_sub(1)][j];
            let b = keys[i][j];
            let c = keys[i + 1][j];
            let d = keys[(i + 2).min(keys.len() - 1)][j];
            b + 0.5
                * f
                * ((c - a) + f * ((2. * a - 5. * b + 4. * c - d) + f * (3. * (b - c) + d - a)))
        };
        self.radius = value(0).clamp(3., 1000.);
        self.lat = value(1).clamp(-89.9, 89.9);
        self.lon = value(2);
        self.fov = value(3).clamp(1., 140.);
        self.yaw = value(4);
        self.tilt = value(5).clamp(-90., 90.);
    }
}

pub const BLACKWELL: [Key; 6] = [
    [60., 13., -37., 29., -3.5, 1.4],
    [55., 10., -25., 28., -2.5, 0.85],
    [51., 6., -11., 27., -0.6, 0.36],
    [49., 4.8, 0., 26., 1.1, 0.],
    [45., 3., 13., 27., 1.65, -0.2],
    [41., 1.8, 24., 28., 2.5, -0.4],
];
pub const TRACKS: [&str; 5] = ["Flyby", "Arc", "Orbit", "Descent", "Flare"];
pub const TRACK_KEYS: [&str; 5] = ["flyby", "arc", "orbit", "fall", "flare"];
impl Scene {
    pub fn track(&mut self, id: usize, t: f64) {
        let t = t.clamp(0., 1.);
        match id {
            1 => self.follow(t, &BLACKWELL),
            2 => self.lon = (t - 0.5) * 85.,
            3 => {
                self.spin = 0.;
                self.radius = (24f64.powf(1.5) * (1. - t) + 3f64.powf(1.5) * t)
                    .powf(2. / 3.)
                    .max(3.);
                self.beta = -(2. / self.radius).sqrt();
                self.fov = 105.;
                self.lat = 18.;
                self.yaw = 0.;
                self.tilt = 0.;
                self.lon = 0.;
            }
            4 => {
                self.follow(t, &BLACKWELL);
                self.light = 0.95 + 1.1 * (-((t - 0.58) / 0.13).powi(2)).exp();
            }
            _ => self.fly(t),
        }
    }
}
