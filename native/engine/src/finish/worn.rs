//! "Worn surface": one painted and scraped surface lies under the whole sheet, and the shapes only cut it (`scraped` and
//! `pelt` of `tools/matter/r23_lead_fills.py`, after `r17_cover_t6.py` `compose` and `r18_skin_a.py` `history4`).
//! Without their cracks, and without the pelt's dried corner.
//!
//! Every tone here is a function of the place on the surface alone: nothing is measured on the shapes, so a shape added
//! or moved changes nothing under the others. [`Lie`] says where the surface lies: `slide` is where its middle is on the
//! paper, `turn` turns it about that point, and `patches` makes everything that has a size on it larger or smaller.
//! Grain (the finest noise, the blade's streaks) keeps its millimetres on the paper.
//!
//! Four coats of paint, the ground first. A blade takes them off from the top down, and leaves again what it took from a
//! hand's width further back.

use super::field::{arrival, inside, Given, Grid, Noise, Shore};
use super::marks::{mix, sig, twice, Cell, Hand, Plate};
use super::{Drawn, Params};
use crate::geom::Pt;
use std::sync::Arc;

/// The surface is the research sheet, A2 across, going on beyond its edges; this is its middle.
pub const MIDDLE: Pt = (297.0, 210.0);

/// Where the surface lies on the paper.
#[derive(Clone, Copy)]
struct Lie {
    slide: Pt,
    cos: f64,
    sin: f64,
    k: f64,
    turn: f32,
}

impl Lie {
    fn new(p: &Params) -> Lie {
        let (sin, cos) = p.turn.to_radians().sin_cos();
        Lie { slide: p.slide, cos, sin, k: p.patches, turn: p.turn.to_radians() as f32 }
    }
    /// The place on the surface that lies under a place on the paper.
    fn under(&self, q: Pt) -> Pt {
        let (x, y) = ((q.0 - self.slide.0) / self.k, (q.1 - self.slide.1) / self.k);
        (MIDDLE.0 + self.cos * x + self.sin * y, MIDDLE.1 - self.sin * x + self.cos * y)
    }
}

/// Where the surface has to lie for its scrape to run through `at`. (The blade of Scraped leans: it bites on its lower
/// side, 45 mm below the surface's middle.)
pub fn through(at: Pt, p: &Params) -> Pt {
    let below = if p.preset == "scraped" { 45.0 * p.patches } else { 0.0 };
    let (sin, cos) = p.turn.to_radians().sin_cos();
    ((at.0 + sin * below).round(), (at.1 - cos * below).round())
}

/// The part of the surface that is looked at: noise is made there only, and is the same whatever that part is.
struct Sheet<'a> {
    area: (f64, f64, f64, f64),
    k: f64,
    seed: i64,
    given: &'a Arc<Given>,
}

impl Sheet<'_> {
    /// Noise in patches of `mm`, `n` sizes. The widest ones are brought to the mean and spread they had on the sheet that
    /// was judged, measured over that sheet: so a seed changes where the patches are, not how much there is of each.
    fn patches(&self, name: &str, mm: f64, k: i64, n: i32, mean: f64) -> Noise {
        self.given.or(name, || {
            let whole = (0.0, 0.0, 2.0 * MIDDLE.0, 2.0 * MIDDLE.1);
            if mm < 60.0 {
                return Noise::new(self.area, mm, self.seed + k, n);
            }
            let a = (self.area.0.min(whole.0), self.area.1.min(whole.1), self.area.2.max(whole.2), self.area.3.max(whole.3));
            let places = (0..25 * 18).map(|i| (f64::from(i % 25) * 24.0 + 9.0, f64::from(i / 25) * 24.0 + 6.0));
            Noise::new(a, mm, self.seed + k, n).level(places, mean)
        })
    }
    /// Noise that keeps its millimetres on the paper.
    fn fine(&self, name: &str, mm: f64, k: i64, n: i32) -> Noise {
        self.given.or(name, || Noise::new(self.area, mm / self.k, self.seed + k, n))
    }
    /// What a blade leaves: long along its way, narrow across (`streaks`), in the path's own coordinates.
    fn streaks(&self, name: &str, path: &Path, along: f64, across: f64, k: i64) -> Noise {
        self.given.or(name, || Noise::grain(path.span(self.area), (along, across / self.k), self.seed + k))
    }
}

