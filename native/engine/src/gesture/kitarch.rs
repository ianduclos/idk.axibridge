//! `arrangers_arch.py` (the `arch` arranger: ccolour's composer with four past keeps in new roles)
//! with the parts of `arrangers_ccolour.py` it imports (`decide`, `pen_plan`, `act_core`,
//! `act_counter`, `container_polygon`, `colour`, `_settle`, `_split`), and `renderers_arch.arch_ink`.
//!
//! The composition score (`build_score`, `ctx.note`) and ccolour's log never reach an ink and draw
//! nothing, so they are not built.
//!
//! Numbers as Python computes them: `cKDTree.query_ball_point` (ccolour's `nearest_other`) in the
//! tree's order (`kdtree::KdOrder`); `cKDTree.query(x)` indices (the contact event) the lowest on an
//! exact distance tie (cKDTree's traversal there is not reproduced: not seen); `x.mean(axis=0)` a
//! left fold; `np.convolve(x, ones(n) / n, "same")` numpy's `_pyarray_correlate` with `DOUBLE_dot`;
//! a numpy float64 scalar `** 0.5` is libm `pow`.

use std::sync::Arc;

use serde_json::{json, Map, Value};

use crate::geom::poly::Geom;
use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kdtree::KdOrder;
use super::kit::{self, Ctx, Ink, Mark, Part, Tag};
use super::kitfound::{arclen, clip_rect, rect_polygon, resample};
use super::kitmeasure::mean0;
use super::kitplay::{self, Play};
use super::nprandom::Rng;
use super::npmath;

const PI: f64 = std::f64::consts::PI;
const HAND_POOL: [&str; 12] = ["dance_thrusting", "river_bend", "trail_miner", "dancer_madeline", "mime_mantis", "fly_fru",
                               "meander69", "hokusai", "dance_staccato", "mime_roadrunner", "river_belt", "trail_slime"];
const DARK: [&str; 8] = ["black", "blue", "red", "green", "purple", "magenta", "cyan", "orange"];
const LIGHT: [&str; 8] = ["blue-400", "red-400", "green-400", "purple-400", "magenta-400", "cyan-400", "orange-400", "yellow-400"];
const MODES: [&str; 5] = ["registers", "lines", "mono", "inverted", "pair"];
const EVENTS: [&str; 6] = ["carry", "ride", "answer", "reverse", "contact", "spill"];
const FAMILIES: [&str; 4] = ["danced", "swell", "flicker", "passer"];

fn hue(c: &str) -> &str {
    c.split('-').next().unwrap_or(c)
}

fn st(s: &str) -> &'static str {
    super::kitfound::FLEXOKI.iter().find(|(k, _)| *k == s).map(|(k, _)| *k).unwrap_or("black")
}

fn u(rng: &mut Rng, a: f64, b: f64) -> f64 {
    rng.uniform(a, b)
}

fn pick_p(rng: &mut Rng, p: &[f64]) -> usize {
    let s = npmath::sum(p);
    let q: Vec<f64> = p.iter().map(|x| x / s).collect();
    rng.choice_p(&q)
}

fn pick_n(rng: &mut Rng, n: usize) -> usize {
    rng.integers(n as u64) as usize
}

fn r1(x: f64) -> f64 {
    pyfloat::round_ndigits(x, 1)
}

/// numpy's scalar `np.clip`.
fn npclip(x: f64, lo: f64, hi: f64) -> f64 {
    let v = if x > lo { x } else { lo };
    if v < hi { v } else { hi }
}

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

fn norm(v: Pt) -> f64 {
    accel::norm(&[v.0, v.1])
}

fn bounds_of(p: &[Pt]) -> (Pt, Pt) {
    let (mut lo, mut hi) = (p[0], p[0]);
    for &(x, y) in &p[1..] {
        lo = (lo.0.min(x), lo.1.min(y));
        hi = (hi.0.max(x), hi.1.max(y));
    }
    (lo, hi)
}

// ---------------------------------------------------------------------------
// the plan
// ---------------------------------------------------------------------------

#[derive(Clone, Debug)]
struct FoundP {
    kind: String,
    voice: Map<String, Value>,
    bx: [f64; 5],
}

#[derive(Clone, Debug)]
struct MadeP {
    hand: String,
    length: f64,
    bx: [f64; 4],
}

#[derive(Clone, Debug)]
struct ContainerP {
    rect: [f64; 4],
    angle: f64,
    refuse: i64,
}

#[derive(Clone, Debug)]
struct Traverse {
    a: Pt,
    via: Pt,
    b: Pt,
    hands: Vec<String>,
    zoom: f64,
    pull: f64,
    mass_w: f64,
    nib_w: f64,
    amount: f64,
}

#[derive(Clone, Debug)]
struct Intruder {
    bx: [f64; 4],
    hand: String,
    length: f64,
    profile: String,
    size: f64,
    tail: f64,
    duet: bool,
    duet_ink: &'static str,
}

#[derive(Clone, Debug)]
struct Flicker {
    trail: &'static str,
    host: &'static str,
    n: usize,
    size: [f64; 2],
    nib_mm: f64,
    on_traverse: bool,
}

#[derive(Clone, Debug)]
struct Passer {
    from: &'static str,
    core_hand: String,
    a: Pt,
    via: Pt,
    b: Pt,
    zoom: f64,
    pull: f64,
    depth: f64,
    ink: &'static str,
    core_ink: &'static str,
}

#[derive(Clone, Debug, Default)]
struct Pens {
    n: usize,
    palette: Vec<&'static str>,
    mode: &'static str,
    own: Vec<(&'static str, &'static str)>,
    line_pens: Vec<&'static str>,
    lend: Vec<(String, &'static str)>,
    events: Vec<&'static str>,
    budget: usize,
    per_line: usize,
    min_run: f64,
    p_lie: f64,
    lie_mm: f64,
    p_end: f64,
    /// found, traverse, counter, container, intruder
    weights: [(&'static str, f64); 5],
}

impl Pens {
    fn own(&self, r: &str) -> Option<&'static str> {
        self.own.iter().find(|(k, _)| *k == r).map(|(_, v)| *v)
    }

    fn set_own(&mut self, r: &'static str, c: &'static str) {
        match self.own.iter_mut().find(|(k, _)| *k == r) {
            Some(e) => e.1 = c,
            None => self.own.push((r, c)),
        }
    }

    fn lend(&self, k: &str) -> Option<&'static str> {
        self.lend.iter().find(|(q, _)| q == k).map(|(_, v)| *v)
    }

    fn weight(&self, r: &str) -> Option<f64> {
        self.weights.iter().find(|(k, _)| *k == r).map(|(_, v)| *v)
    }
}

#[derive(Clone, Debug)]
struct Plan {
    w: f64,
    h: f64,
    lines: usize,
    core: [f64; 4],
    found: Vec<FoundP>,
    made: Vec<MadeP>,
    play: (i64, f64, i64, f64, i64, [f64; 2], f64, f64, f64),
    container: Option<ContainerP>,
    /// presence only for ccolour's own traverse, counter, intruder (decide), then arch's
    cc_traverse_pen: Option<f64>,
    counter: Option<(String, [f64; 4], String)>,
    cc_intruder_pen: Option<f64>,
    pens: Pens,
    traverse: Option<Traverse>,
    intruder: Option<Intruder>,
    flicker: Option<Flicker>,
    passer: Option<Passer>,
}

fn pen_plan(rng: &mut Rng, plan: &Plan, pens: i64, mode: &str, traverse_present: bool, intruder_present: bool,
            traverse_pen: f64, intruder_pen: f64) -> Pens {
    let n = if pens != 0 { pens as usize } else { [1, 2, 3, 4, 5][rng.choice_p(&[0.04, 0.26, 0.31, 0.25, 0.14])] };
    let first = DARK[pick_p(rng, &[0.42, 0.13, 0.1, 0.08, 0.1, 0.06, 0.06, 0.05])];
    let mut pal = vec![first];
    let mut pool: Vec<&'static str> = DARK.iter().chain(LIGHT.iter()).copied().filter(|c| hue(c) != hue(first)).collect();
    while pal.len() < n && !pool.is_empty() {
        let c = pool[pick_n(rng, pool.len())];
        pal.push(c);
        pool.retain(|q| hue(q) != hue(c));
    }
    let mut present: Vec<&'static str> = vec!["found", "made"];
    if traverse_present {
        present.push("traverse");
    }
    if plan.counter.is_some() {
        present.push("counter");
    }
    if plan.container.is_some() {
        present.push("container");
    }
    if intruder_present {
        present.push("intruder");
    }
    let mode: &'static str = if mode == "auto" {
        if n == 1 { "mono" } else { MODES[pick_p(rng, &[0.3, 0.24, 0.13, 0.13, 0.2])] }
    } else {
        MODES.iter().find(|m| **m == mode).copied().unwrap_or("mono")
    };
    let mut pp = Pens { n, mode, ..Default::default() };
    let lines = plan.lines;
    let mut line_pens = vec![pal[0]; lines];
    let has = |r: &str| present.contains(&r);
    if mode == "mono" || n == 1 {
        for r in &present {
            pp.set_own(r, pal[0]);
        }
        if n > 1 && has("intruder") {
            pp.set_own("intruder", pal[pal.len() - 1]);
        }
        if n > 2 && has("container") {
            pp.set_own("container", pal[1]);
        }
    } else if mode == "registers" {
        let mut order = present.clone();
        rng.shuffle(&mut order);
        order.retain(|r| *r != "made");
        pp.set_own("made", pal[0]);
        for (i, r) in order.iter().enumerate() {
            pp.set_own(r, if n > 1 { pal[(i + 1) % n] } else { pal[0] });
        }
    } else if mode == "lines" {
        let k = if n > 1 { (n as i64).min(rng.integers_range(2, 4)) as usize } else { 1 };
        line_pens = (0..lines).map(|i| pal[i % k]).collect();
        rng.shuffle(&mut line_pens);
        for r in &present {
            pp.set_own(r, if *r != "made" { pal[k.min(n - 1)] } else { pal[0] });
        }
        pp.set_own("intruder", pal[0]);
    } else if mode == "inverted" {
        for r in &present {
            pp.set_own(r, pal[1 % n]);
        }
        pp.set_own("found", pal[0]);
        pp.set_own("intruder", pal[0]);
    } else {
        let mut camp: Vec<(&str, usize)> = present.iter().map(|r| (*r, rng.integers(2) as usize)).collect();
        for (r, c) in camp.iter_mut() {
            if *r == "found" {
                *c = 0;
            }
            if *r == "made" {
                *c = 1;
            }
        }
        for (r, c) in &camp {
            pp.set_own(r, pal[c % n]);
        }
        if n > 2 && has("intruder") {
            pp.set_own("intruder", pal[2]);
        }
    }
    if mode != "lines" {
        line_pens = vec![pp.own("made").unwrap(); lines];
    }
    if n > 1 && has("container") && line_pens.contains(&pp.own("container").unwrap()) {
        let c = pal.iter().rev().copied().find(|c| !line_pens.contains(c)).unwrap_or(pal[pal.len() - 1]);
        pp.set_own("container", c);
    }
    if mode == "mono" && n > 1 {
        let acc = &pal[1..];
        for (i, f) in plan.found.iter().enumerate() {
            let k = format!("found:{}", f.kind);
            let v = acc[i % acc.len()];
            match pp.lend.iter_mut().find(|(q, _)| *q == k) {
                Some(e) => e.1 = v,
                None => pp.lend.push((k, v)),
            }
        }
        if rng.random() < 0.5 {
            let j = rng.integers(lines as u64);
            pp.lend.push((format!("line:{j}"), acc[acc.len() - 1]));
        }
    }
    let mut on: Vec<&'static str> = Vec::new();
    for (e, p) in EVENTS.iter().zip([0.75, 0.4, 0.5, 0.35, 0.45, 0.85]) {
        if rng.random() < p {
            on.push(e);
        }
    }
    if on.contains(&"spill") && plan.container.is_none() {
        on.retain(|e| *e != "spill");
    }
    if n > 1 && on.is_empty() {
        on = vec!["carry"];
    }
    pp.weights = [("found", plan.play.8), ("traverse", traverse_pen), ("counter", 0.3), ("container", 0.3), ("intruder", intruder_pen)];
    pp.events = on;
    pp.line_pens = line_pens;
    let bi = rng.integers_range(2, 4);
    pp.budget = (bi + pyfloat::round(lines as f64 * u(rng, 0.1, 0.4))) as usize;
    pp.per_line = [1, 2, 3][pick_p(rng, &[0.35, 0.45, 0.2])];
    pp.min_run = r1(u(rng, 10.0, 24.0));
    pp.p_lie = [0.0, 0.35, 0.75][pick_p(rng, &[0.3, 0.4, 0.3])];
    pp.lie_mm = r1(u(rng, 15.0, 90.0));
    pp.p_end = [0.0, 0.2][pick_p(rng, &[0.7, 0.3])];
    pp.palette = pal;
    pp
}

