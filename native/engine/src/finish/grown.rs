//! "Grown in" (`grown()` of `tools/matter/r22_cover_1.py`, `_long` of `r20_cover_forms.py`): a skin comes in from every
//! edge at an uneven speed, faster from one side; colour changes with depth; marks stand across the edge; one ink draws
//! the rim. Written after the Python, not transcribed: the skin's arrival comes from exact outline points instead of
//! distance transforms, noise belongs to the paper, and each mark throws its own dice.

use super::field::{arrival, blur, blur_in, highest, inside, near, shore, Grid, Noise, Shore};
use super::marks::{clean, crop, cut, sig, simplify, walk, Tone, CLEAR, MOST_CELLS, MOST_TRIES};
use super::{Drawn, Params, INKS, PRESET_WIDTHS};
use crate::geom::Pt;
use rayon::prelude::*;

/// Mark lengths (least, most) on an A2 sheet, mm, innermost ink first.
const LONG: [(f64, f64); INKS] = [(5.0, 24.0), (4.0, 18.0), (3.0, 15.0), (2.5, 12.0)];
/// How far around a mark its ink is counted, mm.
const REACH: [f64; INKS] = [2.0, 1.5, 1.4, 1.1];
/// How much a mark bends away from the direction.
const TURN: f64 = 0.09;
/// Places tried per mm2 (Python tried 0.4, 0.6, 0.7 and 1.2 million on an A2 sheet).
const TRIES: [f64; INKS] = [1.60, 2.41, 2.81, 4.81];

/// The skin over one drawing's shapes: everything a colour is decided from.
pub struct Skin {
    rings: Vec<Vec<Pt>>,
    edge: Vec<Vec<Shore>>,
    /// The part of the bed the shapes cover, and the cells of 1 mm the wide fields are on.
    tight: (f64, f64, f64, f64),
    g: Grid,
    arrive: Vec<f32>,
    half: (Grid, Vec<f32>),
    /// Twice the direction from the outline.
    c2: Vec<f32>,
    s2: Vec<f32>,
    big: Noise,
    mid: Noise,
    fine: Noise,
    level: f32,
    deep: f32,
    calm: f32,
    open: f32,
}

/// The skin at one place: when it arrives (mm at the usual speed), how far it gets around here, how deep the colour
/// goes, the depth as a share of that (0 the edge, over 1 bare), and the noises.
#[derive(Clone, Copy, Debug)]
pub struct Here {
    pub arrive: f32,
    pub half: f32,
    pub full: f32,
    pub f: f32,
    pub big: f32,
    pub mid: f32,
    pub fine: f32,
}

impl Skin {
    #[inline]
    pub fn at(&self, x: f64, y: f64) -> Here {
        let (big, mid, fine) = (self.big.at(x, y) - self.level, self.mid.at(x, y), self.fine.at(x, y));
        let half = self.half.0.sample(&self.half.1, x, y);
        let arrive = self.g.sample(&self.arrive, x, y);
        let full = half.clamp(4.0, (self.deep * self.open * (1.0 + 0.13 * big)).max(4.0));
        let f = self.open * arrive / full * (-self.calm * (0.10 * big + 0.10 * mid + 0.05 * fine)).exp();
        Here { arrive, half, full, f, big, mid, fine }
    }
}