/// The way of a blade over the surface.
struct Path {
    p: Vec<Pt>,
    t: Vec<Pt>,
    /// The furthest along it any place of the judged sheet is, mm: where the blade is lifted.
    end: f64,
}

impl Path {
    /// Through `pts`, corners eased over 3 mm (`Mat.path`).
    fn new(pts: &[Pt]) -> Path {
        let mut p: Vec<Pt> = vec![pts[0]];
        let mut left = 1.0;
        for s in pts.windows(2) {
            let len = (s[1].0 - s[0].0).hypot(s[1].1 - s[0].1);
            let mut at = left;
            while at <= len {
                p.push((s[0].0 + (s[1].0 - s[0].0) * at / len, s[0].1 + (s[1].1 - s[0].1) * at / len));
                at += 1.0;
            }
            left = at - len;
        }
        let n = p.len() as i64;
        let far = |i: i64| {
            // Past an end the line goes on as its reflection in it.
            let flip = |e: Pt, q: Pt| (2.0 * e.0 - q.0, 2.0 * e.1 - q.1);
            if i < 0 {
                flip(p[0], p[(-i) as usize])
            } else if i >= n {
                flip(p[n as usize - 1], p[(2 * n - 2 - i) as usize])
            } else {
                p[i as usize]
            }
        };
        let eased: Vec<Pt> = (0..n)
            .map(|i| {
                let (mut x, mut y, mut w) = (0.0, 0.0, 0.0);
                for d in -12..=12i64 {
                    let (k, q) = ((-0.5 * (d as f64 / 3.0).powi(2)).exp(), far(i + d));
                    (x, y, w) = (x + k * q.0, y + k * q.1, w + k);
                }
                (x / w, y / w)
            })
            .collect();
        let t = (0..eased.len())
            .map(|i| {
                let (a, b) = (eased[i.saturating_sub(1)], eased[(i + 1).min(eased.len() - 1)]);
                let l = (b.0 - a.0).hypot(b.1 - a.1).max(1e-9);
                ((b.0 - a.0) / l, (b.1 - a.1) / l)
            })
            .collect();
        let mut path = Path { p: eased, t, end: 0.0 };
        path.end = (0..61 * 43).map(|i| path.at((f64::from(i % 61) * 9.9, f64::from(i / 61) * 10.0)).0).fold(0.0, f64::max);
        path
    }
    /// Millimetres along it, millimetres to its side, and its direction there. Past its ends it goes straight on.
    fn at(&self, q: Pt) -> (f64, f64, f32) {
        let d2 = |i: usize| (q.0 - self.p[i].0).powi(2) + (q.1 - self.p[i].1).powi(2);
        let n = self.p.len();
        const JUMP: usize = 24;
        // The nearest of every JUMPth point, then the nearest around that one.
        let near = |from: usize, to: usize, step: usize| {
            let (mut best, mut at, mut i) = (f64::INFINITY, from, from);
            while i < to {
                let d = d2(i);
                if d < best {
                    (best, at) = (d, i);
                }
                i += step;
            }
            at
        };
        let c = near(0, n, JUMP);
        let c = if d2(n - 1) < d2(c) { n - 1 } else { c };
        let i = near(c.saturating_sub(JUMP), (c + JUMP + 1).min(n), 1);
        let (e, t) = ((q.0 - self.p[i].0, q.1 - self.p[i].1), self.t[i]);
        (i as f64 + e.0 * t.0 + e.1 * t.1, e.1 * t.0 - e.0 * t.1, t.1.atan2(t.0) as f32)
    }
    /// The part of its own coordinates a part of the surface lies in.
    fn span(&self, a: (f64, f64, f64, f64)) -> (f64, f64, f64, f64) {
        let mut b = (f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY);
        for i in 0..=20 {
            for j in 0..=20 {
                let (u, v, _) = self.at((a.0 + (a.2 - a.0) * f64::from(i) / 20.0, a.1 + (a.3 - a.1) * f64::from(j) / 20.0));
                b = (b.0.min(u), b.1.min(v), b.2.max(u), b.3.max(v));
            }
        }
        (b.0 - 30.0, b.1 - 30.0, b.2 + 30.0, b.3 + 30.0)
    }
}