/// `ccolour.decide(rng, W, H, density=, pens=, mode=, hands=)`.
fn decide(rng: &mut Rng, w: f64, h: f64, density: f64, pens: i64, mode: &str, hands: &[String]) -> Plan {
    let pick_hand = |rng: &mut Rng| hands[pick_n(rng, hands.len())].clone();
    let lines = {
        let z = rng.normal(0.0, 0.8);
        (pyfloat::round(1.0 + density * 10.0 + z)).clamp(1, 12) as usize
    };
    let sx = [-1.0, 1.0][pick_n(rng, 2)];
    let sy = [-1.0, 1.0][pick_n(rng, 2)];
    let cx = w * (0.5 + sx * u(rng, 0.04, 0.3));
    let cy = h * (0.5 + sy * u(rng, 0.0, 0.28));
    let share = u(rng, 0.3, 0.5) + 0.35 * density;
    let cw = pyfloat::min(w * share * u(rng, 0.8, 1.1), w * 0.92);
    let ch = pyfloat::min(h * share * u(rng, 0.8, 1.15), h * 0.92);
    let core = [r1(cx), r1(cy), r1(cw), r1(ch)];
    let mut kinds: Vec<&str> = Vec::new();
    if rng.random() < 0.62 {
        kinds.push("chart");
    }
    if rng.random() < 0.5 {
        kinds.push("river");
    }
    if rng.random() < 0.28 {
        kinds.push("machine");
    }
    if kinds.is_empty() {
        kinds.push(["chart", "river", "machine"][pick_p(rng, &[0.45, 0.35, 0.2])]);
    }
    let mut found = Vec::new();
    for k in kinds {
        let a = rng.uniform(0.0, 2.0 * PI);
        let off = u(rng, 0.15, 0.55);
        let fx = (cx + pyfloat::cos(a) * off * cw / 2.0) / w;
        let fy = (cy + pyfloat::sin(a) * off * ch / 2.0) / h;
        let (fw, fh, ang, spec);
        if k == "chart" {
            fw = u(rng, 0.3, 0.75);
            fh = u(rng, 0.2, 0.55);
            let c3 = [u(rng, -6.0, 6.0), u(rng, -25.0, 25.0), 90.0 + u(rng, -5.0, 5.0)];
            ang = c3[pick_p(rng, &[0.6, 0.3, 0.1])];
            let rows = rng.integers_range(2, 7);
            let hd = pick_hand(rng);
            let len = r1(u(rng, 3.0, 8.0));
            spec = json!({"id": "diagram", "chart": "kappa", "rows": rows, "label_h": 2.2, "hands": [hd], "length": len});
        } else if k == "river" {
            fw = u(rng, 0.45, 1.05);
            fh = u(rng, 0.1, 0.32);
            let c3 = [u(rng, -12.0, 12.0), u(rng, -50.0, 50.0), 90.0 + u(rng, -10.0, 10.0)];
            ang = c3[pick_p(rng, &[0.5, 0.35, 0.15])];
            let start = pyfloat::round_ndigits(u(rng, 0.0, 0.9), 3);
            let span = [350, 700, 1300, 2400, 3600][pick_n(rng, 5)];
            spec = json!({"id": "oehlen_found_river", "tile": "SB19", "rank": 0, "start": start, "span_w": span, "angle": 0.0,
                          "stems": "grwl_far_sb19"});
        } else {
            fw = u(rng, 0.25, 0.7);
            fh = u(rng, 0.12, 0.4);
            ang = u(rng, -20.0, 20.0);
            let g = ["stair", "ruler", "compass", "koch"][pick_n(rng, 4)];
            let hd = pick_hand(rng);
            let len = r1(u(rng, 2.0, 5.0));
            spec = json!({"id": "machine", "grammar": g, "hand": hd, "length": len});
        }
        let (fw, fh) = (pyfloat::min(fw, 0.94), pyfloat::min(fh, 0.94));
        let r3 = |x: f64| pyfloat::round_ndigits(x, 3);
        found.push(FoundP { kind: k.into(), voice: spec.as_object().unwrap().clone(),
                            bx: [r3(npclip(fx, fw / 2.0 + 0.03, 1.0 - fw / 2.0 - 0.03)), r3(npclip(fy, fh / 2.0 + 0.03, 1.0 - fh / 2.0 - 0.03)),
                                 r3(fw), r3(fh), r1(ang)] });
    }
    let mut made = Vec::new();
    for _ in 0..lines {
        let r = rng.random();
        let (bw, bh) = if r < 0.3 {
            (u(rng, 0.1, 0.25), u(rng, 0.1, 0.25))
        } else if r < 0.8 {
            (u(rng, 0.25, 0.6), u(rng, 0.25, 0.6))
        } else {
            (u(rng, 0.6, 0.95), u(rng, 0.4, 0.9))
        };
        let mut mx = (cx + rng.normal(0.0, 0.22) * cw) / w;
        let mut my = (cy + rng.normal(0.0, 0.22) * ch) / h;
        if rng.random() < 0.15 {
            mx = u(rng, 0.15, 0.85);
            my = u(rng, 0.15, 0.85);
        }
        let hd = pick_hand(rng);
        let len = r1(u(rng, 1.6, 4.5));
        let r3 = |x: f64| pyfloat::round_ndigits(x, 3);
        made.push(MadeP { hand: hd, length: len, bx: [r3(npclip(mx, bw / 2.0, 1.0 - bw / 2.0)), r3(npclip(my, bh / 2.0, 1.0 - bh / 2.0)), r3(bw), r3(bh)] });
    }
    let heavy = [0.7, 1.0, 1.4][pick_p(rng, &[0.3, 0.45, 0.25])];
    let answers = rng.integers_range(1, 4);
    let answer_p = pyfloat::round_ndigits(u(rng, 0.3, 0.9), 2);
    let catches = rng.integers_range(2, 6);
    let ride = r1(u(rng, 12.0, 30.0));
    let cover_after = [-1, 1, 2, (lines as i64 - 1).max(0)][pick_p(rng, &[0.35, 0.25, 0.2, 0.2])];
    let cwh = [r1(u(rng, 16.0, 40.0)), r1(u(rng, 40.0, 90.0))];
    let hair = pyfloat::round_ndigits([0.2, 0.25, 0.3][pick_n(rng, 3)], 2);
    let fpen = pyfloat::round_ndigits([0.2, 0.25, 0.35][pick_n(rng, 3)], 2);
    let mut container = None;
    if rng.random() < 0.5 {
        let a = rng.uniform(0.0, 2.0 * PI);
        let kx = cx + pyfloat::cos(a) * cw * u(rng, 0.1, 0.35);
        let ky = cy + pyfloat::sin(a) * ch * u(rng, 0.1, 0.35);
        let kw = cw * u(rng, 0.35, 0.75);
        let kh = ch * u(rng, 0.35, 0.8);
        let kx = npclip(kx, kw / 2.0 + 8.0, w - kw / 2.0 - 8.0);
        let ky = npclip(ky, kh / 2.0 + 8.0, h - kh / 2.0 - 8.0);
        let angle = r1(u(rng, -5.0, 5.0));
        let refuse = rng.integers_range(0, (lines as i64).max(1));
        container = Some(ContainerP { rect: [r1(kx), r1(ky), r1(kw), r1(kh)], angle, refuse });
    }
    let mut cc_traverse_pen = None;
    if rng.random() < 0.72 {
        let _kind = pick_p(rng, &[0.25, 0.25, 0.2, 0.15, 0.15]);
        if w >= h * 1.3 || rng.random() < 0.5 {
            let _ = (u(rng, 0.0, 0.12), u(rng, 0.1, 0.9));
            let _ = (u(rng, 0.0, 0.12), u(rng, 0.1, 0.9));
        } else {
            let _ = (u(rng, 0.1, 0.9), u(rng, 0.0, 0.1));
            let _ = (u(rng, 0.1, 0.9), u(rng, 0.0, 0.1));
        }
        let _ = rng.random();
        let _band = u(rng, 0.08, 0.3);
        let pen = pyfloat::round_ndigits([0.25, 0.6, 1.0][pick_p(rng, &[0.4, 0.3, 0.3])], 2);
        let _hand = pick_n(rng, 5);
        cc_traverse_pen = Some(pen);
    }
    let mut counter = None;
    if rng.random() < 0.5 {
        let kind = ["mutual", "accrue", "loops", "knot"][pick_p(rng, &[0.3, 0.3, 0.15, 0.25])];
        let s = u(rng, 0.18, 0.34);
        let bw = w * s * u(rng, 0.9, 1.4);
        let bh = h * s * u(rng, 0.9, 1.4);
        let qx = npclip(w - cx + rng.normal(0.0, 0.08) * w, bw / 2.0 + 6.0, w - bw / 2.0 - 6.0);
        let qy = npclip(h - cy + rng.normal(0.0, 0.08) * h, bh / 2.0 + 6.0, h - bh / 2.0 - 6.0);
        let hd = pick_hand(rng);
        counter = Some((kind.to_string(), [r1(qx - bw / 2.0), r1(qy - bh / 2.0), r1(bw), r1(bh)], hd));
    }
    let mut cc_intruder_pen = None;
    if rng.random() < 0.6 {
        let nm = [1, 2, 3][pick_p(rng, &[0.5, 0.35, 0.15])];
        for _ in 0..nm {
            let _a = rng.uniform(0.0, 2.0 * PI);
            let _ = (u(rng, 0.75, 1.1), u(rng, 0.75, 1.1));
            let _shape = pick_p(rng, &[0.4, 0.2, 0.2, 0.2]);
            let _ = u(rng, -50.0, 50.0);
            let _ = u(rng, 0.12, 0.3);
        }
        cc_intruder_pen = Some(pyfloat::round_ndigits([1.2, 1.6, 2.0][pick_n(rng, 3)], 2));
    }
    let mut plan = Plan { w, h, lines, core, found, made, play: (answers, answer_p, catches, ride, cover_after, cwh, heavy, hair, fpen),
                          container, cc_traverse_pen, counter, cc_intruder_pen, pens: Pens::default(), traverse: None, intruder: None,
                          flicker: None, passer: None };
    plan.pens = pen_plan(rng, &plan, pens, mode, plan.cc_traverse_pen.is_some(), plan.cc_intruder_pen.is_some(),
                         plan.cc_traverse_pen.unwrap_or(0.4), plan.cc_intruder_pen.unwrap_or(1.6));
    plan
}