/// The skin of `outlines` on `bed`; `None` when no shape reaches the bed.
pub fn skin(outlines: &[Vec<Pt>], bed: (f64, f64), p: &Params) -> Option<Skin> {
    let (rings, b) = clean(outlines);
    // The skin of a shape that hangs over the bed is the whole shape's as far as it can matter; marks are laid on the
    // bed only.
    const BEYOND: f64 = 60.0;
    let (wide, tight) = (cut(b, bed, BEYOND), cut(b, bed, 1.0));
    if !(tight.2 > tight.0 && tight.3 > tight.1) {
        return None;
    }

    // ---- the outline: normals, and the speed the skin comes in with.
    let far = (wide.0 - 2.0, wide.1 - 2.0, wide.2 + 2.0, wide.3 + 2.0);
    let slow = Noise::new(far, 150.0, p.seed + 40, 2);
    let toward = p.angle.to_radians();
    let mut edge = shore(&rings, 0.5, 4.0);
    // The noise's mean along these outlines is taken off it, so that the seed never decides how deep the colour goes.
    let on_bed = |s: &&Shore| s.p.0 > tight.0 && s.p.0 < tight.2 && s.p.1 > tight.1 && s.p.1 < tight.3;
    let (sum, n) = edge.iter().flatten().filter(on_bed).fold((0.0, 0usize), |(a, n), s| (a + f64::from(slow.at(s.p.0, s.p.1)), n + 1));
    let level = sum / n.max(1) as f64;
    edge.par_iter_mut().flatten().for_each(|s| {
        let v = p.lean * ((s.out.1.atan2(s.out.0) - toward).cos() + p.wander * (f64::from(slow.at(s.p.0, s.p.1)) - level));
        s.speed = v.clamp(-1.2, 1.2).exp();
    });

    // ---- on cells of 1 mm: when the skin arrives, how far it gets around here, and across which way marks stand.
    let g = Grid::over(far, 1f64.max(((far.2 - far.0) * (far.3 - far.1) / 1.0e6).sqrt()));
    let on = inside(&g, &rings);
    let one: Vec<f32> = on.iter().map(|o| f32::from(u8::from(*o))).collect();
    let flat: Vec<Shore> = edge.concat();
    let (arr, from) = arrival(&g, &flat);
    // It starts half a millimetre inside the outline, as Python's did (its distances were counted between cells).
    const START: f64 = 0.5;
    let arr: Vec<f32> = (0..g.len()).map(|at| if on[at] && arr[at].is_finite() { (arr[at] - (START / flat[from[at] as usize].speed) as f32).max(0.0) } else { 0.0 }).collect();
    let (mut s2, mut c2) = (vec![0f32; g.len()], vec![0f32; g.len()]);
    for j in 0..g.n {
        for i in 0..g.w {
            let at = j * g.w + i;
            if on[at] && from[at] != u32::MAX {
                let (c, s) = (g.at(i, j), &flat[from[at] as usize]);
                let (mut x, mut y) = (c.0 - s.p.0, c.1 - s.p.1);
                if x.hypot(y) < 0.7 * g.h {
                    (x, y) = s.out;
                }
                let l2 = (x * x + y * y).max(1e-12);
                c2[at] = ((x * x - y * y) / l2) as f32;
                s2[at] = (2.0 * x * y / l2) as f32;
            }
        }
    }
    let cells = |mm: f64| mm / g.h;
    let ((s2, c2), (soft, half)) = rayon::join(
        || rayon::join(|| blur(&g, &s2, cells(2.5)), || blur(&g, &c2, cells(2.5))),
        || {
            rayon::join(
                || blur_in(&g, &arr, &one, cells(1.5)),
                || {
                    // The furthest the skin gets within 26 mm, on cells of 2 mm.
                    let k = 2usize;
                    let q = Grid { x0: g.x0, y0: g.y0, h: g.h * k as f64, w: g.w.div_ceil(k), n: g.n.div_ceil(k) };
                    let pick = |f: &[f32]| -> Vec<f32> { (0..q.len()).map(|at| f[(at / q.w) * k * g.w + (at % q.w) * k]).collect() };
                    let top = highest(&q, &pick(&arr), 26.0);
                    (q, blur_in(&q, &top, &pick(&one), 7.5 / q.h))
                },
            )
        },
    );

    let (big, (mid, fine)) = rayon::join(|| Noise::new(tight, 120.0, p.seed, 2), || rayon::join(|| Noise::new(tight, 26.0, p.seed + 2, 3), || Noise::new(tight, 6.0, p.seed + 5, 3)));
    // `big` too is counted from its mean over these shapes.
    let (sum, n) = (0..g.len()).filter(|at| on[*at]).map(|at| g.at(at % g.w, at / g.w)).filter(|q| q.0 > tight.0 && q.0 < tight.2 && q.1 > tight.1 && q.1 < tight.3).fold((0f64, 0usize), |(a, n), q| (a + f64::from(big.at(q.0, q.1)), n + 1));
    Some(Skin { level: (sum / n.max(1) as f64) as f32, open: p.open as f32, rings, edge, tight, g, arrive: soft, half, c2, s2, big, mid, fine, deep: p.depth as f32, calm: p.uneven as f32 })
}