/// Four coats at one place: how much of each there is, and which way its marks lie.
#[derive(Clone, Copy)]
struct Coats {
    t: [f32; 4],
    a: [f32; 4],
}

trait Surface: Sync {
    fn at(&self, z: Pt) -> Coats;
}

// ---- Scraped ----------------------------------------------------------------------------------------------------------

/// A sand ground, slate, rust and plum in large patches, and one wide lane scraped through them.
struct Scraped {
    path: Path,
    streak: Noise,
    low: Noise,
    mid: Noise,
    wide: Noise,
    rub: Noise,
    flow: Noise,
    scrape: f32,
    k: f64,
}

impl Scraped {
    fn new(s: &Sheet, scrape: f64) -> Scraped {
        let path = Path::new(&[(-40.0, 330.0), (150.0, 230.0), (360.0, 240.0), (640.0, 120.0)]);
        let ((low, wide), ((mid, rub), (streak, flow))) = rayon::join(
            || (s.patches("low", 120.0, 0, 3, 0.0), s.patches("wide", 170.0, 4, 2, 1.38)),
            || rayon::join(|| (s.patches("mid", 26.0, 8, 4, 0.0), s.fine("rub", 9.0, 12, 4)), || (s.streaks("streak", &path, 110.0, 1.1, 16), s.patches("flow", 120.0, 20, 1, 0.0))),
        );
        Scraped { path, streak, low, mid, wide, rub, flow, scrape: scrape as f32, k: s.k }
    }
}

/// The way the marks follow round a noise's hills (`Mat.curl`).
fn curl(n: &Noise, z: Pt) -> f32 {
    const E: f64 = 1.0;
    let d = |x: f64, y: f64| n.on((z.0 + x, z.1 + y), (z.0 + x, z.1 + y));
    (d(E, 0.0) - d(-E, 0.0)).atan2(-(d(0.0, E) - d(0.0, -E)))
}

impl Surface for Scraped {
    fn at(&self, z: Pt) -> Coats {
        let (u, v, way) = self.path.at(z);
        let g = self.streak.on(z, (u, v));
        let (low, mid, wide, rub) = (self.low.on(z, z), self.mid.on(z, z), self.wide.on(z, z), self.rub.on(z, z));
        // The lane's edges are as sharp on the paper at any size.
        let (v, k) = (v as f32, self.k as f32);
        let bl = self.scrape * sig((v + 74.0 + 6.0 * g) / 5.0) * sig((52.0 - v) * k / 0.8) * (0.62 + 0.3 * g + 0.012 * v).clamp(0.0, 1.6);
        let ridge = self.scrape.min(1.0) * (-((v - 53.5) / 1.5).powi(2)).exp();
        let t = sig((1.4 * wide + 0.5 * mid + 0.15) / 0.5);
        let cold = sig((1.3 * low + 0.6 * mid - 0.1) / 0.45);
        let rb = sig((rub + 0.3) / 0.35);
        let a = mix(curl(&self.flow, z), way, (bl * 1.4).clamp(0.0, 1.0) * 0.9);
        Coats {
            t: [
                (0.62 + 0.14 * mid).clamp(0.2, 1.0),
                (0.34 + 0.5 * (1.0 - t) + 0.1 * mid) * (1.0 - 0.55 * bl.clamp(0.0, 1.5)).max(0.0) * (1.0 - 0.3 * cold),
                0.8 * cold * (0.35 + 0.75 * rb) * (1.0 - 0.7 * bl).max(0.0) + 0.3 * bl * rb,
                (0.06 + 0.82 * t * (0.5 + 0.55 * rb)) * (1.0 - 0.95 * bl).max(0.0) + 0.5 * ridge,
            ]
            .map(|x| x.clamp(0.0, 1.25)),
            a: [a + 0.5, a, a - 0.6, a + 0.55],
        }
    }
}