fn ray_exit(o: Pt, d: Pt, w: f64, h: f64, m: f64) -> Pt {
    let (lo, hi) = ((m * w, m * h), ((1.0 - m) * w, (1.0 - m) * h));
    let o = (npclip(o.0, lo.0 + 1e-6, hi.0 - 1e-6), npclip(o.1, lo.1 + 1e-6, hi.1 - 1e-6));
    let mut t: Option<f64> = None;
    for (dk, ok, lk, hk) in [(d.0, o.0, lo.0, hi.0), (d.1, o.1, lo.1, hi.1)] {
        if dk.abs() > 1e-9 {
            let v = ((if dk > 0.0 { hk } else { lk }) - ok) / dk;
            t = Some(match t { None => v, Some(x) => pyfloat::min(x, v) });
        }
    }
    let t = t.unwrap_or(0.0);
    (o.0 + d.0 * t, o.1 + d.1 * t)
}

fn rp(p: Pt) -> Pt {
    (r1(p.0), r1(p.1))
}

/// `plan_arch(rng, W, H, ...)`.
#[allow(clippy::too_many_arguments)]
fn plan_arch(rng: &mut Rng, w: f64, h: f64, density: f64, families: &[String], pens: i64, mode: &str, duet: f64,
             hands: &[String]) -> Plan {
    let density = if density < 0.0 { [0.2, 0.3, 0.4][pick_n(rng, 3)] } else { density };
    let pool: Vec<String> = if hands.is_empty() { HAND_POOL.iter().map(|s| s.to_string()).collect() } else { hands.to_vec() };
    let mut plan = decide(rng, w, h, density, pens, mode, &pool);
    let [cx, cy, cw, ch] = plan.core;
    plan.play.6 = pyfloat::min(plan.play.6, 0.5);
    for m in plan.made.iter_mut() {
        m.length = r1(pyfloat::min(m.length, 1.2 + 0.4 * m.length));
    }
    for f in plan.found.iter_mut() {
        if f.kind != "chart" {
            continue;
        }
        if rng.random() < 0.6 {
            f.kind = "river".into();
            let start = pyfloat::round_ndigits(u(rng, 0.0, 0.9), 3);
            let span = [350, 700, 1300, 2400, 3600][pick_n(rng, 5)];
            f.voice = json!({"id": "oehlen_found_river", "tile": "SB19", "rank": 0, "start": start, "span_w": span, "angle": 0.0,
                             "stems": "grwl_far_sb19"}).as_object().unwrap().clone();
        } else {
            f.kind = "machine".into();
            let g = ["stair", "ruler", "compass", "koch"][pick_n(rng, 4)];
            let hd = pool[pick_n(rng, pool.len())].clone();
            let len = r1(u(rng, 2.0, 5.0));
            f.voice = json!({"id": "machine", "grammar": g, "hand": hd, "length": len}).as_object().unwrap().clone();
        }
    }
    let mut seen: Vec<String> = Vec::new();
    plan.found.retain(|f| if seen.contains(&f.kind) { false } else { seen.push(f.kind.clone()); true });
    let mut fam: Vec<&str> = FAMILIES.iter().copied().filter(|f| families.iter().any(|x| x == f)).collect();
    if fam.len() > 2 {
        let mut keep: Vec<&str> = Vec::new();
        for (f, q) in FAMILIES.iter().zip([0.8, 0.75, 0.65, 0.55]) {
            if fam.contains(f) && rng.random() < q {
                keep.push(f);
            }
        }
        while keep.len() < 2 {
            let extra: Vec<&str> = fam.iter().copied().filter(|f| !keep.contains(f)).collect();
            keep.push(extra[pick_n(rng, extra.len())]);
        }
        fam = FAMILIES.iter().copied().filter(|f| keep.contains(f)).collect();
    }
    let c = (cx, cy);
    if fam.contains(&"danced") {
        let horiz = w >= h * 1.2 || rng.random() < 0.5;
        let ang = (if horiz { 0.0 } else { PI / 2.0 }) + u(rng, -0.45, 0.45) + if rng.random() < 0.5 { PI } else { 0.0 };
        let vx = u(rng, -0.22, 0.22) * cw;
        let vy = u(rng, -0.22, 0.22) * ch;
        let via = (c.0 + vx, c.1 + vy);
        let d = (pyfloat::cos(ang), pyfloat::sin(ang));
        let a = ray_exit(via, (-d.0, -d.1), w, h, 0.05);
        let b = ray_exit(via, d, w, h, 0.05);
        let hands3 = [["matisse", "shikasta", "lichtenberg"], ["shikasta", "matisse", "lichtenberg"], ["lichtenberg", "shikasta", "matisse"]]
            [pick_p(rng, &[0.6, 0.2, 0.2])];
        let zoom = pyfloat::round_ndigits(u(rng, 0.42, 0.62), 2);
        let pull = pyfloat::round_ndigits(u(rng, 0.04, 0.07), 3);
        let mass_w = r1(u(rng, 2.6, 4.2));
        let nib_w = pyfloat::round_ndigits(u(rng, 0.8, 1.4), 2);
        let amount = pyfloat::round_ndigits(u(rng, 0.6, 0.9), 2);
        plan.traverse = Some(Traverse { a: rp(a), via: rp(via), b: rp(b), hands: hands3.iter().map(|s| s.to_string()).collect(), zoom, pull,
                                        mass_w, nib_w, amount });
    }
    if fam.contains(&"swell") {
        let ang = rng.uniform(0.0, 2.0 * PI);
        let ax = cx + pyfloat::cos(ang) * cw / 2.0 * u(rng, 0.9, 1.2);
        let ay = cy + pyfloat::sin(ang) * ch / 2.0 * u(rng, 0.9, 1.2);
        let sz = u(rng, 0.42, 0.55) * pyfloat::min(w, h);
        let bw = sz * u(rng, 1.0, 1.4);
        let bh = sz * u(rng, 0.7, 0.95);
        let x0 = npclip(ax - bw / 2.0, 8.0, w - bw - 8.0);
        let y0 = npclip(ay - bh / 2.0, 8.0, h - bh - 8.0);
        let size = r1(npclip(0.15 * sz, 10.0, 17.0));
        let hand = ["shikasta", "meander69", "marden"][pick_p(rng, &[0.6, 0.25, 0.15])].to_string();
        let length = pyfloat::round_ndigits(u(rng, 0.42, 0.72), 2);
        let profile = ["drop", "press", "turn", "lens"][pick_p(rng, &[0.45, 0.2, 0.2, 0.15])].to_string();
        let tail = r1(size * u(rng, 2.0, 3.0));
        let d = rng.random() < duet;
        plan.intruder = Some(Intruder { bx: [r1(x0), r1(y0), r1(bw), r1(bh)], hand, length, profile, size, tail, duet: d, duet_ink: "red" });
    }
    if fam.contains(&"flicker") {
        let (trail, host) = [("particles", "rfoot"), ("levitation", "lhand"), ("staccato", "head"), ("mantis", "rhand")][pick_n(rng, 4)];
        let n = [2, 3][pick_p(rng, &[0.5, 0.5])];
        let size = [r1(u(rng, 14.0, 18.0)), r1(u(rng, 20.0, 28.0))];
        let nib_mm = pyfloat::round_ndigits(u(rng, 0.55, 0.85), 2);
        let on_t = pick_p(rng, &[0.7, 0.3]) == 1;
        plan.flicker = Some(Flicker { trail, host, n, size, nib_mm, on_traverse: on_t });
    }
    if fam.contains(&"passer") {
        let ang = rng.uniform(0.0, 2.0 * PI);
        let d = (pyfloat::cos(ang), pyfloat::sin(ang));
        let made_h: Vec<&String> = plan.made.iter().map(|m| &m.hand).collect();
        let core_hand = if made_h.is_empty() {
            "hokusai".to_string()
        } else {
            let mut uniq: Vec<&String> = made_h.clone();
            uniq.sort();
            uniq.dedup();
            let mut best = uniq[0];
            let cnt = |x: &String| made_h.iter().filter(|y| **y == x).count();
            for x in &uniq {
                if cnt(x) > cnt(best) {
                    best = x;
                }
            }
            best.clone()
        };
        if plan.container.is_none() {
            let kw = cw * u(rng, 0.45, 0.75);
            let kh = ch * u(rng, 0.45, 0.8);
            let a2 = rng.uniform(0.0, 2.0 * PI);
            let kx = npclip(cx + pyfloat::cos(a2) * cw * u(rng, 0.25, 0.5), kw / 2.0 + 8.0, w - kw / 2.0 - 8.0);
            let ky = npclip(cy + pyfloat::sin(a2) * ch * u(rng, 0.25, 0.5), kh / 2.0 + 8.0, h - kh / 2.0 - 8.0);
            let angle = r1(u(rng, -5.0, 5.0));
            let refuse = rng.integers_range(0, (plan.made.len() as i64).max(1));
            plan.container = Some(ContainerP { rect: [r1(kx), r1(ky), r1(kw), r1(kh)], angle, refuse });
        }
        let k = plan.container.as_ref().unwrap().rect;
        let zc = (k[0], k[1]);
        let a = ray_exit(zc, d, w, h, 0.06);
        let b = ray_exit(zc, (-d.0, -d.1), w, h, 0.06);
        let from = ["free3966", "meander69", "belt"][pick_p(rng, &[0.45, 0.35, 0.2])];
        let zoom = pyfloat::round_ndigits(u(rng, 0.5, 0.8), 2);
        let pull = pyfloat::round_ndigits(u(rng, 0.06, 0.09), 3);
        let depth = pyfloat::round_ndigits(u(rng, 0.1, 0.3), 2);
        plan.passer = Some(Passer { from, core_hand, a: rp(a), via: rp(zc), b: rp(b), zoom, pull, depth, ink: "black", core_ink: "black" });
    }
    let revived = [plan.traverse.is_some(), plan.intruder.is_some(), plan.flicker.is_some(), plan.passer.is_some()].iter().filter(|x| **x).count();
    if revived >= 3 {
        plan.counter = None;
    }
    plan.pens = pen_plan(rng, &plan, pens, mode, plan.traverse.is_some(), plan.intruder.is_some(),
                         if plan.traverse.is_some() { 0.3 } else { 0.4 }, if plan.intruder.is_some() { 0.6 } else { 1.6 });
    let pp = plan.pens.clone();
    let pal = &pp.palette;
    if let Some(ps) = plan.passer.as_mut() {
        let zone_ink = pp.own("container").or(pp.own("made")).unwrap_or(pal[0]);
        let cand: Vec<&'static str> = pal.iter().copied().filter(|c| *c != zone_ink && Some(*c) != pp.own("intruder")).collect();
        ps.ink = if cand.is_empty() { pp.own("made").unwrap_or(pal[0]) } else { cand[cand.len() - 1] };
        ps.core_ink = if zone_ink != ps.ink { zone_ink } else { "black" };
    }
    if let Some(it) = plan.intruder.as_mut() {
        if it.duet {
            let cand: Vec<&'static str> = pal.iter().copied().filter(|c| Some(*c) != pp.own("intruder")).collect();
            it.duet_ink = if !cand.is_empty() && pal.len() > 1 { cand[0] } else { "red" };
        }
    }
    plan
}