pub fn run(outlines: &[Vec<Pt>], bed: (f64, f64), margin: f64, p: &Params) -> Drawn {
    let Some(skin) = skin(outlines, bed, p) else { return Drawn::nothing(INKS) };
    let Skin { rings, edge, tight, g, c2, s2, .. } = &skin;
    let size = p.mark;
    let area = (tight.2 - tight.0) * (tight.3 - tight.1);
    let h = (0.5 * size.clamp(0.4, 1.0)).max((area / MOST_CELLS).sqrt());
    // ---- on the fine cells: the tone of each ink and the direction of its marks.
    let t = Grid::over(*tight, h);
    let ton = inside(&t, rings);
    let w: [f64; INKS] = std::array::from_fn(|i| p.inks[i].width);
    let widest = w.iter().fold(0f64, |a, b| a.max(*b));
    let (dist, face) = near(&t, &ton, edge, 0.5 * widest + 2.0 * h + 1.0);
    let (a3, a1) = (p.bands as f32, p.rim as f32);
    let a2 = a1 + 0.58 * (a3 - a1);
    type Cell = ([f32; INKS], [f32; INKS], [f32; INKS]);
    let rows: Vec<Vec<Cell>> = (0..t.n)
        .into_par_iter()
        .map(|j| {
            (0..t.w)
                .map(|i| {
                    let at = j * t.w + i;
                    if !ton[at] {
                        return Cell::default();
                    }
                    let (x, y) = t.at(i, j);
                    let Here { half: half1, full, f, mid, fine, .. } = skin.at(x, y);
                    let band = |c: f32, w: f32| (-((f - c) / w).powi(2)).exp();
                    let spot = if full > 14.0 && f < 0.7 { 0.5 * sig((fine + 0.5 * mid - 1.6) / 0.2) } else { 0.0 };
                    let open = sig((1.04 - f) / 0.035);
                    let wide = ((half1 - 9.0) / 12.0).clamp(0.0, 1.0);
                    let want = [
                        0.75 * sig((f - a3 - 0.12) / 0.08) * open,
                        0.84 * sig((f - a3) / 0.06) * sig((0.98 - f) / 0.06) * (1.0 + 0.12 * mid),
                        (0.8 * band(a2, 0.17) + 0.14 * spot) * (1.0 + 0.12 * fine),
                        0.92 * (-(f.clamp(0.0, 9.0) / a1).powf(1.7)).exp() * (1.0 + 0.1 * fine)
                            + 0.34 * band(a3 + 0.07, 0.04) * wide * (0.6 + 0.7 * mid).clamp(0.0, 1.3)
                            + 0.34 * spot * band(0.42, 0.2),
                    ];
                    // Twice the direction across the edge, turned a little by the noise.
                    let (c, s) = (g.sample(c2, x, y), g.sample(s2, x, y));
                    let l = c.hypot(s).max(1e-9);
                    let turned = |a: f32| {
                        let (sa, ca) = (2.0 * a).sin_cos();
                        ((c * ca - s * sa) / l, (s * ca + c * sa) / l)
                    };
                    let along = |o: (f32, f32)| (o.1 * o.1 - o.0 * o.0, -2.0 * o.0 * o.1);
                    let dirs = [
                        turned(0.35 * mid),
                        turned(0.22 * mid),
                        turned(0.18 * fine + 0.1 * mid),
                        if dist[at] < 1.5 && face[at] != (0.0, 0.0) { along(face[at]) } else { turned(0.14 * fine) },
                    ];
                    (std::array::from_fn(|k| want[k].clamp(0.0, 1.05)), std::array::from_fn(|k| dirs[k].0), std::array::from_fn(|k| dirs[k].1))
                })
                .collect()
        })
        .collect();
    let inks: Vec<Vec<Vec<Pt>>> = (0..INKS)
        .into_par_iter()
        .map(|k| {
            let clear = (0.5 * w[k] + CLEAR) as f32;
            let pull = |f: fn(&Cell, usize) -> f32| -> Vec<f32> { rows.iter().flatten().map(|c| f(c, k)).collect() };
            let mut tone = Tone { want: pull(|c, k| c.0[k]), c: pull(|c, k| c.1[k]), s: pull(|c, k| c.2[k]) };
            for (v, d) in tone.want.iter_mut().zip(&dist) {
                if *d <= clear {
                    *v = 0.0;
                }
            }
            let tries = (TRIES[k] * t.len() as f64 * h * h * (PRESET_WIDTHS[k] / w[k]).clamp(0.5, 12.0) / size).min(MOST_TRIES);
            let marks = walk(&t, &tone, &dist, w[k], CLEAR, tries as usize, (LONG[k].0 * size, LONG[k].1 * size), TURN, 0.6 * size.clamp(0.4, 1.0), (REACH[k] * size).max(0.6 * w[k]), p.seed as u64 * 8 + k as u64);
            let e = margin + w[k] / 2.0;
            marks.iter().flat_map(|m| crop(&simplify(m, 0.03), (e, e, bed.0 - e, bed.1 - e))).collect()
        })
        .collect();
    Drawn { inks }
}