// ---- Rose and olive ---------------------------------------------------------------------------------------------------

/// A wide leaning stroke of a blade (`sweep` of `r17_cover_t3.py`): it bites on one side, floats on the other, starts
/// anywhere and lets go in streaks.
struct Sweep {
    path: Path,
    half: f32,
    deep: f32,
    lean: f32,
    run: f32,
    grain: f32,
    rag: f32,
    carry: f64,
    load: f32,
    g: Noise,
    g2: Noise,
    g3: Noise,
    ragged: Noise,
}

/// What a blade does at one place: how many coats it takes, its direction, the ridge it pushes up, its streaks.
struct Bite {
    take: f32,
    way: f32,
    ridge: f32,
    streak: f32,
}

impl Sweep {
    #[allow(clippy::too_many_arguments)]
    fn new(s: &Sheet, name: &str, pts: &[Pt], [half, deep, lean, run, grain, rag, carry, load]: [f64; 8], k: i64) -> Sweep {
        let path = Path::new(pts);
        let on = |part: &str| format!("{name}:{part}");
        let (g, (g2, (g3, ragged))) = rayon::join(
            || s.streaks(&on("g"), &path, 110.0, 1.0, k),
            || (s.streaks(&on("g2"), &path, 26.0, 5.0, k + 1), (s.streaks(&on("g3"), &path, 200.0, 14.0, k + 2), s.fine(&on("rag"), 5.0, k + 3, 3))),
        );
        Sweep { path, half: half as f32, deep: deep as f32, lean: lean as f32, run: run as f32, grain: grain as f32, rag: rag as f32, carry, load: load as f32, g, g2, g3, ragged }
    }

    fn at(&self, z: Pt) -> Bite {
        let (u, v, way) = self.path.at(z);
        let q = (u, v);
        let (u, v, half, end) = (u as f32, v as f32, self.half, self.path.end as f32 - 0.6 * self.run);
        // Far from its lane there is nothing to look up.
        if v.abs() > half + self.rag + 14.0 {
            return Bite { take: 0.0, way, ridge: 0.0, streak: 0.0 };
        }
        let (g, g2, g3) = (self.g.on(z, q), self.g2.on(z, q), self.g3.on(z, q));
        let s = ((v / half + 1.0) / 2.0).clamp(0.0, 1.0);
        let e = sig((half - v - self.rag * 0.35 * self.ragged.on(z, z)) / 0.8) * sig((v + half) / (half * 0.1));
        let ends = sig((u - 26.0 - 14.0 * g) / 5.0) * sig((end - u + self.run * 0.5 * g) / 9.0);
        let take = e * ends * (self.deep * ((1.0 - self.lean) + self.lean * s.powf(1.3) * 1.5) + self.grain * g + 0.16 * g2 + 0.22 * g3).clamp(0.0, 3.0);
        let pushed = (-((v - half - 2.0) / 1.7).powi(2)).exp() * (1.0 + 0.6 * g2).clamp(0.0, 2.0) + if v.abs() < half { 0.7 * (-((end + self.run * 0.5 * g - u) / 7.0).powi(2)).exp() } else { 0.0 };
        Bite { take, way, ridge: pushed * sig((u - 26.0) / 5.0), streak: (0.55 + 0.5 * g).clamp(0.0, 2.0) }
    }