// ---------------------------------------------------------------------------
// steering
// ---------------------------------------------------------------------------

pub(crate) fn turns(points: &[Pt], zoom: f64) -> Vec<f64> {
    let p = resample(&points.iter().map(|q| (q.0 * zoom, q.1 * zoom)).collect::<Vec<_>>(), 0.5);
    if p.len() < 3 {
        return Vec::new();
    }
    let th = npmath::unwrap(&p.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect::<Vec<_>>());
    th.windows(2).map(|w| w[1] - w[0]).collect()
}

/// `np.convolve(x, np.ones(n) / n, "same")` (all taps the same value c), as numpy's
/// `_pyarray_correlate` computes it (measured, PORTING rule 55): the end windows are `DOUBLE_dot`
/// (Accelerate's `ddot`, whose grouping follows the POINTERS' alignment, so the kernel slice starts
/// where numpy's does: `n_left - i` into the kernel on the left), the full windows `small_correlate`
/// for kernels up to 11 taps (a fused left fold from 0), `ddot` past that.
fn convolve_const_same(x: &[f64], n2: usize, c: f64) -> Vec<f64> {
    let n1 = x.len();
    let k = vec![c; n2];
    let n_left = n2 / 2;
    let n_right = n2 - n_left - 1;
    let mut out = Vec::with_capacity(n1);
    let mut n = n2 - n_left;
    for i in 0..n_left {
        let off = n_left - i;
        out.push(accel::dot(&x[..n], &k[off..off + n]));
        n += 1;
    }
    let mut ip1 = 0;
    for _ in 0..(n1 - n2 + 1) {
        if n2 <= 11 {
            let mut sm = 0.0f64;
            for j in 0..n {
                sm = x[ip1 + j].mul_add(k[j], sm);
            }
            out.push(sm);
        } else {
            out.push(accel::dot(&x[ip1..ip1 + n], &k[..n]));
        }
        ip1 += 1;
    }
    for _ in 0..n_right {
        n -= 1;
        out.push(accel::dot(&x[ip1..ip1 + n], &k[..n]));
        ip1 += 1;
    }
    out
}

pub(crate) fn tokens(dth: &[f64]) -> Result<Vec<(usize, usize)>, String> {
    let (step, min_mm) = (0.5, 6.0);
    if dth.len() < 4 {
        return Ok(vec![(0, dth.len())]);
    }
    if dth.len() < 9 {
        // np.convolve swaps a kernel longer than the data: not ported (no traced line is this short)
        return Err("arch: a steered source shorter than its smoothing window is not ported".into());
    }
    let k = (pyfloat::round(2.0 / step)).max(1) as usize;
    let a = convolve_const_same(&dth.iter().map(|v| v.abs()).collect::<Vec<_>>(), 2 * k + 1, 1.0 / (2 * k + 1) as f64);
    let thr = npmath::quantile(&a, 0.3);
    let gap = pyfloat::round(min_mm / step) as usize;
    let mut cuts = vec![0usize];
    let mut last = 0usize;
    let n = dth.len();
    if n > 2 * gap {
        for i in gap..n - gap {
            if a[i] <= thr && i - last >= gap && a[i] <= a[i.saturating_sub(1)] && a[i] <= a[(i + 1).min(a.len() - 1)] {
                cuts.push(i);
                last = i;
            }
        }
    }
    cuts.push(n);
    Ok(cuts.windows(2).map(|w| (w[0], w[1])).collect())
}

fn wrap(a: f64) -> f64 {
    pyfloat::fmod(a + PI, 2.0 * PI) - PI
}

/// `steer(sources, pick, a, b, frame=, via=, pull=, ratio=)`: (points, source per point).
#[allow(clippy::too_many_arguments)]
pub(crate) fn steer(sources: &[(&[f64], Vec<(usize, usize)>)], pick: &mut dyn FnMut(Pt, usize) -> usize, a: Pt, b: Pt, frame: (f64, f64),
         via: Option<Pt>, pull: f64, ratio: f64) -> (Vec<Pt>, Vec<usize>) {
    let (step, wall, max_mm) = (0.5, 9.0, 4000.0);
    let (w, h) = frame;
    let mut goals: Vec<Pt> = via.into_iter().collect();
    goals.push(b);
    let mut chord_sum = 0.0;
    let mut prev = a;
    for (i, g) in goals.iter().enumerate() {
        let d = norm(sub(*g, prev));
        chord_sum = if i == 0 { d } else { chord_sum + d };
        prev = *g;
    }
    let chord = pyfloat::max(chord_sum, 1.0);
    let mut pos = a;
    let mut hd = (goals[0].1 - a.1).atan2(goals[0].0 - a.0);
    let mut cur = vec![0usize; sources.len()];
    let mut out = vec![pos];
    let mut who = Vec::new();
    let (mut walked, mut k) = (0.0, 0usize);
    while walked < max_mm {
        let name = pick(pos, k);
        let (dth, toks) = (&sources[name].0, &sources[name].1);
        let j = cur[name] % toks.len();
        cur[name] += 1;
        let (i0, i1) = toks[j];
        for i in i0..i1 {
            let mut to = sub(goals[0], pos);
            let mut dist = norm(to);
            if goals.len() > 1 && dist < 0.06 * chord {
                goals.remove(0);
                to = sub(goals[0], pos);
                dist = norm(to);
            }
            if goals.len() == 1 && dist < 3.0 {
                return (out, who);
            }
            // left = dist + sum(norm(q - p) for the goals after the first)
            let mut left: f64 = dist;
            let mut rest = 0.0;
            for (t, wv) in goals.windows(2).enumerate() {
                let d = norm(sub(wv[1], wv[0]));
                rest = if t == 0 { d } else { rest + d };
            }
            if goals.len() > 1 {
                left = dist + (0.0 + rest);
            } else {
                left += 0.0;
            }
            let behind = pyfloat::max(walked / (ratio * chord) - (1.0 - left / chord), 0.0);
            hd += dth[i] + pull * (1.0 + 6.0 * behind) * wrap(to.1.atan2(to.0) - hd) * step;
            let ahead = (pos.0 + 4.0 * step * pyfloat::cos(hd), pos.1 + 4.0 * step * pyfloat::sin(hd));
            if !(wall < ahead.0 && ahead.0 < w - wall && wall < ahead.1 && ahead.1 < h - wall) {
                let c = (w / 2.0 - pos.0, h / 2.0 - pos.1);
                hd += 0.3 * wrap(c.1.atan2(c.0) - hd);
            }
            pos = (pos.0 + step * pyfloat::cos(hd), pos.1 + step * pyfloat::sin(hd));
            out.push(pos);
            who.push(name);
            walked += step;
        }
        k += 1;
    }
    (out, who)
}

// ---------------------------------------------------------------------------
// the acts
// ---------------------------------------------------------------------------

/// One mark of the sheet with what the colour layer reads.
#[derive(Clone)]
struct AM {
    m: Mark,
    reg: &'static str,
    /// (register-ish, kind or number)
    obj: (&'static str, String),
}

fn part<'l>(ctx: &Ctx<'l>, index: usize, v: Value, modulators: Vec<Value>) -> Result<Part<'l>, String> {
    let v = v.as_object().unwrap().clone();
    let id = v["id"].as_str().unwrap().to_string();
    let spec = kit::module("voice", &id)?.validate(&v, &format!("ccolour part {index} (voice {id:?})"))?;
    let mut p = Map::new();
    p.insert("voice".into(), Value::Object(spec));
    p.insert("modulators".into(), Value::Array(modulators));
    Ok(Part { index, spec: p, seed: ctx.sheet_seed + index as i64, frame: ctx.frame, sheet_seed: ctx.sheet_seed, lib: ctx.lib })
}

