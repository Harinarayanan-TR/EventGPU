// EventISA 1. The instruction index is the SSA destination.
use std::{collections::HashMap, fmt::Write as _, fs, time::Instant};
type Id = usize;
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
enum Op {
    Arg(usize),
    Lit(u64),
    Add(Id, Id),
    Sub(Id, Id),
    Mul(Id, Id),
    Div(Id, Id),
    Exp(Id),
    Positive(Id),
}
use Op::*;
impl Op {
    fn map(self, mut f: impl FnMut(Id) -> Id) -> Self {
        match self {
            Add(a, b) => Add(f(a), f(b)),
            Sub(a, b) => Sub(f(a), f(b)),
            Mul(a, b) => Mul(f(a), f(b)),
            Div(a, b) => Div(f(a), f(b)),
            Exp(a) => Exp(f(a)),
            Positive(a) => Positive(f(a)),
            other => other,
        }
    }
    fn eval(self, r: &[f64], inp: [f64; 2]) -> f64 {
        match self {
            Arg(a) => inp[a],
            Lit(c) => f64::from_bits(c),
            Add(a, b) => r[a] + r[b],
            Sub(a, b) => r[a] - r[b],
            Mul(a, b) => r[a] * r[b],
            Div(a, b) => r[a] / r[b],
            Exp(a) => r[a].exp(),
            Positive(a) => r[a].max(0.),
        }
    }
}
#[derive(Default)]
struct Program {
    ops: Vec<Op>,
    rgb: [Id; 3],
}
impl Program {
    fn add(&mut self, op: Op) -> Id {
        self.ops.push(op);
        self.ops.len() - 1
    }
    fn lit(&mut self, x: f64) -> Id {
        self.add(Lit(x.to_bits()))
    }
    fn valid(&self) -> bool {
        if self.ops.len() > 16384 || self.rgb.iter().any(|&i| i >= self.ops.len()) {
            return false;
        }
        for (i, &op) in self.ops.iter().enumerate() {
            let mut ok = true;
            op.map(|r| {
                ok &= r < i;
                r
            });
            match op {
                Arg(k) if k >= 2 => return false,
                Lit(v) if !f64::from_bits(v).is_finite() => return false,
                _ => {}
            }
            if !ok {
                return false;
            }
        }
        true
    }
    fn run(&self, input: [f64; 2], r: &mut [f64]) -> [f64; 3] {
        assert!(
            input.iter().all(|x| x.is_finite() && *x > 0.)
                && (500.0..=48000.).contains(&(input[0] * input[1]))
        );
        for (i, &op) in self.ops.iter().enumerate() {
            r[i] = op.eval(r, input);
            assert!(r[i].is_finite())
        }
        self.rgb.map(|i| r[i])
    }
    fn optimized(&self) -> Self {
        assert!(self.valid());
        let mut used = vec![false; self.ops.len()];
        for i in self.rgb {
            used[i] = true
        }
        for (i, &op) in self.ops.iter().enumerate().rev() {
            if used[i] {
                op.map(|v| {
                    used[v] = true;
                    v
                });
            }
        }
        let mut common = HashMap::new();
        let mut ids = vec![0; used.len()];
        let mut out = Self::default();
        let mut values = Vec::new();
        for (i, &op) in self.ops.iter().enumerate() {
            if !used[i] {
                continue;
            }
            let mut fixed = !matches!(op, Arg(_));
            let mut op = op.map(|k| {
                let j = ids[k];
                fixed &= matches!(out.ops[j], Lit(_));
                j
            });
            if fixed {
                let val = op.eval(&values, [0.; 2]);
                assert!(val.is_finite());
                op = Lit(val.to_bits())
            }
            ids[i] = *common.entry(op).or_insert_with(|| {
                values.push(if let Lit(v) = op {
                    f64::from_bits(v)
                } else {
                    0.
                });
                out.add(op)
            });
        }
        out.rgb = self.rgb.map(|i| ids[i]);
        assert!(out.valid());
        if out.ops.len() < self.ops.len() {
            out.optimized()
        } else {
            out
        }
    }
    fn emit(&self) -> String {
        assert!(self.valid());
        let mut s = String::from("vec3 eventSpectrum(float tempK,float shiftG){\n");
        for (i, &op) in self.ops.iter().enumerate() {
            let expr = match op {
                Arg(k) => ["tempK", "shiftG"][k].to_string(),
                Lit(u) => format!("{:.16e}", f64::from_bits(u)),
                Add(a, b) => format!("s{a}+s{b}"),
                Sub(a, b) => format!("s{a}-s{b}"),
                Mul(a, b) => format!("s{a}*s{b}"),
                Div(a, b) => format!("s{a}/s{b}"),
                Exp(a) => format!("exp(s{a})"),
                Positive(a) => format!("max(0.0,s{a})"),
            };
            writeln!(s, "float s{i}={expr};").unwrap()
        }
        let [x, y, z] = self.rgb;
        writeln!(s, "return vec3(s{x},s{y},s{z});\n}}").unwrap();
        s
    }
}
const M: [[f64; 3]; 3] = [
    [3.2406, -1.5372, -0.4986],
    [-0.9689, 1.8758, 0.0415],
    [0.0557, -0.2040, 1.0570],
];
fn cie(step: usize) -> Vec<[f64; 4]> {
    include_str!("CIE_xyz_1931_2deg.csv")
        .lines()
        .skip(20)
        .take(401)
        .step_by(step)
        .map(|line| {
            let mut row = [0.; 4];
            for (v, c) in row.iter_mut().zip(line.split(',')) {
                *v = c.parse().unwrap()
            }
            row
        })
        .collect()
}
fn planck(k: f64, w: f64) -> f64 {
    (550. / w).powi(5) / (14387768.77 / (k * w)).exp_m1()
}
fn graph(step: usize) -> Program {
    let data = cie(step);
    let norm: f64 = data.iter().map(|r| r[2] * planck(6000., r[0])).sum();
    let mut ir = Program::default();
    let t = ir.add(Arg(0));
    let g = ir.add(Arg(1));
    let zero = ir.lit(0.);
    let mut xyz = [zero; 3];
    for [w, x, y, z] in data {
        let a = ir.lit(14387768.77);
        let b = ir.lit(w);
        let ratio = ir.add(Div(a, b));
        let gt = ir.add(Mul(t, g));
        let u = ir.add(Div(ratio, gt));
        let ex = ir.add(Exp(u));
        let one = ir.lit(1.);
        let den = ir.add(Sub(ex, one));
        let c = ir.lit((550. / w).powi(5) / norm);
        let flux = ir.add(Div(c, den));
        for (j, v) in [x, y, z].into_iter().enumerate() {
            let weight = ir.lit(v);
            let inc = ir.add(Mul(weight, flux));
            xyz[j] = ir.add(Add(xyz[j], inc))
        }
    }
    for (j, row) in M.iter().enumerate() {
        let mut l = zero;
        for (k, &v) in row.iter().enumerate() {
            let w = ir.lit(v);
            let c = ir.add(Mul(xyz[k], w));
            l = ir.add(Add(l, c));
        }
        ir.rgb[j] = ir.add(Positive(l));
    }
    // Unused diagnostic slot tests dead-result elimination.
    ir.add(Mul(g, g));
    ir
}
fn main() {
    let start = Instant::now();
    let raw = graph(10);
    let prog = raw.optimized();
    let mut dump = "EVENTISA 1 f64\n".to_string();
    for (i, op) in prog.ops.iter().enumerate() {
        writeln!(dump, "%{i} = {op:?}").unwrap()
    }
    writeln!(dump, "return {:?}", prog.rgb).unwrap();
    fs::write("target/v4/thermal.eisa", dump).unwrap();
    fs::write("target/v4/thermal.glsl", prog.emit()).unwrap();
    fs::write(
        "target/v4/raw.glsl",
        raw.emit().replace("eventSpectrum", "rawSpectrum"),
    )
    .unwrap();
    println!(
        "EventCompiler graph {} -> {} instructions, generation {:.3} ms",
        raw.ops.len(),
        prog.ops.len(),
        start.elapsed().as_secs_f64() * 1e3
    );
    let mut lut = Vec::new();
    let mut r = vec![0.; raw.ops.len()];
    let begin = Instant::now();
    for i in 0..4097 {
        for c in prog.run([500. + 47500. * (i as f64) / 4096., 1.], &mut r) {
            lut.extend_from_slice(&(c as f32).to_le_bytes())
        }
    }
    fs::write("target/v4/planck.bin", lut).unwrap();
    println!(
        "4097-node table generation {:.3} ms",
        begin.elapsed().as_secs_f64() * 1000.
    );
    for p in [&raw, &prog] {
        let t = Instant::now();
        let mut sum = 0.;
        for i in 0..32768 {
            sum += p.run([1000. + (i % 20000) as f64, 1.], &mut r)[1]
        }
        println!(
            "VM {} {:.3} ns per RGB checksum {:.10}",
            p.ops.len(),
            t.elapsed().as_nanos() as f64 / 32768.,
            sum
        )
    }
    let full = graph(1).optimized();
    let mut f = vec![0.; full.ops.len()];
    let mut worst: f64 = 0.;
    for i in 0..256 {
        let input = [1000. + i as f64 * 100., 1.];
        let a = prog.run(input, &mut r);
        assert_eq!(a, raw.run(input, &mut r));
        let b = full.run(input, &mut f);
        for c in 0..3 {
            worst = worst.max(((1. + a[c]).ln() - (1. + b[c]).ln()).abs());
        }
    }
    println!("10 nm vs 1 nm max log1p abs {worst:.7}");
    assert!(worst < 0.004);
}
#[test]
fn invalid() {
    for op in [Arg(3), Add(0, 0), Lit(f64::NAN.to_bits())] {
        assert!(!Program {
            ops: vec![op],
            rgb: [0; 3]
        }
        .valid())
    }
}
#[test]
fn sharing() {
    let p = graph(10).optimized();
    assert_eq!(p.ops, p.optimized().ops);
    assert_eq!(p.ops.iter().filter(|x| matches!(x, Mul(0, 1))).count(), 1)
}