    /// The coats after this blade: taken from the top down, and laid down again a little further on (`Wall.blade`).
    fn over(&self, z: Pt, take: f32, b: &Bite, before: impl Fn(Pt) -> Coats) -> Coats {
        let mut c = before(z);
        let on = (take * 2.2).clamp(0.0, 1.0);
        if on < 0.004 {
            return c;
        }
        let (sn, cs) = b.way.sin_cos();
        let up = before((z.0 - self.carry * f64::from(cs), z.1 - self.carry * f64::from(sn))).t;
        let mut left = take.clamp(0.0, 9.0);
        for q in (0..4).rev() {
            let t = left.min(1.0);
            left = (left - 1.0).max(0.0);
            c.t[q] = (c.t[q] * (1.0 - 0.97 * t) + self.load * on * up[q] * b.streak * (0.35 + 0.65 * t)).clamp(0.0, 1.25);
            c.a[q] = mix(c.a[q], b.way, 0.95 * on);
        }
        c
    }
}

/// A sky ground; rose that turns to olive over a hand's width of brown; violet-black gathered in the middle and along the
/// bottom; an older blade has thinned the rose in long pale lanes, and one wide blade went through everything.
struct Pelt {
    low: Noise,
    mid: Noise,
    fine: Noise,
    lane: Noise,
    border: Noise,
    nap: Noise,
    ways: [Noise; 3],
    first: Sweep,
    second: Sweep,
    scrape: f32,
    /// The handed-in fields end at the research sheet's edge, and so did its paint.
    held: bool,
}

/// It lay this far over on the sheet that was judged, so that its dried corner fell off the paper.
const OVER: f64 = 130.0;
/// Which way its lanes run, radians.
const LANES: f64 = -0.34;

impl Pelt {
    fn new(s: &Sheet, scrape: f64) -> Pelt {
        let a = s.area;
        let lanes = {
            let corners = [(a.0, a.1), (a.2, a.1), (a.0, a.3), (a.2, a.3)].map(|c| along((c.0 + OVER, c.1), LANES));
            corners.iter().fold((f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY), |b, q| (b.0.min(q.0), b.1.min(q.1), b.2.max(q.0), b.3.max(q.1)))
        };
        let (((low, mid), (fine, lane)), ((border, nap), (ways, (first, second)))) = rayon::join(
            || rayon::join(|| (s.patches("low", 150.0, 0, 3, -0.5), s.patches("mid", 36.0, 4, 4, 0.0)), || (s.fine("fine", 5.0, 8, 3), s.given.or("lane", || Noise::grain(lanes, (70.0, 9.0), s.seed + 12)))),
            || {
                rayon::join(
                    || (s.patches("border", 120.0, 16, 3, 0.7), s.patches("nap", 95.0, 20, 1, -1.23)),
                    || {
                        rayon::join(
                            || [("way1", 24.0, 24), ("way2", 30.0, 25), ("way3", 18.0, 26)].map(|(n, mm, k)| s.patches(n, mm, k, 1, 0.0)),
                            || {
                                rayon::join(
                                    || Sweep::new(s, "a", &[(-90.0, 90.0), (150.0, 40.0), (420.0, -30.0)], [34.0, 1.6, 0.8, 60.0, 0.9, 12.0, 130.0, 0.5], 32),
                                    || Sweep::new(s, "b", &[(-80.0, 300.0), (110.0, 236.0), (330.0, 180.0), (680.0, 128.0)], [40.0, 3.3, 0.55, 150.0, 0.85, 9.0, 130.0, 0.42], 40),
                                )
                            },
                        )
                    },
                )
            },
        );
        Pelt { low, mid, fine, lane, border, nap, ways, first, second, scrape: scrape as f32, held: !s.given.is_empty() }
    }