pub(crate) fn validated(kind: &str, v: Value) -> Result<Value, String> {
    let v = v.as_object().unwrap().clone();
    let id = v["id"].as_str().unwrap().to_string();
    Ok(Value::Object(kit::module(kind, &id)?.validate(&v, &format!("{kind} {id:?}"))?))
}

/// `act_core(ctx, plan, pool)`: found_play over this sheet's found matter and made lines.
fn act_core(ctx: &Ctx, plan: &Plan, pool: &[Part]) -> Result<(Vec<AM>, Play), String> {
    let mut parts: Vec<Part> = Vec::new();
    for (k, f) in plan.found.iter().enumerate() {
        parts.push(part(ctx, 100 + k, Value::Object(f.voice.clone()), vec![])?);
    }
    for (i, m) in plan.made.iter().enumerate() {
        let base = pool.iter().find(|p| p.voice_spec().get("hand").and_then(Value::as_str) == Some(m.hand.as_str())).map(|p| p.voice_spec().clone());
        let mut v = base.unwrap_or_else(|| json!({"id": "hand", "hand": m.hand, "joins": "smooth"}).as_object().unwrap().clone());
        v.insert("length".into(), Value::from(m.length));
        parts.push(part(ctx, 200 + i, Value::Object(v), vec![])?);
    }
    let fb: Vec<f64> = plan.found.iter().flat_map(|f| f.bx).collect();
    let mb: Vec<f64> = plan.made.iter().flat_map(|m| m.bx).collect();
    let pl = &plan.play;
    let params = validated("arranger", json!({"id": "found_play", "found": plan.found.len(), "found_boxes": fb, "made_boxes": mb,
        "lines": plan.made.len(), "answers": pl.0, "answer_p": pl.1, "catches": pl.2, "ride": pl.3, "cover_after": pl.4,
        "cover_wh": pl.5, "bold_pen": pl.6, "hair_pen": pl.7, "found_pen": pl.8, "cover_edge": "drawn", "inset": 9.0}))?;
    let sub = Ctx { frame: ctx.frame, sheet_seed: ctx.sheet_seed, box_: ctx.box_, seed: ctx.seed, stage: ctx.stage.clone(),
                    module: "found_play".into(), lib: ctx.lib };
    let (marks, play) = kitplay::found_play(&sub, &parts, params.as_object().unwrap())?;
    let kind_of = |pi: usize| -> String {
        if (100..100 + plan.found.len()).contains(&pi) { plan.found[pi - 100].kind.clone() } else { "chart".into() }
    };
    let [x0, y0, w, h] = ctx.box_;
    let inner = rect_polygon(x0 + w / 2.0, y0 + h / 2.0, w, h, 0.0);
    let mut out = Vec::new();
    for m in marks {
        let role = m.meta.of_role;
        if role == Some("found") && !m.meta.text {
            for q in clip_rect(&m.points, &inner, 3.0)? {
                let mut mm = Mark::new(q);
                mm.part = m.part;
                mm.meta = m.meta.clone();
                out.push(AM { m: mm, reg: "found", obj: ("found", kind_of(m.part)) });
            }
            continue;
        }
        let (reg, obj) = match role {
            Some("found") => ("found", ("found", kind_of(m.part))),
            Some("edge") => ("found", ("found", "cover".to_string())),
            _ => ("made", ("made", m.meta.line.unwrap_or(0).to_string())),
        };
        out.push(AM { m, reg, obj });
    }
    Ok((out, play))
}

fn act_counter(ctx: &Ctx, plan: &Plan) -> Result<Vec<AM>, String> {
    let (kind, bx, hand) = plan.counter.clone().unwrap();
    let spec = match kind.as_str() {
        "mutual" => json!({"id": "mutual", "T": 110}),
        "accrue" => json!({"id": "accrue_walk", "hand": "river_belt", "length": 5.0}),
        "loops" => json!({"id": "river_loops"}),
        _ => json!({"id": "hand", "hand": hand, "length": 9.0, "joins": "chain"}),
    };
    let ms = part(ctx, 310, spec, vec![])?.voice(bx)?;
    let [x0, y0, w, h] = ctx.box_;
    let inner = rect_polygon(x0 + w / 2.0, y0 + h / 2.0, w, h, 0.0);
    let mut out = Vec::new();
    for m in ms {
        let pen = m.meta.pen.unwrap_or(0.3);
        for piece in clip_rect(&m.points, &inner, 3.0)? {
            let mut mm = Mark::new(piece);
            mm.meta.pen = Some(pen);
            mm.meta.of_role = Some("counter");
            out.push(AM { m: mm, reg: "counter", obj: ("counter", "0".into()) });
        }
    }
    Ok(out)
}

fn container_polygon(plan: &Plan) -> Vec<Pt> {
    let k = plan.container.as_ref().unwrap();
    rect_polygon(k.rect[0], k.rect[1], k.rect[2], k.rect[3], k.angle)
}

fn act_danced(ctx: &Ctx, plan: &Plan) -> Result<AM, String> {
    let t = plan.traverse.as_ref().unwrap();
    let [w, h] = ctx.frame;
    let big = [0.0, 0.0, w, h];
    let src = part(ctx, 300, json!({"id": "drift", "hands": t.hands, "joins": "chain", "length": 12.0}), vec![])?.voice(big)?;
    let dth = turns(&src[0].points, t.zoom);
    let toks = tokens(&dth)?;
    let (pts, _) = steer(&[(&dth, toks)], &mut |_, _| 0, t.a, t.b, (w, h), Some(t.via), t.pull, 2.4);
    let n = pts.len();
    let mut m = Mark::new(pts);
    m.ch.insert("r".into(), vec![0.0; n]);
    m.ch.insert("W".into(), vec![t.nib_w; n]);
    m.ch.insert("phi".into(), vec![pyfloat::radians(35.0); n]);
    m.ch.insert("M".into(), vec![t.mass_w; n]);
    m.meta.voices = Some(Arc::new(t.hands.clone()));
    let timing = validated("modulator", json!({"id": "timing", "tempo": "staccato", "amount": t.amount, "mass_width": t.mass_w,
                                               "pen": 0.3, "jitter_gain": 0.6}))?;
    let tp = part(ctx, 301, json!({"id": "hand", "hand": "matisse"}), vec![timing])?;
    let q = tp.modulate(vec![m], ctx.box_)?.remove(0);
    let mut out = Mark::new(q.points.clone());
    out.ch = q.ch.clone();
    out.meta.pen = Some(0.3);
    out.meta.of_role = Some("traverse");
    out.meta.draw = Some("nib");
    Ok(AM { m: out, reg: "traverse", obj: ("traverse", "0".into()) })
}

fn core_depth(plan: &Plan, pos: Pt) -> f64 {
    let k = plan.container.as_ref().unwrap();
    core_depth_rect(k.rect, k.angle, pos)
}

/// `_core_depth(plan, pos, "container")` of a container `rect` [cx, cy, w, h] at `angle` degrees.
pub(crate) fn core_depth_rect(rect: [f64; 4], angle: f64, pos: Pt) -> f64 {
    let [cx, cy, cw, ch] = rect;
    let a = pyfloat::radians(-angle);
    let (dx, dy) = (pos.0 - cx, pos.1 - cy);
    let (ca, sa) = (pyfloat::cos(a), pyfloat::sin(a));
    let (x, y) = (dx * ca - dy * sa, dx * sa + dy * ca);
    1.0 - pyfloat::max(x.abs() / (cw / 2.0), y.abs() / (ch / 2.0))
}

fn act_passer(ctx: &Ctx, plan: &Plan) -> Result<Mark, String> {
    let t = plan.passer.as_ref().unwrap();
    let [w, h] = ctx.frame;
    let big = [0.0, 0.0, w, h];
    let own_pts: Vec<Pt> = match t.from {
        "free3966" => {
            let g = ctx.use_hand("river_belt")?;
            let k = w / 285.0;
            super::kitaccrue::free_opening(&g, [0.0, 0.0, 285.0, 93.5])?.into_iter().map(|p| (p.0 * k, p.1 * k)).collect()
        }
        "belt" => part(ctx, 330, json!({"id": "belt", "hand": "river_belt", "length": 9.0, "gain": 1.0, "gain_end": 3.2}), vec![])?
            .voice(big)?.remove(0).points,
        _ => part(ctx, 330, json!({"id": "hand", "hand": "meander69", "length": 9.0, "joins": "smooth"}), vec![])?.voice(big)?.remove(0).points,
    };
    let core_pts = part(ctx, 331, json!({"id": "hand", "hand": t.core_hand, "length": 9.0, "joins": "smooth"}), vec![])?.voice(big)?.remove(0).points;
    let (d_own, d_core) = (turns(&own_pts, t.zoom), turns(&core_pts, t.zoom));
    let mut rng = ctx.rng(&[Tag::Str("passer")]);
    let depth = t.depth;
    let mut pick = |pos: Pt, _k: usize| -> usize {
        let x = npclip(core_depth(plan, pos) / depth, 0.0, 1.0);
        let p = x * x * (3.0 - 2.0 * x);
        if rng.random() < p { 1 } else { 0 }
    };
    let (to, tc) = (tokens(&d_own)?, tokens(&d_core)?);
    let (pts, who) = steer(&[(&d_own, to), (&d_core, tc)], &mut pick, t.a, t.b, (w, h), Some(t.via), t.pull, 1.8);
    let mut src: Vec<f64> = who.first().into_iter().chain(who.iter()).map(|&k| if k == 1 { 1.0 } else { 0.0 }).collect();
    src.truncate(pts.len());
    let mut m = Mark::new(pts);
    m.ch.insert("src_core".into(), src);
    m.meta.pen = Some(0.3);
    m.meta.of_role = Some("passer");
    m.meta.draw = Some("wire");
    Ok(m)
}