    fn painted(&self, z: Pt) -> Coats {
        if self.held && (z.0 < 9.0 || z.1 < 9.0 || z.0 > 585.0 || z.1 > 411.0) {
            return Coats { t: [0.0; 4], a: [0.0; 4] };
        }
        let (low, mid, fine) = (self.low.on(z, z), self.mid.on(z, z), self.fine.on(z, z));
        let (x, y) = ((z.0 + OVER) as f32, z.1 as f32);
        let moved = (z.0 + OVER, z.1);
        let lane = self.lane.on(z, along(moved, LANES));
        let side = sig((x * 0.9 - y * 0.30 - 318.0 + 52.0 * self.border.on(z, z) + 16.0 * mid) / 50.0);
        let r = ((x - 450.0) / 1.15).hypot(y - 250.0);
        let deep = (1.05 * (-(r / 74.0).powf(1.6) + 0.25 * mid).exp() + 0.85 * sig((y * 0.95 - x * 0.12 - 268.0 + 26.0 * low + 12.0 * mid) / 22.0)).clamp(0.0, 1.0);
        let nap = -0.28 + 0.45 * self.nap.on(z, z);
        let way = |k: usize| self.ways[k].on(z, z);
        Coats {
            t: [
                0.88 + 0.05 * mid,
                0.95 * (1.0 - side) * (1.0 - 0.45 * deep) * (0.80 + 0.22 * lane + 0.10 * fine) + 0.05 * mid,
                0.90 * side * (0.80 + 0.20 * lane + 0.16 * fine) + 0.05 * fine,
                0.92 * deep * (0.70 + 0.5 * sig((fine + 0.8 * mid) / 0.4)) + 0.02,
            ]
            .map(|t| t.clamp(0.0, 1.25)),
            a: [nap + 0.15 * mid, nap + 0.30 * way(0), nap + 0.42 + 0.35 * way(1), nap - 0.4 + 0.5 * way(2)],
        }
    }

    fn once(&self, z: Pt) -> Coats {
        let b = self.first.at(z);
        self.first.over(z, 0.8 * self.scrape * b.take, &b, |z| self.painted(z))
    }
}

fn along(q: Pt, a: f64) -> Pt {
    let (sn, cs) = a.sin_cos();
    (q.0 * cs + q.1 * sn, -q.0 * sn + q.1 * cs)
}

impl Surface for Pelt {
    fn at(&self, z: Pt) -> Coats {
        let b = self.second.at(z);
        // Three coats and a little of the ground; past 1 the ground goes too.
        let most = 3.04 + 1.2 * (self.scrape - 1.0).max(0.0);
        let mut c = self.second.over(z, (self.scrape * b.take).min(most), &b, |z| self.once(z));
        if b.ridge > 0.0 {
            c.t[3] = (c.t[3] + 0.55 * self.scrape.min(1.0) * b.ridge * (0.3 + 0.7 * sig(self.mid.on(z, z) / 0.4))).clamp(0.0, 1.1);
        }
        c
    }
}

// ---- cut to the shapes ------------------------------------------------------------------------------------------------

/// How much of the contour dissolves, and how far in, mm at 1.
struct Fray {
    g: Grid,
    deep: Vec<f32>,
    where_: Noise,
    loose: Noise,
    much: f32,
    lost: f32,
}