/// ccolour's `_settle(c, s, own, min_run)`.
pub(crate) fn settle(c: &[&'static str], s: &[f64], own: &'static str, min_run: f64) -> Vec<&'static str> {
    let n = c.len();
    let mut out = vec![own; n];
    let mut i = 0;
    while i < n {
        if c[i] == own {
            i += 1;
            continue;
        }
        let (p, mut j) = (c[i], i);
        while j + 1 < n && c[j + 1] == p {
            j += 1;
        }
        let end_s = pyfloat::max(s[j], s[i] + min_run);
        let mut k = j;
        while k + 1 < n && s[k + 1] <= end_s {
            k += 1;
        }
        for o in out[i..=k].iter_mut() {
            *o = p;
        }
        if s[k] - s[i] < min_run {
            let a = s.partition_point(|&x| x < s[k] - min_run);
            for o in out[a..i].iter_mut() {
                if *o == own {
                    *o = p;
                }
            }
        }
        i = k + 1;
    }
    // runs
    let mut runs: Vec<(usize, usize, &'static str)> = Vec::new();
    let mut a = 0;
    for t in 1..=n {
        if t == n || out[t] != out[t - 1] {
            runs.push((a, t - 1, out[a]));
            a = t;
        }
    }
    for k in 1..runs.len().saturating_sub(1) {
        let (a, b, p) = runs[k];
        if p == own && runs[k - 1].2 == runs[k + 1].2 && s[b] - s[a] < min_run {
            for o in out[a..=b].iter_mut() {
                *o = runs[k - 1].2;
            }
        }
    }
    out
}

fn slice_mark(m: &Mark, a: usize, e: usize) -> Mark {
    let mut q = Mark::new(m.points[a..e].to_vec());
    q.ch = m.ch.iter().map(|(k, v)| (k.clone(), v[a..e.min(v.len())].to_vec())).collect();
    q.meta = m.meta.clone();
    q.part = m.part;
    q.prosody = m.prosody.clone();
    q
}

/// ccolour's `_runs(mask)`: (first, last) of each true run.
fn runs_incl(mask: &[bool]) -> Vec<(usize, usize)> {
    let mut out = Vec::new();
    let mut st: Option<usize> = None;
    for (i, &m) in mask.iter().enumerate() {
        match (m, st) {
            (true, None) => st = Some(i),
            (false, Some(s)) => {
                out.push((s, i - 1));
                st = None;
            }
            _ => {}
        }
    }
    if let Some(s) = st {
        out.push((s, mask.len() - 1));
    }
    out
}

struct Obj {
    key: (&'static str, String),
    reg: &'static str,
    marks: Vec<AM>,
    pts: Vec<Pt>,
    codes: Vec<i64>,
    s: Vec<f64>,
    bounds: Vec<usize>,
}

/// ccolour's `colour(rng, plan, marks, play)`: every mark split into pen runs.
fn colour(rng: &mut Rng, plan: &Plan, marks: Vec<AM>, play: &Play) -> Result<Vec<Mark>, String> {
    let pp = &plan.pens;
    let mut objs: Vec<Obj> = Vec::new();
    for am in marks {
        match objs.iter_mut().find(|o| o.key == am.obj) {
            Some(o) => o.marks.push(am),
            None => objs.push(Obj { key: am.obj.clone(), reg: am.reg, marks: vec![am], pts: vec![], codes: vec![], s: vec![], bounds: vec![] }),
        }
    }
    for o in objs.iter_mut() {
        let mut off = 0.0;
        let mut b = 0;
        o.bounds.push(0);
        for am in &o.marks {
            o.pts.extend_from_slice(&am.m.points);
            match am.m.ch.get("neg") {
                Some(v) => o.codes.extend(v.iter().map(|&x| x as i64)),
                None => o.codes.extend(std::iter::repeat_n(0, am.m.points.len())),
            }
            let a = arclen(&am.m.points);
            o.s.extend(a.iter().map(|v| v + off));
            off += a[a.len() - 1];
            b += am.m.points.len();
            o.bounds.push(b);
        }
    }
    let own_pen = |o: &Obj| -> &'static str {
        if o.reg == "made" {
            let lp = &pp.line_pens;
            return lp[o.key.1.parse::<usize>().unwrap() % lp.len()];
        }
        pp.own(o.reg).unwrap_or(pp.palette[0])
    };
    let pen_of: Vec<&'static str> = objs.iter().map(own_pen).collect();
    let lend_of = |oi: usize| -> &'static str {
        let o = &objs[oi];
        let key = if o.reg == "found" { format!("found:{}", o.key.1) } else if o.reg == "made" { format!("line:{}", o.key.1) } else { o.reg.to_string() };
        pp.lend(&key).unwrap_or(pen_of[oi])
    };
    let line_lend = |j: usize| -> &'static str {
        pp.lend(&format!("line:{j}")).unwrap_or(pp.line_pens[j % pp.line_pens.len()])
    };
    let mut col: Vec<Vec<&'static str>> = objs.iter().enumerate().map(|(i, o)| vec![pen_of[i]; o.pts.len()]).collect();
    if pp.n > 1 {
        let allp: Vec<Pt> = objs.iter().flat_map(|o| o.pts.iter().copied()).collect();
        let owner: Vec<usize> = objs.iter().enumerate().flat_map(|(i, o)| std::iter::repeat_n(i, o.pts.len())).collect();
        let tree = KdOrder::new(allp.clone());
        let mut found_pen: Vec<(String, &'static str)> = Vec::new();
        for (oi, o) in objs.iter().enumerate() {
            if o.reg == "found" {
                let v = lend_of(oi);
                match found_pen.iter_mut().find(|(k, _)| *k == o.key.1) {
                    Some(e) => e.1 = v,
                    None => found_pen.push((o.key.1.clone(), v)),
                }
            }
        }
        let any_found = found_pen.first().map(|e| e.1).unwrap_or(pp.palette[0]);
        let fpen = |k: &str| found_pen.iter().find(|(q, _)| q == k).map(|e| e.1).unwrap_or(any_found);
        let mut hand_inf: Vec<(usize, Vec<usize>)> = Vec::new();
        for inf in &play.infections {
            if let Some(rest) = inf.caught.strip_prefix("line") {
                let v: usize = rest.parse().unwrap();
                match hand_inf.iter_mut().find(|(l, _)| *l == inf.line) {
                    Some(e) => e.1.push(v),
                    None => hand_inf.push((inf.line, vec![v])),
                }
            }
        }
        let answer_of = |li: usize| -> Option<usize> { play.answers.iter().rev().find(|(l, _)| *l == li).map(|(_, t)| *t) };
        let nearest_other = |oi: usize, idx: usize, r: f64, register: Option<&str>| -> Option<usize> {
            for j in tree.ball(objs[oi].pts[idx], r) {
                let k = owner[j];
                if k != oi && register.is_none_or(|rg| objs[k].reg == rg) {
                    return Some(k);
                }
            }
            None
        };
        // (obj, a, b, pen, kind)
        let mut cands: Vec<(usize, usize, usize, &'static str, &'static str)> = Vec::new();
        let on = &pp.events;
        let has = |e: &str| on.contains(&e);
        let contp = plan.container.as_ref().map(|_| container_polygon(plan));
        for (oi, o) in objs.iter().enumerate() {
            let mine = pen_of[oi];
            if o.reg == "made" {
                let li: usize = o.key.1.parse().unwrap();
                let mut hand_seen = 0;
                for code in [1i64, 5, 6, 7, 8, 9, 10] {
                    let mask: Vec<bool> = o.codes.iter().map(|&c| c == code).collect();
                    for (a, b) in runs_incl(&mask) {
                        if b - a < 2 {
                            continue;
                        }
                        let mut ev: Option<(&'static str, &'static str)> = None;
                        if matches!(code, 6 | 7 | 8) && has("carry") {
                            ev = Some(("carry", fpen(if code == 6 { "river" } else { "chart" })));
                        } else if code == 9 && has("carry") {
                            let src = hand_inf.iter().find(|(l, _)| *l == li).map(|e| e.1.clone()).unwrap_or_default();
                            let j = if hand_seen < src.len() { src[hand_seen] } else { li.saturating_sub(1) };
                            hand_seen += 1;
                            ev = Some(("carry", line_lend(j)));
                        } else if code == 5 && has("carry") {
                            let nb = nearest_other(oi, a, 8.0, Some("found"));
                            ev = Some(("carry", match nb { Some(k) => lend_of(k), None => any_found }));
                        } else if code == 1 && has("ride") {
                            if let Some(k) = nearest_other(oi, (a + b) / 2, 2.5, None) {
                                ev = Some(("ride", lend_of(k)));
                            }
                        } else if code == 10 && has("answer") {
                            if let Some(j) = answer_of(li) {
                                ev = Some(("answer", line_lend(j)));
                            }
                        }
                        if let Some((kind, lender)) = ev {
                            if lender != mine {
                                cands.push((oi, a, b, lender, kind));
                            }
                        }
                    }
                }
                if has("reverse") {
                    let mask: Vec<bool> = o.codes.iter().map(|&c| c == 1).collect();
                    for (a, b) in runs_incl(&mask) {
                        let Some(nb) = nearest_other(oi, (a + b) / 2, 2.5, Some("found")) else { continue };
                        let back = lend_of(oi);
                        if pen_of[nb] == back {
                            continue;
                        }
                        let seg = &o.pts[a..=b];
                        let close: Vec<bool> = objs[nb].pts.iter().map(|&q| {
                            let mut best = f64::INFINITY;
                            for z in seg {
                                let (dx, dy) = (z.0 - q.0, z.1 - q.1);
                                let d = dy.mul_add(dy, dx * dx);
                                if d < best {
                                    best = d;
                                }
                            }
                            best.sqrt() < 2.0
                        }).collect();
                        for (ra, rb) in runs_incl(&close) {
                            if objs[nb].s[rb] - objs[nb].s[ra] > 4.0 {
                                cands.push((nb, ra, rb, back, "reverse"));
                            }
                        }
                    }
                }
            }
            if has("contact") && (o.reg == "traverse" || o.reg == "counter") {
                let others: Vec<usize> = (0..allp.len()).filter(|&t| owner[t] != oi).collect();
                if !others.is_empty() {
                    let mut last = -1e9;
                    for i in (0..o.pts.len()).step_by(4) {
                        let q = o.pts[i];
                        let (mut bj, mut bd) = (0usize, f64::INFINITY);
                        for (t, &oj) in others.iter().enumerate() {
                            let (dx, dy) = (allp[oj].0 - q.0, allp[oj].1 - q.1);
                            let d = dy.mul_add(dy, dx * dx);
                            if d < bd {
                                bd = d;
                                bj = t;
                            }
                        }
                        if bd.sqrt() >= 0.6 {
                            continue;
                        }
                        if o.s[i] - last < 40.0 {
                            continue;
                        }
                        let nb = owner[others[bj]];
                        if lend_of(nb) != mine && objs[nb].reg != o.reg {
                            cands.push((oi, i, i, lend_of(nb), "contact"));
                            last = o.s[i];
                        }
                    }
                }
            }
            if has("spill") && plan.container.is_some() && matches!(o.reg, "made" | "traverse" | "counter") {
                let refused = o.reg == "made" && o.key.1.parse::<i64>().ok() == Some(plan.container.as_ref().unwrap().refuse);
                if !refused {
                    let mut pg = Geom::polygon(contp.as_ref().unwrap())?;
                    pg.prepare();
                    let inside: Vec<bool> = o.pts.iter().map(|&(x, y)| pg.contains(&Geom::point(x, y))).collect::<Result<_, _>>()?;
                    let kp = pp.own("container").unwrap_or(pp.palette[pp.palette.len() - 1]);
                    for (a, b) in runs_incl(&inside) {
                        let l = o.s[b] - o.s[a];
                        if 6.0 < l && l < 0.6 * o.s[o.s.len() - 1] && kp != mine {
                            cands.push((oi, a, b, kp, "spill"));
                        }
                    }
                }
            }
        }
        let mut order: Vec<usize> = (0..cands.len()).collect();
        order.sort_by(|&x, &y| (cands[x].0, cands[x].1, cands[x].4).cmp(&(cands[y].0, cands[y].1, cands[y].4)));
        let w: Vec<f64> = order.iter().map(|&i| {
            let (o, a, b, _, kind) = cands[i];
            let l = pyfloat::max(objs[o].s[b] - objs[o].s[a], 4.0);
            pyfloat::pow(l, 0.5) * if kind == "spill" || kind == "carry" { 2.0 } else { 1.0 }
        }).collect();
        let mut chosen: Vec<(usize, usize, usize, &'static str, &'static str)> = Vec::new();
        let mut per: Vec<(usize, usize)> = Vec::new();
        if !order.is_empty() {
            let k = order.len().min(pp.budget * 3);
            let ws = npmath::sum(&w);
            let p: Vec<f64> = w.iter().map(|v| v / ws).collect();
            for q in rng.choice_noreplace_p(&p, k)? {
                let c = cands[order[q]];
                let pc = per.iter().find(|(o, _)| *o == c.0).map(|e| e.1).unwrap_or(0);
                if pc >= pp.per_line || chosen.len() >= pp.budget {
                    continue;
                }
                match per.iter_mut().find(|(o, _)| *o == c.0) {
                    Some(e) => e.1 += 1,
                    None => per.push((c.0, 1)),
                }
                chosen.push(c);
            }
        }
        chosen.sort_by(|x, y| (x.0, x.1).cmp(&(y.0, y.1)));
        for (oi, a, b, pen, kind) in chosen {
            let o = &objs[oi];
            let mut b = b;
            let r = rng.random();
            if kind == "contact" || kind == "spill" || r < pp.p_lie {
                let extra = npclip((rng.normal(pp.lie_mm.ln(), 0.5)).exp(), 8.0, 400.0);
                b = o.s.partition_point(|&x| x < o.s[b] + extra);
            }
            if rng.random() < pp.p_end && kind != "reverse" {
                b = o.pts.len() - 1;
            }
            let b = b.min(o.pts.len() - 1);
            for v in col[oi][a..=b].iter_mut() {
                *v = pen;
            }
        }
        for (oi, o) in objs.iter().enumerate() {
            col[oi] = settle(&col[oi], &o.s, pen_of[oi], pp.min_run);
        }
    }
    // _split
    let mut out = Vec::new();
    for (oi, o) in objs.iter().enumerate() {
        let c = &col[oi];
        for (mi, am) in o.marks.iter().enumerate() {
            let (a0, b0) = (o.bounds[mi], o.bounds[mi + 1]);
            let cm = &c[a0..b0];
            let mut pen = am.m.meta.pen.unwrap_or(pp.weight(o.reg).unwrap_or(0.4));
            if let Some(wv) = pp.weight(o.reg) {
                if o.reg != "found" && o.reg != "counter" {
                    pen = wv;
                }
            }
            let mut cut = vec![0usize];
            for t in 1..cm.len() {
                if cm[t] != cm[t - 1] {
                    cut.push(t);
                }
            }
            cut.push(cm.len());
            for wv in cut.windows(2) {
                let (a, b) = (wv[0], wv[1]);
                let e = (b + 1).min(am.m.points.len());
                if e < a + 2 {
                    continue;
                }
                let mut q = slice_mark(&am.m, a, e);
                q.meta.ink = Some(cm[a]);
                q.meta.pen = Some(pen);
                q.meta.register = Some(o.reg);
                q.meta.obj = Some((o.key.0, o.key.1.clone()));
                q.part = 0;
                out.push(q);
            }
        }
    }
    Ok(out)
}

fn colour_passer(plan: &Plan, m: &Mark, min_run: f64) -> Vec<Mark> {
    let t = plan.passer.as_ref().unwrap();
    let s = arclen(&m.points);
    let raw: Vec<&'static str> = m.ch["src_core"].iter().map(|&v| if v > 0.5 { t.core_ink } else { t.ink }).collect();
    let col = settle(&raw, &s, t.ink, min_run);
    let mut cut = vec![0usize];
    for k in 1..col.len() {
        if col[k] != col[k - 1] {
            cut.push(k);
        }
    }
    cut.push(col.len());
    let mut out = Vec::new();
    for wv in cut.windows(2) {
        let (a, b) = (wv[0], wv[1]);
        let e = (b + 1).min(m.points.len());
        if e < a + 2 {
            continue;
        }
        let mut q = Mark::new(m.points[a..e].to_vec());
        q.meta = m.meta.clone();
        q.meta.ink = Some(col[a]);
        q.meta.pen = Some(0.3);
        q.meta.register = Some("passer");
        q.meta.obj = Some(("passer", "0".into()));
        out.push(q);
    }
    out
}

/// The limb figures: `revisit_glyph`'s excursions, each from its stop point, with its regime r.
fn figures(ctx: &Ctx, plan: &Plan) -> Result<Vec<(Vec<Pt>, Vec<f64>)>, String> {
    let f = plan.flicker.as_ref().unwrap();
    let spec = json!({"id": "revisit_glyph", "trail": f.trail, "host": f.host, "seconds": 60.0, "still": 0.2, "min_hold_s": 0.25,
                      "max_glyphs": 20, "spread": 1.0});
    let bx = [0.0, 0.0, 200.0, 200.0];
    let ms = part(ctx, 340, spec, vec![])?.voice(bx)?;
    figures_of(&ms.iter().collect::<Vec<_>>())
}

/// arch's `_figures(marks)`: revisit_glyph's excursions cut from the host trail, normalised, best first.
pub(crate) fn figures_of(ms: &[&Mark]) -> Result<Vec<(Vec<Pt>, Vec<f64>)>, String> {
    let mut out: Vec<(f64, Vec<Pt>, Vec<f64>)> = Vec::new();
    for m in ms {
        let g: Vec<i64> = m.chan("glyph").iter().map(|&v| v as i64).collect();
        let r = m.chan("r");
        let mut ks: Vec<i64> = g.iter().copied().filter(|&k| k != 0).collect();
        ks.sort_unstable();
        ks.dedup();
        for k in ks {
            let idx: Vec<usize> = (0..g.len()).filter(|&i| g[i] == k).collect();
            let i0 = idx[0].saturating_sub(1);
            let i1 = (idx[idx.len() - 1] + 1).min(g.len() - 1);
            let p = &m.points[i0..=i1];
            if p.len() < 6 {
                continue;
            }
            let p: Vec<Pt> = p.iter().map(|q| sub(*q, p[0])).collect();
            let (lo, hi) = bounds_of(&p);
            let ext = npmath::hypot(hi.0 - lo.0, hi.1 - lo.1);
            if ext < 1e-6 {
                continue;
            }
            let mm = mean0(&p);
            let q: Vec<Pt> = p.iter().map(|z| sub(*z, mm)).collect();
            let ev = accel::eigvalsh2(accel::cov2(&q))?;
            let ev: Vec<f64> = ev.iter().map(|&v| (if v >= 0.0 || v.is_nan() { v } else { 0.0 }).sqrt()).collect();
            let th = npmath::unwrap(&p.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect::<Vec<_>>());
            let turn = npmath::sum(&th.windows(2).map(|w| (w[1] - w[0]).abs()).collect::<Vec<_>>()) / (2.0 * PI);
            let score = ev[0] / pyfloat::max(ev[1], 1e-9) * pyfloat::min(turn, 3.0);
            out.push((score, p.iter().map(|z| (z.0 / ext, z.1 / ext)).collect(), r[i0..=i1].to_vec()));
        }
    }
    out.sort_by(|a, b| (-a.0).partial_cmp(&-b.0).unwrap_or(std::cmp::Ordering::Equal));
    Ok(out.into_iter().take(6).filter(|x| x.0 > 0.25).map(|x| (x.1, x.2)).collect())
}