impl Fray {
    fn new(plate: &Plate, much: f64, size: f64, seed: i64) -> Fray {
        let t = plate.tight;
        let g = Grid::over((t.0 - 2.0, t.1 - 2.0, t.2 + 2.0, t.3 + 2.0), 1f64.max(((t.2 - t.0) * (t.3 - t.1) / 1.0e6).sqrt()));
        let flat: Vec<Shore> = plate.edge.concat();
        let (mut deep, _) = arrival(&g, &flat);
        deep.iter_mut().zip(inside(&g, &plate.rings)).filter(|(_, on)| !on).for_each(|(d, _)| *d = 0.0);
        let small = size.clamp(0.4, 1.0);
        Fray { g, deep, where_: Noise::new(t, 60.0 * small, seed + 60, 2), loose: Noise::new(t, 14.0 * small, seed + 64, 4), much: much as f32, lost: (34.0 * small * (0.35 + 0.65 * much)) as f32 }
    }
    /// What is left of the paint at a place (`edge` of `r17_cover_paint.py`, its lost kind, inside the shape only).
    fn left(&self, q: Pt) -> f32 {
        let d = self.g.sample(&self.deep, q.0, q.1);
        if d > 1.6 * self.lost {
            return 1.0;
        }
        // At 0.5 about half the contour lets go, at 1 all of it.
        let here = sig((self.where_.at(q.0, q.1) + 4.2 * self.much - 2.1) / 0.25) * (self.much * 8.0).min(1.0);
        let gone = sig((d - 0.5 * self.lost + 0.5 * self.lost * self.loose.at(q.0, q.1)) / (0.16 * self.lost));
        1.0 - here * (1.0 - gone)
    }
}

pub fn run(outlines: &[Vec<Pt>], bed: (f64, f64), margin: f64, p: &Params, given: &Arc<Given>) -> Drawn {
    let widest = p.inks.iter().map(|i| i.width).fold(0.0, f64::max);
    let Some(plate) = Plate::new(outlines, bed, p.mark, widest) else { return Drawn::nothing(p.inks.len()) };
    let lie = Lie::new(p);
    let t = plate.tight;
    let corners = [(t.0, t.1), (t.2, t.1), (t.0, t.3), (t.2, t.3)].map(|c| lie.under(c));
    let mut a = corners.iter().fold((f64::INFINITY, f64::INFINITY, f64::NEG_INFINITY, f64::NEG_INFINITY), |b, q| (b.0.min(q.0), b.1.min(q.1), b.2.max(q.0), b.3.max(q.1)));
    a = (a.0 - 5.0, a.1 - 5.0, a.2 + 5.0, a.3 + 5.0);
    if p.preset == "pelt" {
        // Its blades bring paint from up to twice their carry away, to the left and a little below.
        a = (a.0 - 262.0, a.1 - 10.0, a.2, a.3 + 110.0);
    }
    let sheet = Sheet { area: a, k: p.patches, seed: p.seed * 64, given };
    let scraped;
    let pelt;
    let (surface, hands): (&dyn Surface, [((f64, f64), f64, f64); 4]) = if p.preset == "pelt" {
        pelt = Pelt::new(&sheet, p.scrape);
        (&pelt, [((18.0, 90.0), 0.22, 1.5), ((9.0, 46.0), 0.38, 0.7), ((8.0, 38.0), 0.4, 0.7), ((5.0, 26.0), 0.45, 0.5)])
    } else {
        scraped = Scraped::new(&sheet, p.scrape);
        (&scraped, [((9.0, 46.0), 0.5, 1.5), ((7.0, 36.0), 0.3, 1.0), ((5.0, 24.0), 0.45, 0.7), ((4.0, 22.0), 0.4, 0.7)])
    };
    let fray = (p.fray > 0.0).then(|| Fray::new(&plate, p.fray, p.mark, p.seed * 64));
    let cells = plate.cells(|q, d, tan| {
        let Coats { t, a } = surface.at(lie.under(q));
        let left = fray.as_ref().map_or(1.0, |f| f.left(q));
        // Along the contour for the last millimetre or two; not where it has dissolved.
        let k = (-(d / 1.6).powi(2)).exp() * left;
        let mut c = Cell::default();
        for i in 0..4 {
            c.0[i] = t[i] * left;
            let a = a[i] + lie.turn;
            (c.1[i], c.2[i]) = twice(match tan.filter(|_| k > 0.004) {
                Some(tan) => mix(a, tan, k),
                None => a,
            });
        }
        c
    });
    let hands: Vec<Hand> = hands.iter().map(|(long, turn, width)| Hand { long: *long, turn: *turn, tries: 1.05, width: *width, off: 0.1 + 0.02 * width, reach: None }).collect();
    plate.draw(&cells, &p.inks, &hands, p.mark, bed, margin, p.seed)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The same place of the surface has the same paint whatever part of it is being looked at, so another shape on the
    /// sheet, or one that moved, changes nothing under the others.
    #[test]
    fn the_surface_is_a_function_of_the_place() {
        let given = Arc::default();
        let of = |area| Sheet { area, k: 0.6, seed: 64, given: &given };
        let (small, large) = ((-60.0, 80.0, 330.0, 420.0), (-600.0, -300.0, 900.0, 800.0));
        let pairs: [[Box<dyn Surface>; 2]; 2] = [[small, large].map(|a| Box::new(Scraped::new(&of(a), 1.0)) as Box<dyn Surface>), [small, large].map(|a| Box::new(Pelt::new(&of(a), 1.0)) as Box<dyn Surface>)];
        for [a, b] in &pairs {
            for k in 0..200 {
                let z = (220.0 + f64::from(k % 20) * 5.0, 100.0 + f64::from(k / 20) * 20.0);
                let (p, q) = (a.at(z), b.at(z));
                for i in 0..4 {
                    assert!((p.t[i] - q.t[i]).abs() < 2e-3, "{z:?}: {:?} {:?}", p.t, q.t);
                }
            }
        }
    }

    #[test]
    fn sliding_moves_it_and_turning_turns_it_about_the_same_point() {
        let mut p = super::super::preset("scraped").unwrap().params();
        (p.slide, p.turn, p.patches) = ((100.0, 80.0), 90.0, 0.5);
        let lie = Lie::new(&p);
        assert_eq!(lie.under((100.0, 80.0)), MIDDLE);
        // Ten millimetres down the paper is twenty along the surface, which lies a quarter turn round.
        let q = lie.under((100.0, 90.0));
        assert!((q.0 - MIDDLE.0 - 20.0).abs() < 1e-9 && (q.1 - MIDDLE.1).abs() < 1e-9, "{q:?}");
        // Laid through a place, the scrape's middle is there.
        p.slide = through((100.0, 80.0), &p);
        let q = Lie::new(&p).under((100.0, 80.0));
        assert!((q.0 - MIDDLE.0).abs() < 1.5 && (q.1 - MIDDLE.1 - 45.0).abs() < 1.5, "{q:?}");
    }

    #[test]
    fn no_scrape_takes_nothing_and_fraying_only_takes_away() {
        let square = vec![(20.0, 20.0), (120.0, 20.0), (120.0, 120.0), (20.0, 120.0)];
        let metres = |v: serde_json::Value| -> f64 {
            let d = super::super::run(std::slice::from_ref(&square), (300.0, 218.0), 0.0, &v).unwrap();
            d.inks.iter().flatten().flat_map(|m| m.windows(2)).map(|s| (s[1].0 - s[0].0).hypot(s[1].1 - s[0].1)).sum()
        };
        let r = |fray: f64| serde_json::json!({"preset": "pelt", "mark": 0.6, "patches": 0.4, "slide": [70, 70], "fray": fray});
        let (clean, half, all) = (metres(r(0.0)), metres(r(0.5)), metres(r(1.0)));
        assert!(clean > 1.03 * half && half > 1.03 * all, "{clean} {half} {all}");
        let sheet = Sheet { area: (-60.0, 80.0, 330.0, 420.0), k: 1.0, seed: 64, given: &Arc::default() };
        let (none, full) = (Pelt::new(&sheet, 0.0), Pelt::new(&sheet, 1.0));
        let z = (110.0, 236.0);
        assert_eq!(none.at(z).t, none.painted(z).t);
        assert!(full.at(z).t[1] < none.at(z).t[1]);
    }
}