fn act_flicker(ctx: &Ctx, plan: &Plan, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    let f = plan.flicker.as_ref().unwrap();
    let figs = figures(ctx, plan)?;
    if figs.is_empty() {
        return Ok(marks);
    }
    let mut rng = ctx.rng(&[Tag::Str("flicker")]);
    let [w, h] = ctx.frame;
    let mut allp: Vec<Pt> = Vec::new();
    let mut owner: Vec<usize> = Vec::new();
    for (i, m) in marks.iter().enumerate() {
        let q = resample(&m.points, 1.5);
        owner.extend(std::iter::repeat_n(i, q.len()));
        allp.extend(q);
    }
    let size_hi = f.size[1];
    let mut spots: Vec<(f64, usize, usize)> = Vec::new();
    let ar = super::kitpros::arange(0.15, 0.86, 0.05);
    for (i, m) in marks.iter().enumerate() {
        let reg = m.meta.register;
        let ok = reg == Some("made") || (f.on_traverse && reg == Some("traverse"));
        if !ok || m.meta.draw == Some("swell") || m.points.len() < 8 {
            continue;
        }
        let s = arclen(&m.points);
        let sl = s[s.len() - 1];
        if sl < 25.0 {
            continue;
        }
        for &fr in &ar {
            let x = fr * sl;
            let j = (s.partition_point(|&v| v < x)).clamp(1, m.points.len() - 2);
            let c = m.points[j];
            if !(size_hi + 3.0 < c.0 && c.0 < w - size_hi - 3.0 && size_hi + 3.0 < c.1 && c.1 < h - size_hi - 3.0) {
                continue;
            }
            let qc = (c.0 + 0.0, c.1 + -0.5 * size_hi);
            let rr = 0.9 * size_hi;
            let r2 = rr * rr;
            let mut any = false;
            let mut crowd = 0usize;
            for (t, z) in allp.iter().enumerate() {
                let (dx, dy) = (z.0 - qc.0, z.1 - qc.1);
                if dy.mul_add(dy, dx * dx) <= r2 {
                    any = true;
                    if owner[t] != i {
                        crowd += 1;
                    }
                }
            }
            let crowd = if any { crowd as f64 } else { 0.0 };
            spots.push((crowd + rng.random() * 0.5, i, j));
        }
    }
    if spots.is_empty() {
        return Ok(marks);
    }
    spots.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap().then(a.1.cmp(&b.1)).then(a.2.cmp(&b.2)));
    let mut chosen: Vec<(usize, usize)> = Vec::new();
    let mut used: Vec<Pt> = Vec::new();
    for &(_, i, j) in &spots {
        let c = marks[i].points[j];
        if used.iter().any(|&uu| norm(sub(c, uu)) < 3.0 * size_hi) || chosen.iter().any(|(ci, _)| *ci == i) {
            continue;
        }
        chosen.push((i, j));
        used.push(c);
        if chosen.len() >= f.n {
            break;
        }
    }
    let order = rng.permutation(figs.len());
    let mut out = Vec::new();
    for (i, m) in marks.into_iter().enumerate() {
        let Some(k) = chosen.iter().position(|(ci, _)| *ci == i) else {
            out.push(m);
            continue;
        };
        let (p, r) = &figs[order[k % figs.len()]];
        let at = chosen[k].1;
        let stop = m.points[at];
        let size = u(&mut rng, f.size[0], f.size[1]);
        let q: Vec<Pt> = p.iter().map(|z| (z.0 * size + stop.0, z.1 * size + stop.1)).collect();
        let head = slice_mark(&m, 0, at + 1);
        let tail = slice_mark(&m, at, m.points.len());
        let n = q.len();
        let mut fig = Mark::new(q);
        fig.ch.insert("r".into(), r.iter().map(|&v| npclip(v, 0.0, 1.4)).collect());
        fig.ch.insert("W".into(), vec![f.nib_mm; n]);
        fig.ch.insert("M".into(), vec![f.nib_mm * 1.6; n]);
        fig.ch.insert("phi".into(), vec![pyfloat::radians(40.0); n]);
        fig.meta.register = Some("flicker");
        fig.meta.of_role = Some("flicker");
        fig.meta.ink = Some(m.meta.ink.unwrap_or("black"));
        fig.meta.pen = Some(0.3);
        fig.meta.draw = Some("nib");
        fig.meta.nib_style = Some("c+e");
        out.push(head);
        out.push(fig);
        out.push(tail);
    }
    Ok(out)
}

fn act_swell(ctx: &Ctx, plan: &Plan) -> Result<Vec<Mark>, String> {
    let t = plan.intruder.as_ref().unwrap();
    let bx = t.bx;
    let gap = r1(t.size * 3.0);
    let pros = validated("modulator", json!({"id": "prosody", "density": 0.4, "gap": gap, "span": r1(t.size * 0.4), "primary": 0.5,
                                             "W": 2.5, "M": 7.0}))?;
    let mut voices: Vec<(usize, String, Option<&'static str>)> = vec![(320, t.hand.clone(), None)];
    if t.duet {
        voices.push((321, if t.hand != "shikasta" { "shikasta".into() } else { "meander69".into() }, Some(t.duet_ink)));
    }
    let swell = Arc::new(json!({"profile": t.profile, "size": t.size, "tail": t.tail, "pen": 0.6, "k_head": 0.8, "tail_w": 2.0})
        .as_object().unwrap().clone());
    let mut placed: Vec<Vec<Mark>> = Vec::new();
    let mut out = Vec::new();
    for (idx, hand, ink) in voices {
        let p = part(ctx, idx, json!({"id": "hand", "hand": hand, "length": t.length, "joins": "smooth"}), vec![pros.clone()])?;
        let mut ms = p.run(bx)?;
        if let Some(lead) = placed.first() {
            let heard: Vec<super::kitpros::Heard> = lead.iter().map(super::kitpros::Heard::of).collect();
            let a = super::kitpros::Answer { listen_by: "space".into(), radius: t.size * 1.6, answer: 0.8, delay: 0.05, window: 0.012 };
            ms = ms.into_iter().map(|m| super::kitpros::answer_mark(m, &heard, &a)).collect();
        }
        placed.push(ms.clone());
        for m in ms {
            let mut q = Mark::new(m.points.clone());
            q.ch = m.ch.clone();
            q.prosody = m.prosody.clone();
            q.meta.register = Some("intruder");
            q.meta.obj = Some(("intruder", (placed.len() - 1).to_string()));
            q.meta.of_role = Some("intruder");
            q.meta.pen = Some(0.6);
            q.meta.draw = Some("swell");
            q.meta.voice_ink = ink;
            q.meta.swell = Some(swell.clone());
            out.push(q);
        }
    }
    Ok(out)
}

/// The arranger `arch`.
pub fn arch(ctx: &Ctx, parts: &[Part], a: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let [w, h] = ctx.frame;
    let fam: Vec<String> = a["families"].as_str().unwrap().split(',').map(|f| f.trim().to_string()).filter(|f| !f.is_empty()).collect();
    let mut bad: Vec<&String> = fam.iter().filter(|f| !FAMILIES.contains(&f.as_str())).collect();
    bad.sort();
    bad.dedup();
    if !bad.is_empty() {
        return Err(format!("arch: unknown famil(ies) {bad:?}; choose from {FAMILIES:?}"));
    }
    let allowed: Vec<String> = a["acts"].as_str().unwrap().split(',').map(|f| f.trim().to_string()).filter(|f| !f.is_empty()).collect();
    let hands: Vec<String> = parts.iter().filter_map(|p| p.voice_spec().get("hand").and_then(Value::as_str)).filter(|s| !s.is_empty())
        .map(str::to_string).collect();
    let mut rng = ctx.rng(&[Tag::Str("decide")]);
    let mut plan = plan_arch(&mut rng, w, h, a["density"].as_f64().unwrap(), &fam, a["pens"].as_i64().unwrap(), a["mode"].as_str().unwrap(),
                             a["duet"].as_f64().unwrap(), &hands);
    if !allowed.iter().any(|x| x == "container") && plan.passer.is_none() {
        plan.container = None;
    }
    if !allowed.iter().any(|x| x == "counter") {
        plan.counter = None;
    }
    let (mut marks, play) = act_core(ctx, &plan, parts)?;
    if plan.container.is_some() {
        let mut m = Mark::new(container_polygon(&plan));
        m.meta.of_role = Some("container");
        m.meta.pen = Some(0.3);
        marks.push(AM { m, reg: "container", obj: ("container", "0".into()) });
    }
    if plan.counter.is_some() {
        marks.extend(act_counter(ctx, &plan)?);
    }
    // late: traverse, passer (maybe reversed: no effect on what is drawn, only the score's order)
    let traverse = if plan.traverse.is_some() { Some(act_danced(ctx, &plan)?) } else { None };
    let passer = if plan.passer.is_some() { Some(act_passer(ctx, &plan)?) } else { None };
    if traverse.is_some() && passer.is_some() {
        let _ = ctx.rng(&[Tag::Str("order")]).random();
    }
    if let Some(t) = traverse {
        marks.push(t);
    }
    let mut out = colour(&mut ctx.rng(&[Tag::Str("colour")]), &plan, marks, &play)?;
    if let Some(pm) = &passer {
        out.extend(colour_passer(&plan, pm, plan.pens.min_run));
    }
    for m in out.iter_mut() {
        if m.meta.draw.is_none() {
            m.meta.draw = Some("wire");
        }
    }
    if plan.flicker.is_some() {
        out = act_flicker(ctx, &plan, out)?;
    }
    if plan.intruder.is_some() {
        let own = plan.pens.own("intruder").unwrap_or(plan.pens.palette[0]);
        for mut m in act_swell(ctx, &plan)? {
            m.meta.ink = Some(m.meta.voice_ink.unwrap_or(own));
            m.part = 0;
            out.push(m);
        }
    }
    let (lo, hi) = ((1.0, 1.0), (w - 1.0, h - 1.0));
    for m in out.iter_mut() {
        let (a, b) = bounds_of(&m.points);
        if !(a.0 >= lo.0 && a.1 >= lo.1 && b.0 <= hi.0 && b.1 <= hi.1) {
            for p in m.points.iter_mut() {
                *p = (npclip(p.0, lo.0, hi.0), npclip(p.1, lo.1, hi.1));
            }
        }
        m.part = 0;
    }
    Ok(out)
}

/// The renderer `arch_ink`: wire / nib / swell per mark, in its pen colour.
pub fn arch_ink(ctx: &Ctx, r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    let pen0 = r["pen"].as_f64().unwrap();
    let nib_style = r["nib_style"].as_str().unwrap();
    let outside = r["swell_line"].as_str() == Some("outside");
    let mut out = Vec::new();
    for m in marks {
        if m.points.len() < 2 {
            continue;
        }
        let colour = m.meta.ink.unwrap_or("black");
        let p = m.meta.pen.unwrap_or(pen0);
        let inks = match m.meta.draw.unwrap_or("wire") {
            "nib" => {
                let spec = validated("renderer", json!({"id": "nib", "style": m.meta.nib_style.unwrap_or(nib_style), "pen": p}))?;
                super::kitnib::nib(spec.as_object().unwrap(), &[m])?
            }
            "swell" => {
                let mut v = json!({"id": "swell"}).as_object().unwrap().clone();
                if let Some(sw) = &m.meta.swell {
                    for (k, x) in sw.iter() {
                        v.insert(k.clone(), x.clone());
                    }
                }
                if outside {
                    v.insert("line".into(), "outside".into());
                }
                let spec = validated("renderer", Value::Object(v))?;
                super::kitswell::swell(ctx, spec.as_object().unwrap(), &[m])?
            }
            _ => vec![Ink { points: m.points.clone(), closed: false, filled: false, pen: p, part: 0, role: None, name: None }],
        };
        out.extend(inks.into_iter().map(|k| Ink { name: Some(st(colour)), role: None, ..k }));
    }
    Ok(out)
}
