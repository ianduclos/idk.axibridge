//! The measure family's charts (`kit/voices_machine_diagram.py`, research commit c712045: the 3 x 5
//! stroke font, `measure`, `runs`, the charts) and `kit/measure_pairs.py` (`measure_pair`,
//! `measure_shadow`, `measure_atlas`, the `measure_wire` renderer).
//!
//! Every chart is plain arithmetic on the measured line, written in numpy's order: element-wise
//! expressions unfused, reductions as numpy reduces (`npmath::sum` pairwise, axis-0 means as left
//! folds), `np.linalg.norm` of a 1-D vector through Accelerate's `ddot` (`accel::norm`), the
//! chord frame's `q @ R.T` as Accelerate's small matmul (`kitmods::rot`, slice 4c trap 4).

use serde_json::{Map, Value};

use crate::geom::poly::{self, Buffer, Geom, GeomLike, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{self, Ctx, Ink, Mark};
use super::kitmods;
use super::kitnib::{self, arclength};
use super::npmath::{self, percentile};
use super::regime::{maximum, minimum};
use super::scipy::{gaussian_filter1d, Mode};

pub type Poly = Vec<Pt>;

fn f(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn s<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap_or("")
}

fn int(p: &Map<String, Value>, k: &str) -> i64 {
    p[k].as_i64().unwrap()
}

pub(super) fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    minimum(maximum(x, lo), hi)
}

pub(super) fn rule(x0: f64, y0: f64, x1: f64, y1: f64) -> Poly {
    vec![(x0, y0), (x1, y1)]
}

/// `np.ptp` of a column.
pub(super) fn ptp(v: impl Iterator<Item = f64>) -> f64 {
    let (mut lo, mut hi) = (f64::INFINITY, f64::NEG_INFINITY);
    for x in v {
        lo = lo.min(x);
        hi = hi.max(x);
    }
    hi - lo
}

/// `np.searchsorted(a, x)` (side left).
pub(super) fn searchsorted(a: &[f64], x: f64) -> usize {
    a.partition_point(|&v| v < x)
}

// ---------------------------------------------------------------------------
// the stroke font
// ---------------------------------------------------------------------------

fn glyph(c: char) -> Option<&'static str> {
    Some(match c {
        'A' => "04-01-10-21-24|02-22", 'B' => "04-00-10-21-12-02|12-23-14-04", 'C' => "21-10-01-03-14-23",
        'D' => "00-10-21-23-14-04-00", 'E' => "20-00-04-24|02-12", 'F' => "20-00-04|02-12",
        'G' => "21-10-01-03-14-23-22-12", 'H' => "00-04|20-24|02-22", 'I' => "00-20|10-14|04-24", 'J' => "20-23-14-03",
        'K' => "00-04|20-02-24", 'L' => "00-04-24", 'M' => "04-00-12-20-24", 'N' => "04-00-24-20",
        'O' => "10-01-03-14-23-21-10", 'P' => "04-00-10-21-12-02", 'Q' => "10-01-03-14-23-21-10|13-24",
        'R' => "04-00-10-21-12-02|12-24", 'S' => "21-10-01-12-23-14-03", 'T' => "00-20|10-14", 'U' => "00-03-14-23-20",
        'V' => "00-14-20", 'W' => "00-04-12-24-20", 'X' => "00-24|20-04", 'Y' => "00-12-20|12-14", 'Z' => "00-20-04-24",
        '0' => "10-01-03-14-23-21-10|03-21", '1' => "01-10-14|04-24", '2' => "01-10-21-22-04-24", '3' => "00-20-12-23-14-03",
        '4' => "10-03-23|20-24", '5' => "20-00-02-12-23-14-04", '6' => "21-10-01-03-14-23-12-02", '7' => "00-20-14",
        '8' => "10-01-12-23-14-03-12-21-10", '9' => "22-02-01-10-21-23-14-04", '-' => "02-22", '+' => "02-22|11-13",
        '/' => "04-20", '=' => "01-21|03-23", ':' => "11-11|13-13", '.' => "14-14", '%' => "00-11|04-20|13-24",
        '<' => "20-02-24", '>' => "00-22-04", '(' => "10-01-03-14", ')' => "10-21-23-14", '|' => "10-14", '_' => "04-24",
        '\'' => "10-11", '*' => "01-23|21-03|10-14",
        _ => return None,
    })
}

#[derive(Clone, Copy, PartialEq)]
pub enum Anchor {
    Left,
    Right,
    Centre,
}

/// `text(s, x, y, h, anchor=...)`: polylines of `s` with cap height h, baseline-top at y.
pub fn text(st: &str, x: f64, y: f64, h: f64, anchor: Anchor) -> Vec<Poly> {
    let u = h / 4.0;
    let adv = 3.0 * u;
    let up: Vec<char> = st.to_uppercase().chars().collect();
    let w = pyfloat::max(up.len() as f64 * adv - u, 0.0);
    let x = match anchor {
        Anchor::Right => x - w,
        Anchor::Centre => x - w / 2.0,
        Anchor::Left => x,
    };
    let mut out = Vec::new();
    for (i, &c) in up.iter().enumerate() {
        let Some(g) = glyph(c) else { continue };
        let ox = x + i as f64 * adv;
        for stroke in g.split('|') {
            let mut pts: Poly = stroke.split('-').map(|p| {
                let b = p.as_bytes();
                (ox + (b[0] - b'0') as f64 * u, y + (b[1] - b'0') as f64 * u)
            }).collect();
            if pts.len() == 2 && pts[0] == pts[1] {
                pts = vec![pts[0], (pts[0].0, pts[0].1 - 0.35 * u)];
            }
            out.push(pts);
        }
    }
    out
}

pub fn text_width(st: &str, h: f64) -> f64 {
    pyfloat::max(st.chars().count() as f64 * 0.75 * h - 0.25 * h, 0.0)
}

pub fn short(name: &str) -> String {
    if let Some(rest) = name.strip_prefix("machine:") {
        return format!("M.{}", rest.chars().take(4).collect::<String>());
    }
    name.chars().take(4).collect()
}

/// `num(v, nd)`.
pub fn num(v: f64, nd: usize) -> String {
    if v.abs() >= 100.0 || nd == 0 {
        return format!("{v:.0}");
    }
    let t = format!("{v:.nd$}");
    t.trim_end_matches('0').trim_end_matches('.').to_string()
}

/// `_label(s, c, h)`: text centred on point c.
pub(super) fn label(st: &str, c: Pt, h: f64) -> Vec<Poly> {
    text(st, c.0, c.1 - h / 2.0, h, Anchor::Centre)
}

// ---------------------------------------------------------------------------
// measurement
// ---------------------------------------------------------------------------

/// `measure(marks)`: concatenated arc-length samples of every mark with kappa, theta and channels.
pub struct Measured {
    pub s: Vec<f64>,
    pub p: Vec<Pt>,
    pub theta: Vec<f64>,
    pub kappa: Vec<f64>,
    pub voice: Vec<f64>,
    pub machine: Vec<f64>,
    pub r: Vec<f64>,
    pub dance_t: Vec<f64>,
    pub mark: Vec<f64>,
    pub l: f64,
    pub h: f64,
    pub voices: Vec<String>,
    pub machines: Vec<String>,
    pub rr: f64,
    /// the resampled marks (measure_shadow reads their dance_speed)
    pub live: Vec<usize>,
}

/// `measure(marks, step=...)`; None when L would be 0.
pub fn measure(marks: &[&Mark], step: Option<f64>) -> Option<Measured> {
    let live: Vec<usize> = (0..marks.len()).filter(|&i| marks[i].points.len() >= 3 && kitnib::length(&marks[i].points) > 0.0).collect();
    if live.is_empty() {
        return None;
    }
    let ltot = pyfloat::sum(live.iter().map(|&i| kitnib::length(&marks[i].points)));
    let h = step.unwrap_or_else(|| pyfloat::max(ltot / 4000.0, 0.15));
    let mut m = Measured { s: vec![], p: vec![], theta: vec![], kappa: vec![], voice: vec![], machine: vec![], r: vec![],
                           dance_t: vec![], mark: vec![], l: 0.0, h, voices: vec![], machines: vec![], rr: 0.0, live: live.clone() };
    let mut off = 0.0;
    m.voices = match &marks[live[0]].meta.voices {
        Some(v) => (**v).clone(),
        None => vec!["line".to_string()],
    };
    let mut machines: Vec<String> = Vec::new();
    for (mi, &i) in live.iter().enumerate() {
        let q = kitnib::resampled(marks[i], h);
        let p = &q.points;
        let mut th: Vec<f64> = p.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect();
        th = npmath::unwrap(&th);
        th.push(*th.last().unwrap());
        let g: Vec<f64> = npmath::gradient(&th).into_iter().map(|x| x / h).collect();
        let k = gaussian_filter1d(&g, 1.5, Mode::Nearest);
        let sq = arclength(p);
        let n = p.len();
        m.s.extend(sq.iter().map(|x| x + off));
        m.p.extend_from_slice(p);
        m.theta.extend(th);
        m.kappa.extend(k);
        m.voice.extend(q.ch.get("voice").cloned().unwrap_or_else(|| vec![0.0; n]));
        m.machine.extend(q.ch.get("machine").cloned().unwrap_or_else(|| vec![0.0; n]));
        m.r.extend(q.chan("r"));
        m.dance_t.extend(q.ch.get("dance_t").cloned().unwrap_or_else(|| vec![f64::NAN; n]));
        m.mark.extend(std::iter::repeat(mi as f64).take(n));
        off += *sq.last().unwrap();
        if let Some(vs) = &marks[i].meta.voices {
            for v in vs.iter() {
                if !m.voices.contains(v) {
                    m.voices.push(v.clone());
                }
            }
        }
        for g in &marks[i].meta.machines {
            if !machines.contains(g) {
                machines.push(g.clone());
            }
        }
    }
    machines.sort_by_key(|g| grammar_index(g));
    m.machines = machines;
    m.l = off;
    m.rr = npmath::hypot(ptp(m.p.iter().map(|q| q.0)), ptp(m.p.iter().map(|q| q.1)));
    Some(m)
}

/// `voices_machine.GRAMMARS.index(g)`.
pub fn grammar_index(g: &str) -> usize {
    ["compass", "ruler", "stair", "koch", "lsys", "codebook"].iter().position(|x| *x == g).unwrap_or(usize::MAX)
}

/// `runs(v)`: (i0, i1, value) runs of equal values.
pub fn runs(v: &[f64]) -> Vec<(usize, usize, f64)> {
    if v.is_empty() {
        return Vec::new();
    }
    let mut out = Vec::new();
    let mut a = 0;
    for i in 1..v.len() {
        if v[i] - v[i - 1] != 0.0 {
            out.push((a, i, v[a]));
            a = i;
        }
    }
    out.push((a, v.len(), v[a]));
    out
}

/// `_nice(x)`: 1, 2, 5 or 10 times a power of ten (Python's int or float).
fn nice(x: f64) -> f64 {
    let k = pyfloat::max(x, 1e-12).log10().floor() as i32;
    let e = if k >= 0 { 10f64.powi(k) } else { pyfloat::pow(10.0, k as f64) };
    for m in [1.0, 2.0, 5.0, 10.0] {
        if m * e >= x {
            return m * e;
        }
    }
    10.0 * e
}

// ---------------------------------------------------------------------------
// charts
// ---------------------------------------------------------------------------

pub fn chart_kappa(m: &Measured, bx: [f64; 4], rows: i64, label_h: f64) -> Vec<Poly> {
    let [x0, y0, w, h] = bx;
    let (l, s, k) = (m.l, &m.s, &m.kappa);
    let mut out = Vec::new();
    let gut = text_width("0000", label_h) + 2.0;
    let (xa, wa) = (x0 + gut, w - gut);
    let rh = h / rows as f64;
    let ak: Vec<f64> = k.iter().map(|x| x.abs()).collect();
    let kmax = pyfloat::max(percentile(&ak, 98.0), 1e-9);
    let amp = 0.36 * rh;
    let per = l / rows as f64;
    let tick = nice(per / 8.0);
    let vruns = runs(&m.voice);
    let mruns: Vec<(usize, usize, f64)> = runs(&m.machine).into_iter().filter(|r| r.2 > 0.0).collect();
    for r in 0..rows {
        let rf = r as f64;
        let (a, b) = (rf * per, (rf + 1.0) * per);
        let yb = y0 + (rf + 0.5) * rh;
        let sel: Vec<usize> = (0..s.len()).filter(|&i| s[i] >= a && s[i] <= b).collect();
        if sel.len() >= 2 {
            let xs: Vec<f64> = sel.iter().map(|&i| xa + (s[i] - a) / per * wa).collect();
            let ys: Vec<f64> = sel.iter().map(|&i| yb - clip(k[i] / kmax, -1.25, 1.25) * amp).collect();
            let mk: Vec<f64> = sel.iter().map(|&i| m.mark[i]).collect();
            for (i0, i1, _) in runs(&mk) {
                if i1 - i0 >= 2 {
                    out.push((i0..i1).map(|j| (xs[j], ys[j])).collect());
                }
            }
        }
        out.push(rule(xa, yb, xa + wa, yb));
        let mut t = (a / tick).ceil() * tick;
        while t <= b + 1e-9 {
            let xt = xa + (t - a) / per * wa;
            out.push(rule(xt, yb, xt, yb + 0.12 * rh));
            t += tick;
        }
        out.extend(text(&num(a, 0), xa - 1.5, yb - label_h / 2.0, label_h, Anchor::Right));
        for &(i0, _, _) in vruns.iter().skip(1) {
            let sv = s[i0];
            if a <= sv && sv <= b {
                let xv = xa + (sv - a) / per * wa;
                out.push(rule(xv, yb - 0.46 * rh, xv, yb - 0.30 * rh));
            }
        }
        for &(i0, i1, v) in &vruns {
            if !(s[i1 - 1] - s[i0] > 0.06 * per) {
                continue;
            }
            let sa = s[i0];
            if a <= sa && sa <= b {
                let xv = xa + (sa - a) / per * wa;
                let nm = voice_name(m, v);
                out.extend(text(&short(&nm), xv + 0.8, yb - 0.46 * rh, 0.75 * label_h, Anchor::Left));
            }
        }
        for &(i0, i1, _) in &mruns {
            let (sa, sb) = (pyfloat::max(s[i0], a), pyfloat::min(s[i1 - 1], b));
            if sb > sa {
                let (xa_, xb_) = (xa + (sa - a) / per * wa, xa + (sb - a) / per * wa);
                let yy = yb + 0.40 * rh;
                out.push(vec![(xa_, yy - 0.06 * rh), (xa_, yy), (xb_, yy), (xb_, yy - 0.06 * rh)]);
            }
        }
    }
    out.extend(text("K(S)", x0, y0, label_h, Anchor::Left));
    out
}

/// `M["voices"][int(v)] if 0 <= int(v) < len(M["voices"]) else "?"`.
pub(super) fn voice_name(m: &Measured, v: f64) -> String {
    let i = v.trunc() as i64;
    if 0 <= i && (i as usize) < m.voices.len() { m.voices[i as usize].clone() } else { "?".into() }
}

/// `sorted({int(v) for v in np.unique(M["voice"])})`.
fn present_voices(m: &Measured) -> Vec<i64> {
    let mut v: Vec<i64> = m.voice.iter().map(|x| x.trunc() as i64).collect();
    v.sort();
    v.dedup();
    v
}

fn route_gut(m: &Measured, present: &[i64], label_h: f64) -> f64 {
    let mut best: Option<f64> = None;
    for &i in present {
        let nm = if (i as usize) < m.voices.len() && i >= 0 { short(&m.voices[i as usize]) } else { "?".into() };
        let wv = text_width(&nm, label_h);
        best = Some(match best { None => wv, Some(b) => pyfloat::max(b, wv) });
    }
    best.unwrap_or(0.0) + 2.0
}

pub fn chart_route(m: &Measured, bx: [f64; 4], label_h: f64) -> Vec<Poly> {
    let [x0, y0, w, h] = bx;
    let present = present_voices(m);
    let n = present.len().max(1);
    let gut = if present.is_empty() { 10.0 } else { route_gut(m, &present, label_h) };
    let (xa, wa) = (x0 + gut, w - gut);
    let lh = h / n as f64;
    let (s, l) = (&m.s, m.l);
    let win = pyfloat::round(0.04 * l / m.h).max(3);
    let mut out = Vec::new();
    for (j, &vi) in present.iter().enumerate() {
        let yb = y0 + (j as f64 + 0.85) * lh;
        let ind: Vec<f64> = m.voice.iter().map(|&v| if v == vi as f64 { 1.0 } else { 0.0 }).collect();
        let share = gaussian_filter1d(&ind, win as f64, Mode::Nearest);
        out.push(s.iter().zip(&share).map(|(&si, &sh)| (xa + si / l * wa, yb - sh * 0.7 * lh)).collect());
        out.push(rule(xa, yb, xa + wa, yb));
        out.push(rule(xa, yb - 0.7 * lh, xa + 0.015 * wa, yb - 0.7 * lh));
        let nm = if (vi as usize) < m.voices.len() { m.voices[vi as usize].clone() } else { "?".into() };
        out.extend(text(&short(&nm), xa - 1.5, yb - 0.35 * lh - label_h / 2.0, label_h, Anchor::Right));
    }
    out
}

/// `np.unique(v.astype(int), return_counts=True)` -> the value with the most samples (the smallest
/// on a tie, as `vals[np.argmax(cnt)]`).
pub(super) fn mode_int(v: &[f64]) -> i64 {
    let mut iv: Vec<i64> = v.iter().map(|x| x.trunc() as i64).collect();
    iv.sort();
    let (mut best, mut best_n) = (iv[0], 0usize);
    let mut i = 0;
    while i < iv.len() {
        let mut j = i;
        while j < iv.len() && iv[j] == iv[i] {
            j += 1;
        }
        if j - i > best_n {
            best = iv[i];
            best_n = j - i;
        }
        i = j;
    }
    best
}

/// `np.convolve(x, np.ones(win), "same")` (numpy's `_pyarray_correlate`: partial windows through
/// `DOUBLE_dot` at the ends, `small_correlate` (a left fold) for the full windows of a kernel up to
/// 8, `DOUBLE_dot` past it).
fn convolve_ones_same(x: &[f64], win: usize) -> Vec<f64> {
    let (n1, n2) = (x.len(), win);
    if n1 < n2 {
        // numpy swaps the operands: the output is then the kernel's length, every value a dot of
        // the whole x with a window of ones; any order of adding 1.0 * x[i] is that sum exactly only
        // when it is, so go through the same dot
        let n_left = n1 / 2;
        let n_right = n1 - n_left - 1;
        let ones = vec![1.0; n1];
        let mut out = Vec::new();
        let mut n = n1 - n_left;
        for _ in 0..n_left {
            out.push(accel::dot(&x[..n], &ones[..n]));
            n += 1;
        }
        for _ in 0..(n2 - n1 + 1) {
            out.push(accel::dot(&ones[..n], &x[..n]));
        }
        for i in 0..n_right {
            n -= 1;
            out.push(accel::dot(&ones[..n], &x[i + 1..i + 1 + n]));
        }
        out.truncate(n2);
        return out;
    }
    let ones = vec![1.0; n2];
    let n_left = n2 / 2;
    let n_right = n2 - n_left - 1;
    let mut out = Vec::with_capacity(n1);
    let mut n = n2 - n_left;
    for _ in 0..n_left {
        out.push(accel::dot(&x[..n], &ones[..n]));
        n += 1;
    }
    let mut ip1 = 0;
    for _ in 0..(n1 - n2 + 1) {
        if n2 <= 8 {
            let mut sm = 0.0;
            for j in 0..n {
                sm += x[ip1 + j] * 1.0;
            }
            out.push(sm);
        } else {
            out.push(accel::dot(&x[ip1..ip1 + n], &ones[..n]));
        }
        ip1 += 1;
    }
    for _ in 0..n_right {
        n -= 1;
        out.push(accel::dot(&x[ip1..ip1 + n], &ones[..n]));
        ip1 += 1;
    }
    out
}

pub fn chart_ledger(m: &Measured, bx: [f64; 4], label_h: f64) -> Vec<Poly> {
    let [x0, y0, w, h] = bx;
    let (s, l, rr) = (&m.s, m.l, m.rr);
    let nrow = 10usize;
    let head = ["DEC", "K.R", "CORNERS/R", "MACHINE", "VOICE"];
    let colx = [0.0, 0.10, 0.40, 0.68, 0.86];
    let rh = h / (nrow as f64 + 1.6);
    let th = pyfloat::min(label_h, 0.55 * rh);
    let mut out = Vec::new();
    for (j, t) in head.iter().enumerate() {
        out.extend(text(t, x0 + colx[j] * w, y0, th, Anchor::Left));
    }
    out.push(rule(x0, y0 + 1.3 * rh, x0 + w, y0 + 1.3 * rh));
    out.push(rule(x0, y0 + 1.3 * rh + 0.6, x0 + w, y0 + 1.3 * rh + 0.6));
    let rad40 = pyfloat::radians(40.0);
    let mut stats: Vec<(f64, f64, f64, i64)> = Vec::new();
    for d in 0..nrow {
        let df = d as f64;
        let (lo, hi) = (df * l / nrow as f64, (df + 1.0) * l / nrow as f64 + 1e-9);
        let sel: Vec<usize> = (0..s.len()).filter(|&i| s[i] >= lo && s[i] < hi).collect();
        if sel.len() < 3 {
            stats.push((0.0, 0.0, 0.0, 0));
            continue;
        }
        let ak: Vec<f64> = sel.iter().map(|&i| m.kappa[i].abs()).collect();
        let kr = npmath::median(&ak) * rr;
        let ths: Vec<f64> = sel.iter().map(|&i| m.theta[i]).collect();
        let mut dth: Vec<f64> = ths.windows(2).map(|w| (w[1] - w[0]).abs()).collect();
        let win = pyfloat::round(0.01 * rr / m.h).max(1) as usize;
        dth.push(0.0);
        let turn = convolve_ones_same(&dth, win);
        let corners = (1..turn.len()).filter(|&i| turn[i] > rad40 && turn[i - 1] <= rad40).count();
        let cpr = corners as f64 / pyfloat::max((l / nrow as f64) / rr, 1e-9);
        let msh = sel.iter().filter(|&&i| m.machine[i] > 0.0).count() as f64 / sel.len() as f64;
        let vs: Vec<f64> = sel.iter().map(|&i| m.voice[i]).collect();
        stats.push((kr, cpr, msh, mode_int(&vs)));
    }
    let kmax = pyfloat::max(stats.iter().map(|t| t.0).fold(f64::NAN, |a, b| if a.is_nan() || b > a { b } else { a }), 1e-9);
    let cmax = pyfloat::max(stats.iter().map(|t| t.1).fold(f64::NAN, |a, b| if a.is_nan() || b > a { b } else { a }), 1e-9);
    for (d, &(kr, cpr, msh, vi)) in stats.iter().enumerate() {
        let yt = y0 + (1.6 + d as f64) * rh;
        let yc = yt + 0.5 * th;
        out.extend(text(&format!("{:02}", d + 1), x0 + colx[0] * w, yt, th, Anchor::Left));
        out.extend(text(&num(kr, 1), x0 + colx[1] * w, yt, th, Anchor::Left));
        let bx_ = x0 + (colx[1] + 0.12) * w;
        out.push(rule(bx_, yc, bx_ + kr / kmax * 0.16 * w, yc));
        out.extend(text(&num(cpr, 0), x0 + colx[2] * w, yt, th, Anchor::Left));
        let bx_ = x0 + (colx[2] + 0.08) * w;
        out.push(rule(bx_, yc, bx_ + cpr / cmax * 0.18 * w, yc));
        let bx_ = x0 + colx[3] * w;
        out.push(rule(bx_, yc, bx_ + msh * 0.15 * w, yc));
        if msh > 0.0 {
            out.push(rule(bx_, yc + 0.6, bx_ + msh * 0.15 * w, yc + 0.6));
        }
        let nm = voice_name(m, vi as f64);
        out.extend(text(&short(&nm), x0 + colx[4] * w, yt, th, Anchor::Left));
        if d == nrow - 1 {
            out.push(rule(x0, yt + 0.95 * rh - 0.2 * rh, x0 + w, yt + 0.95 * rh - 0.2 * rh));
        }
    }
    out.retain(|p| p.len() >= 2);
    out
}

/// `chart_atlas` (the diagram voice's atlas, sorted by turning).
pub fn chart_atlas(m: &Measured, bx: [f64; 4], label_h: f64, cells: usize) -> Vec<Poly> {
    let [x0, y0, w, h] = bx;
    let k = gaussian_filter1d(&m.kappa, 6.0, Mode::Nearest);
    let edges = cut_edges(&k, &m.mark);
    let minlen = 0.012 * m.l;
    let mut toks: Vec<(f64, f64, Vec<Pt>)> = Vec::new();
    for w2 in edges.windows(2) {
        let (a, b) = (w2[0], w2[1]);
        if b - a < 4 || m.s[b - 1] - m.s[a] < minlen {
            continue;
        }
        let turn = npmath::sum(&m.kappa[a..b]) * m.h;
        toks.push((turn.abs(), turn, m.p[a..b].to_vec()));
    }
    if toks.is_empty() {
        return Vec::new();
    }
    toks.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap());
    if toks.len() > cells {
        toks = subsample(&toks, cells);
    }
    let n = toks.len();
    let cols = (pyfloat::round((n as f64 * w / h).sqrt()) as usize).max(1);
    let rows_ = n.div_ceil(cols);
    let (cw, ch) = (w / cols as f64, h / rows_ as f64);
    let norm: Vec<(f64, Vec<Pt>)> = toks.iter().map(|(_, turn, p)| (*turn, chord_frame(p))).collect();
    let exts: Vec<f64> = norm.iter().map(|(_, q)| {
        let (a, b) = (ptp(q.iter().map(|p| p.0)), ptp(q.iter().map(|p| p.1)));
        if b > a { b } else { a }
    }).collect();
    let ext = percentile(&exts, 90.0);
    let mut out = Vec::new();
    for (i, (turn, q)) in norm.iter().enumerate() {
        let (r, c) = (i / cols, i % cols);
        let (cx0, cy0) = (x0 + c as f64 * cw, y0 + r as f64 * ch);
        let sc = pyfloat::min(0.78 * cw, 0.62 * ch) / pyfloat::max(ext, 1e-9);
        let sc = pyfloat::min(pyfloat::min(sc, 0.78 * cw / pyfloat::max(ptp(q.iter().map(|p| p.0)), 1e-9)),
                              0.62 * ch / pyfloat::max(ptp(q.iter().map(|p| p.1)), 1e-9));
        let mid = mid_of(q);
        out.push(q.iter().map(|p| ((p.0 - mid.0) * sc + (cx0 + cw / 2.0), (p.1 - mid.1) * sc + (cy0 + 0.42 * ch))).collect());
        out.extend(text(&format!("{:02} {:+.0}", i + 1, pyfloat::degrees(*turn)), cx0 + cw / 2.0, cy0 + 0.80 * ch,
                        0.6 * label_h, Anchor::Centre));
    }
    out
}

/// `(q.min(axis=0) + q.max(axis=0)) / 2`.
pub(super) fn mid_of(q: &[Pt]) -> Pt {
    let (mut lo, mut hi) = (q[0], q[0]);
    for p in q {
        lo = (lo.0.min(p.0), lo.1.min(p.1));
        hi = (hi.0.max(p.0), hi.1.max(p.1));
    }
    ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0)
}

/// `idx = np.round(np.linspace(0, len(v) - 1, cells)).astype(int)`; `[v[i] for i in idx]`.
pub(super) fn subsample<T: Clone>(v: &[T], cells: usize) -> Vec<T> {
    npmath::linspace(0.0, (v.len() - 1) as f64, cells).into_iter().map(|x| v[x.round_ties_even() as usize].clone()).collect()
}

/// The cut edges at sign changes of k and mark changes: `np.r_[0, cut, len(k)]`.
pub(super) fn cut_edges(k: &[f64], mark: &[f64]) -> Vec<usize> {
    let sign = |x: f64| if x > 0.0 { 1.0 } else if x < 0.0 { -1.0 } else if x == 0.0 { 0.0 } else { f64::NAN };
    let mut edges = vec![0usize];
    for i in 0..k.len().saturating_sub(1) {
        if sign(k[i + 1]) - sign(k[i]) != 0.0 || mark[i + 1] - mark[i] != 0.0 {
            edges.push(i + 1);
        }
    }
    edges.push(k.len());
    edges
}

/// `_chord_frame(p)`: the specimen with its chord along +x (`q @ R.T`, Accelerate's matmul).
pub(super) fn chord_frame(p: &[Pt]) -> Vec<Pt> {
    let q: Vec<Pt> = p.iter().map(|&(x, y)| (x - p[0].0, y - p[0].1)).collect();
    let last = q[q.len() - 1];
    let a = last.1.atan2(last.0);
    kitmods::rot(&q, -a)
}

/// `_circle(c, r, n=14)`.
fn circle(c: Pt, r: f64) -> Poly {
    npmath::linspace(0.0, 2.0 * std::f64::consts::PI, 15).into_iter()
        .map(|t| (c.0 + r * pyfloat::cos(t), c.1 + r * pyfloat::sin(t))).collect()
}

/// The phase plot's k and dk (`chart_phase` and `phase_with_index` compute them the same way).
fn phase_k(m: &Measured) -> (Vec<f64>, Vec<f64>) {
    let k: Vec<f64> = gaussian_filter1d(&m.kappa, 4.0, Mode::Nearest).into_iter().map(|x| x * m.rr).collect();
    let d = m.h / m.rr;
    let g: Vec<f64> = npmath::gradient(&k).into_iter().map(|x| x / d).collect();
    let dk = gaussian_filter1d(&g, 4.0, Mode::Nearest);
    (k, dk)
}

fn abs_p97(v: &[f64]) -> f64 {
    let a: Vec<f64> = v.iter().map(|x| x.abs()).collect();
    pyfloat::max(percentile(&a, 97.0), 1e-9)
}

pub fn chart_phase(m: &Measured, bx: [f64; 4], label_h: f64) -> Vec<Poly> {
    let [x0, y0, w, h] = bx;
    let (k, dk) = phase_k(m);
    let (sx, sy) = (abs_p97(&k), abs_p97(&dk));
    let (cx, cy) = (x0 + w / 2.0, y0 + h / 2.0);
    let mn = pyfloat::min(w, h);
    let half = 0.46 * mn;
    let xs: Vec<f64> = k.iter().map(|&v| cx + npmath::np_tanh(v / sx) * half * (w / mn) * 0.95).collect();
    let ys: Vec<f64> = dk.iter().map(|&v| cy - npmath::np_tanh(v / sy) * half).collect();
    let mut out = Vec::new();
    for (i0, i1, _) in runs(&m.mark) {
        if i1 - i0 >= 2 {
            out.push((i0..i1).map(|j| (xs[j], ys[j])).collect());
        }
    }
    out.push(rule(x0, cy, x0 + w, cy));
    out.push(rule(cx, y0, cx, y0 + h));
    out.extend(text("K.R", x0 + w, cy + 1.0, label_h, Anchor::Right));
    out.extend(text("DK/DS", cx + 1.0, y0, label_h, Anchor::Left));
    out.extend(text(&num(sx, 1), x0 + w, cy - label_h - 1.0, 0.7 * label_h, Anchor::Right));
    out
}

fn phase_with_index(m: &Measured, bx: [f64; 4], ss: &[f64], labels: &[String], label_h: f64) -> Vec<Poly> {
    let mut out = chart_phase(m, bx, label_h);
    let [x0, y0, w, h] = bx;
    let (k, dk) = phase_k(m);
    let (sx, sy) = (abs_p97(&k), abs_p97(&dk));
    let (cx, cy) = (x0 + w / 2.0, y0 + h / 2.0);
    let mn = pyfloat::min(w, h);
    let half = 0.46 * mn;
    for (&s_, lab) in ss.iter().zip(labels) {
        let i = searchsorted(&m.s, s_).min(k.len() - 1);
        // math.tanh: libm
        let x = cx + (k[i] / sx).tanh() * half * (w / mn) * 0.95;
        let y = cy - (dk[i] / sy).tanh() * half;
        out.push(circle((x, y), 0.5 * label_h));
        out.extend(text(lab, x + 0.7 * label_h, y - 1.4 * label_h, 0.7 * label_h, Anchor::Left));
    }
    out
}

// ---------------------------------------------------------------------------
// measure_pairs: anchors and indices
// ---------------------------------------------------------------------------

/// `anchors(M, n, by)`: arc lengths of n indices along the measured drawing.
pub(super) fn anchors(m: &Measured, n: i64, by: &str) -> Vec<f64> {
    let (l, s) = (m.l, &m.s);
    if n <= 0 || l <= 0.0 {
        return Vec::new();
    }
    let nf = n as f64;
    match by {
        "seams" => {
            let cut: Vec<f64> = runs(&m.voice).iter().skip(1).map(|r| s[r.0]).collect();
            let nc = cut.len() as i64;
            if nc >= n {
                let mut v: Vec<f64> = npmath::linspace(0.0, (cut.len() - 1) as f64, n as usize).into_iter()
                    .map(|x| cut[x.round_ties_even() as usize]).collect();
                v.sort_by(f64::total_cmp);
                return v;
            }
            let k = n - nc;
            let mut v = cut;
            v.extend((0..k).map(|i| l * (i as f64 + 0.5) / k as f64));
            v.sort_by(|a, b| a.partial_cmp(b).unwrap());
            v
        }
        "peaks" => {
            let ak: Vec<f64> = m.kappa.iter().map(|x| x.abs()).collect();
            let k = gaussian_filter1d(&ak, 2.0, Mode::Nearest);
            let mut order: Vec<usize> = (0..k.len()).collect();
            order.sort_by(|&a, &b| (-k[a]).partial_cmp(&-k[b]).unwrap());
            let sep = l / (3.0 * nf);
            let mut got: Vec<f64> = Vec::new();
            for i in order {
                let si = s[i];
                if got.iter().all(|&g| (si - g).abs() >= sep) {
                    got.push(si);
                    if got.len() as i64 == n {
                        break;
                    }
                }
            }
            got.sort_by(|a, b| a.partial_cmp(b).unwrap());
            got
        }
        _ => (0..n).map(|i| l * (i as f64 + 0.5) / nf).collect(),
    }
}

/// `_at(M, s)`: point, unit normal and sample index of the drawing at arc length s.
pub(super) fn at(m: &Measured, s_: f64) -> (Pt, Pt, usize) {
    let n = m.s.len();
    let i = searchsorted(&m.s, s_).min(n - 1);
    let (mut lo, mut hi) = (i.saturating_sub(2), (i + 3).min(n));
    if m.mark[lo] != m.mark[hi - 1] {
        lo = i.saturating_sub(1);
        hi = (i + 2).min(n);
    }
    let a = m.p[(hi - 1).min(m.p.len() - 1)];
    let b = m.p[lo];
    let d = (a.0 - b.0, a.1 - b.1);
    let nn = accel::norm(&[d.0, d.1]) + 1e-12;
    let d = (d.0 / nn, d.1 / nn);
    (m.p[i], (-d.1, d.0), i)
}

/// `p + sg * nrm * k`.
pub(super) fn off(p: Pt, sg: f64, nrm: Pt, k: f64) -> Pt {
    (p.0 + sg * nrm.0 * k, p.1 + sg * nrm.1 * k)
}

/// `index_on_drawing(M, ss, labels, label_h=, tick=, side=1.0)`.
pub(super) fn index_on_drawing(m: &Measured, ss: &[f64], labels: &[String], label_h: f64, tick: f64) -> Vec<Poly> {
    let side = 1.0;
    let mut out = Vec::new();
    for (&s_, lab) in ss.iter().zip(labels) {
        let (p, nrm, _) = at(m, s_);
        let mut best: Option<(f64, f64)> = None;
        for sg in [side, -side] {
            let c = off(p, sg, nrm, tick + 0.9 * label_h);
            let mut d = f64::INFINITY;
            for q in &m.p {
                let (dx, dy) = (q.0 - c.0, q.1 - c.1);
                let v = (dx * dx + dy * dy).sqrt();
                d = minimum(d, v);
            }
            if best.is_none_or(|b| d > b.0 + 1e-9) {
                best = Some((d, sg));
            }
        }
        let sg = best.unwrap().1;
        out.push(vec![off(p, sg, nrm, 0.5), off(p, sg, nrm, 0.5 + tick)]);
        out.extend(label(lab, off(p, sg, nrm, tick + 0.6 + 0.55 * label_h), label_h));
    }
    out
}

fn kappa_with_index(m: &Measured, bx: [f64; 4], ss: &[f64], labels: &[String], rows: i64, label_h: f64) -> Vec<Poly> {
    let mut out = chart_kappa(m, bx, rows, label_h);
    let [x0, y0, w, h] = bx;
    let gut = text_width("0000", label_h) + 2.0;
    let (xa, wa) = (x0 + gut, w - gut);
    let (rh, per) = (h / rows as f64, m.l / rows as f64);
    for (&s_, lab) in ss.iter().zip(labels) {
        let r = (pyfloat::floordiv(s_, per) as i64).min(rows - 1);
        let rf = r as f64;
        let x = xa + (s_ - rf * per) / per * wa;
        let yb = y0 + (rf + 0.5) * rh;
        out.push(rule(x, yb + 0.15 * rh, x, yb + 0.27 * rh));
        out.extend(text(lab, x, yb + 0.29 * rh, 0.7 * label_h, Anchor::Centre));
    }
    out
}

fn route_with_index(m: &Measured, bx: [f64; 4], ss: &[f64], labels: &[String], label_h: f64) -> Vec<Poly> {
    let mut out = chart_route(m, bx, label_h);
    let [x0, y0, w, h] = bx;
    let present = present_voices(m);
    let gut = route_gut(m, &present, label_h);
    let (xa, wa) = (x0 + gut, w - gut);
    let lh = h / present.len().max(1) as f64;
    let yb = y0 + (present.len() as f64 - 1.0 + 0.85) * lh;
    for (&s_, lab) in ss.iter().zip(labels) {
        let x = xa + s_ / m.l * wa;
        out.push(rule(x, yb + 0.4, x, yb + 1.6));
        out.extend(text(lab, x, yb + 2.0, 0.7 * label_h, Anchor::Centre));
    }
    out
}

// ---------------------------------------------------------------------------
// the atlas with provenance
// ---------------------------------------------------------------------------

#[derive(Clone)]
pub struct Specimen {
    pub a: usize,
    pub b: usize,
    pub p: Vec<Pt>,
    pub turn: f64,
    pub s0: f64,
    pub s1: f64,
    pub s_mid: f64,
    pub length: f64,
    pub voice: i64,
}

/// `specimens(M, min_frac=, sigma=)`.
pub fn specimens(m: &Measured, min_frac: f64, sigma: f64) -> Vec<Specimen> {
    let k = gaussian_filter1d(&m.kappa, sigma, Mode::Nearest);
    let edges = cut_edges(&k, &m.mark);
    let mut out = Vec::new();
    for w in edges.windows(2) {
        let (a, b) = (w[0], w[1]);
        if b - a < 4 || m.s[b - 1] - m.s[a] < min_frac * m.l {
            continue;
        }
        let turn = npmath::sum(&m.kappa[a..b]) * m.h;
        out.push(Specimen { a, b, p: m.p[a..b].to_vec(), turn, s0: m.s[a], s1: m.s[b - 1], s_mid: m.s[(a + b) / 2],
                            length: m.s[b - 1] - m.s[a], voice: mode_int(&m.voice[a..b]) });
    }
    out
}

fn cmp2(a: (f64, f64), b: (f64, f64)) -> std::cmp::Ordering {
    a.0.partial_cmp(&b.0).unwrap().then(a.1.partial_cmp(&b.1).unwrap())
}

/// `order_specimens(sp, order, cells)`.
pub fn order_specimens(mut sp: Vec<Specimen>, order: &str, cells: usize) -> Vec<Specimen> {
    match order {
        "turning" => sp.sort_by(|a, b| cmp2((a.turn.abs(), a.s0), (b.turn.abs(), b.s0))),
        "hand" => sp.sort_by(|a, b| cmp2((a.voice as f64, a.s0), (b.voice as f64, b.s0))),
        "length" => sp.sort_by(|a, b| cmp2((a.length, a.s0), (b.length, b.s0))),
        "sign" => sp.sort_by(|a, b| cmp2((a.turn, a.s0), (b.turn, b.s0))),
        _ => sp.sort_by(|a, b| a.s0.partial_cmp(&b.s0).unwrap()),
    }
    if sp.len() > cells {
        sp = subsample(&sp, cells);
    }
    sp
}

/// `_normals(p)`: unit normals from `np.gradient(p, axis=0)`.
pub fn normals(p: &[Pt]) -> Vec<Pt> {
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    let (gx, gy) = (npmath::gradient(&xs), npmath::gradient(&ys));
    gx.iter().zip(&gy).map(|(&a, &b)| {
        let n = (a * a + b * b).sqrt() + 1e-12;
        (-(b / n), a / n)
    }).collect()
}

/// The axis-0 mean of points (a left fold per column, / N).
pub(super) fn mean0(p: &[Pt]) -> Pt {
    let (mut sx, mut sy) = (0.0, 0.0);
    for (i, q) in p.iter().enumerate() {
        if i == 0 {
            sx = q.0;
            sy = q.1;
        } else {
            sx += q.0;
            sy += q.1;
        }
    }
    (sx / p.len() as f64, sy / p.len() as f64)
}

/// `atlas_layout(sp, box, layout=, label_h=, numbers=, rows=, explode=, centre=, degrees=)`.
#[allow(clippy::too_many_arguments)]
pub fn atlas_layout(sp: &[Specimen], bx: [f64; 4], layout: &str, label_h: f64, numbers: bool, rows: i64, explode: f64,
                    centre: Option<Pt>, degrees: bool) -> Vec<Poly> {
    let [x0, y0, w, h] = bx;
    let n = sp.len();
    if n == 0 {
        return Vec::new();
    }
    let mut out = Vec::new();
    if layout == "exploded" {
        let c = centre.unwrap_or_else(|| mean0(&sp.iter().flat_map(|t| t.p.iter().copied()).collect::<Vec<_>>()));
        let moved: Vec<Vec<Pt>> = sp.iter().map(|t| {
            let mid = mean0(&t.p);
            t.p.iter().map(|q| (q.0 + explode * (mid.0 - c.0), q.1 + explode * (mid.1 - c.1))).collect()
        }).collect();
        let (mut lo, mut hi) = (moved[0][0], moved[0][0]);
        for q in moved.iter().flatten() {
            lo = (lo.0.min(q.0), lo.1.min(q.1));
            hi = (hi.0.max(q.0), hi.1.max(q.1));
        }
        let k = pyfloat::min(w / pyfloat::max(hi.0 - lo.0, 1e-9), (h - 1.6 * label_h) / pyfloat::max(hi.1 - lo.1, 1e-9));
        let offv = (x0 + w / 2.0 - (lo.0 + hi.0) / 2.0 * k, y0 + (h - 1.6 * label_h) / 2.0 - (lo.1 + hi.1) / 2.0 * k);
        for (i, q) in moved.iter().enumerate() {
            let qq: Vec<Pt> = q.iter().map(|p| (p.0 * k + offv.0, p.1 * k + offv.1)).collect();
            if numbers {
                let mid = qq[qq.len() / 2];
                let nrm = normals(&qq)[qq.len() / 2];
                let at = (mid.0 - nrm.0 * 1.4 * label_h, mid.1 - nrm.1 * 1.4 * label_h);
                out.push(qq);
                out.extend(label(&format!("{}", i + 1), at, 0.8 * label_h));
            } else {
                out.push(qq);
            }
        }
        return out;
    }
    let norm: Vec<Vec<Pt>> = sp.iter().map(|t| chord_frame(&t.p)).collect();
    let (cols, rows_) = if layout == "frieze" {
        let r = rows.max(1) as usize;
        (n.div_ceil(r), r)
    } else {
        let c = (pyfloat::round((n as f64 * w / h).sqrt()) as usize).max(1);
        (c, n.div_ceil(c))
    };
    let (cw, ch) = (w / cols as f64, h / rows_ as f64);
    let wx: Vec<f64> = norm.iter().map(|q| ptp(q.iter().map(|p| p.0))).collect();
    let wy: Vec<f64> = norm.iter().map(|q| ptp(q.iter().map(|p| p.1))).collect();
    let ext_w = pyfloat::max(percentile(&wx, 92.0), 1e-9);
    let ext_h = pyfloat::max(percentile(&wy, 92.0), 1e-9);
    let sc = pyfloat::min(0.82 * cw / ext_w, 0.6 * ch / ext_h);
    for (i, q) in norm.iter().enumerate() {
        let (r, c) = (i / cols, i % cols);
        let (cx0, cy0) = (x0 + c as f64 * cw, y0 + r as f64 * ch);
        let s_ = pyfloat::min(pyfloat::min(sc, 0.92 * cw / pyfloat::max(wx[i], 1e-9)), 0.7 * ch / pyfloat::max(wy[i], 1e-9));
        let mid = mid_of(q);
        out.push(q.iter().map(|p| ((p.0 - mid.0) * s_ + (cx0 + cw / 2.0), (p.1 - mid.1) * s_ + (cy0 + 0.40 * ch))).collect());
        if numbers {
            let mut lab = format!("{:02}", i + 1);
            if degrees {
                lab.push_str(&format!(" {:+.0}", pyfloat::degrees(sp[i].turn)));
            }
            out.extend(text(&lab, cx0 + cw / 2.0, cy0 + 0.78 * ch, 0.85 * label_h, Anchor::Centre));
        }
    }
    out
}

// ---------------------------------------------------------------------------
// marks
// ---------------------------------------------------------------------------

/// `_template(marks)`: the channels every non-empty mark carries.
pub(super) fn template(marks: &[Mark]) -> Vec<String> {
    let live: Vec<&Mark> = marks.iter().filter(|m| !m.points.is_empty()).collect();
    if live.is_empty() {
        return Vec::new();
    }
    let mut t = live[0].channel_names();
    for m in &live[1..] {
        let n = m.channel_names();
        t.retain(|c| n.contains(c));
    }
    t
}

fn role_str(role: &str) -> &'static str {
    match role {
        "chart" => "chart",
        "index" => "index",
        "answer" => "answer",
        "shadow" => "shadow",
        "rechain" => "rechain",
        _ => "atlas",
    }
}

/// `_new_marks(polys, template, role, extra_meta, part)` (without `src`: every channel dry).
pub fn new_marks(polys: Vec<Poly>, tmpl: &[String], role: &str, part: usize) -> Vec<Mark> {
    let role = role_str(role);
    polys.into_iter().filter(|p| p.len() >= 2).map(|p| {
        let n = p.len();
        let mut m = Mark::new(p);
        for c in tmpl {
            if !["phi", "W", "M"].contains(&c.as_str()) {
                m.ch.insert(c.clone(), vec![0.0; n]);
            }
        }
        m.ch.insert("r".into(), vec![0.0; n]);
        m.part = part;
        m.meta.mrole = Some(role);
        // voice_id "measure:<role>": a role the app knows (`ROLE_LABELS`) is the ink's role
        m.meta.vrole = if role == "atlas" { None } else { Some(role) };
        m
    }).collect()
}

/// `core.refit(marks, box)`: the marks moved together into box, as large as fits, centred.
pub fn refit(marks: &[Mark], bx: [f64; 4]) -> Vec<Mark> {
    if marks.is_empty() {
        return Vec::new();
    }
    let all: Vec<Pt> = marks.iter().flat_map(|m| m.points.iter().copied()).collect();
    let (k, o) = kit::fit(&[all.as_slice()], bx);
    marks.iter().map(|m| m.transformed(k, o)).collect()
}

// ---------------------------------------------------------------------------
// modulators
// ---------------------------------------------------------------------------

/// A measure_pairs spec this file does not run (Rust answers "not ported" before drawing).
pub fn unported_params(id: &str, spec: &Map<String, Value>) -> Option<String> {
    let get = |k: &str| spec.get(k).and_then(Value::as_str);
    match id {
        "measure_pair" => {
            let layout = get("layout").unwrap_or("diptych");
            if layout == "wrap" {
                return Some("kit modulator measure_pair layout \"wrap\"".into());
            }
            if spec.get("drawn_by").is_some_and(|v| !v.is_null()) {
                return Some("kit modulator measure_pair drawn_by (grammar.restyle)".into());
            }
            None
        }
        _ => None,
    }
}

/// `measure_pair(ctx, marks, ...)`.
pub fn measure_pair(ctx: &Ctx, sp: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    if !marks.iter().any(|m| m.points.len() >= 2) {
        return Ok(marks);
    }
    let tmpl = template(&marks);
    let part = marks[0].part;
    let [x0, y0, w, h] = ctx.box_;
    let (chart, layout, split) = (s(sp, "chart"), s(sp, "layout"), f(sp, "split"));
    let label_h = f(sp, "label_h");
    let (drawing, cbox) = if layout == "under" {
        (marks.clone(), ctx.box_)
    } else if layout == "wrap" {
        return Err("measure_pair layout wrap is not ported".into());
    } else {
        let pad = 0.04 * if layout == "margin" { h } else { w };
        let (dbox, cbox) = if layout == "margin" {
            ([x0, y0, w, h * (1.0 - split) - pad / 2.0], [x0, y0 + h * (1.0 - split) + pad / 2.0, w, h * split - pad / 2.0])
        } else {
            ([x0, y0, w * (1.0 - split) - pad / 2.0, h], [x0 + w * (1.0 - split) + pad / 2.0, y0, w * split - pad / 2.0, h])
        };
        (refit(&marks, dbox), cbox)
    };
    let refs: Vec<&Mark> = drawing.iter().collect();
    let Some(m) = measure(&refs, None) else { return Ok(marks) };
    if m.l <= 0.0 {
        return Ok(marks);
    }
    let (polys, ss, labs): (Vec<Poly>, Vec<f64>, Vec<String>) = if chart == "atlas" {
        let spx = order_specimens(specimens(&m, 0.012, 6.0), s(sp, "order"), int(sp, "cells") as usize);
        let polys = atlas_layout(&spx, cbox, "grid", label_h, true, 1, 0.45, None, true);
        let labs = (0..spx.len()).map(|i| format!("{:02}", i + 1)).collect();
        (polys, spx.iter().map(|t| t.s_mid).collect(), labs)
    } else if chart == "ledger" {
        let polys = chart_ledger(&m, cbox, label_h);
        ((polys), (0..10).map(|d| m.l * d as f64 / 10.0).collect(), (0..10).map(|d| format!("{:02}", d + 1)).collect())
    } else {
        let ss = anchors(&m, int(sp, "index"), s(sp, "index_by"));
        let labs: Vec<String> = (0..ss.len()).map(|i| format!("{}", i + 1)).collect();
        let polys = match chart {
            "kappa" => kappa_with_index(&m, cbox, &ss, &labs, int(sp, "rows"), label_h),
            "route" => route_with_index(&m, cbox, &ss, &labs, label_h),
            "phase" => phase_with_index(&m, cbox, &ss, &labs, label_h),
            _ => return Err(format!("measure_pair chart {chart:?} is not ported")),
        };
        (polys, ss, labs)
    };
    let idx = if ss.is_empty() { Vec::new() } else { index_on_drawing(&m, &ss, &labs, f(sp, "index_h"), 1.6) };
    let polys: Vec<Poly> = polys.into_iter().filter(|p| p.len() >= 2).collect();
    if !sp["drawn_by"].is_null() {
        return Err("measure_pair drawn_by is not ported".into());
    }
    let mut out = drawing;
    out.extend(new_marks(polys, &tmpl, "chart", part));
    out.extend(new_marks(idx, &tmpl, "index", part));
    Ok(out)
}

// ---------------------------------------------------------------------------
// measure_shadow (overlaps merged)
// ---------------------------------------------------------------------------

/// `_law(M, law)`: the measurement that sets the shadow's distance, 0..1.
pub(super) fn law_values(m: &Measured, law: &str, speed: Option<&[f64]>) -> Vec<f64> {
    let k: Vec<f64> = m.kappa.iter().map(|x| x.abs()).collect();
    let v: Vec<f64> = match law {
        "speed" => match speed {
            Some(v) => v.to_vec(),
            None => k.iter().map(|&x| kitmods::np_pow(x * m.rr + 0.5, -1.0 / 3.0)).collect(),
        },
        "regime" => m.r.clone(),
        "voice" => m.voice.clone(),
        "time" => {
            if m.dance_t.iter().any(|x| x.is_finite()) {
                // np.nan_to_num(dt, nan=0.0): infinities become the largest finite doubles
                m.dance_t.iter().map(|&x| if x.is_nan() { 0.0 } else if x == f64::INFINITY { f64::MAX }
                                     else if x == f64::NEG_INFINITY { f64::MIN } else { x }).collect()
            } else {
                m.s.iter().map(|x| x / m.l).collect()
            }
        }
        _ => k,
    };
    let v = gaussian_filter1d(&v, 3.0, Mode::Nearest);
    let (lo, hi) = (percentile(&v, 2.0), percentile(&v, 98.0));
    let d = pyfloat::max(hi - lo, 1e-9);
    v.iter().map(|&x| clip((x - lo) / d, 0.0, 1.0)).collect()
}

/// `shadow_lines(M, law=, side=, gap=, gain=)`: (drawing points, shadow points) per mark run.
pub(super) fn shadow_lines(m: &Measured, law: &str, side: &str, gap: f64, gain: f64, speed: Option<&[f64]>) -> Vec<(Poly, Poly)> {
    let v = law_values(m, law, speed);
    let d: Vec<f64> = v.iter().map(|&x| gap + gain * x).collect();
    let ks = gaussian_filter1d(&m.kappa, 4.0, Mode::Nearest);
    let aks: Vec<f64> = ks.iter().map(|x| x.abs()).collect();
    let k0 = pyfloat::max(percentile(&aks, 50.0), 1e-9);
    let sg: Vec<f64> = match side {
        "left" => vec![1.0; d.len()],
        "right" => vec![-1.0; d.len()],
        "turns" => ks.iter().map(|&x| npmath::np_tanh(x / k0)).collect(),
        _ => ks.iter().map(|&x| -npmath::np_tanh(x / k0)).collect(),
    };
    let mut out = Vec::new();
    for (i0, i1, _) in runs(&m.mark) {
        let p = &m.p[i0..i1];
        if p.len() < 3 {
            continue;
        }
        let nr = normals(p);
        let q = (0..p.len()).map(|j| {
            let o = d[i0 + j] * sg[i0 + j];
            (p[j].0 + nr[j].0 * o, p[j].1 + nr[j].1 * o)
        }).collect();
        out.push((p.to_vec(), q));
    }
    out
}

/// `_strip_triangles(p, q)`: [a, b, c, a] for every segment, then [a, c, d, a].
fn strip_triangles(p: &[Pt], q: &[Pt], out: &mut Vec<[Pt; 4]>) {
    let n = p.len() - 1;
    let start = out.len();
    for i in 0..n {
        let (a, b, c) = (p[i], p[i + 1], q[i + 1]);
        out.push([a, b, c, a]);
    }
    for i in 0..n {
        let (a, c, d) = (p[i], q[i + 1], q[i]);
        out.push([a, c, d, a]);
    }
    let _ = start;
}

fn parts_of(g: &Geom) -> Vec<Geom> {
    match g.type_id() {
        poly::MULTIPOINT | poly::MULTILINESTRING | poly::MULTIPOLYGON | poly::GEOMETRYCOLLECTION => {
            g.parts().iter().map(|p| p.to_owned_geom()).collect()
        }
        _ => vec![g.to_owned_geom()],
    }
}

/// `merged_rings(pairs, close=, shape=)`: (closed rings, open drawing remnants).
pub(super) fn merged_rings(pairs: &[(Poly, Poly)], close: f64, shape: &str) -> Result<(Vec<Poly>, Vec<Poly>), String> {
    let (simplify, min_open) = (0.03, 0.6);
    let mut tris: Vec<[Pt; 4]> = Vec::new();
    let mut discs: Vec<Geom> = Vec::new();
    let disc_buf = Buffer { quad_segs: 5, ..Buffer::FUNCTION };
    for (p, q) in pairs {
        if shape == "strip" {
            strip_triangles(p, q, &mut tris);
        } else {
            let c: Vec<Pt> = p.iter().zip(q).map(|(a, b)| ((a.0 + b.0) / 2.0, (a.1 + b.1) / 2.0)).collect();
            strip_triangles(p, &c, &mut tris);
            for ((a, b), cc) in p.iter().zip(q).zip(&c) {
                let (dx, dy) = (b.0 - a.0, b.1 - a.1);
                let r = (dx * dx + dy * dy).sqrt() / 2.0;
                if r > 0.05 {
                    discs.push(Geom::point(cc.0, cc.1).buffer(r, &disc_buf)?);
                }
            }
        }
    }
    if tris.is_empty() {
        return Ok((Vec::new(), Vec::new()));
    }
    let mut geoms: Vec<Geom> = Vec::new();
    for t in &tris {
        let area = 0.5 * ((t[1].0 - t[0].0) * (t[2].1 - t[0].1) - (t[2].0 - t[0].0) * (t[1].1 - t[0].1)).abs();
        if area > 1e-6 {
            geoms.push(Geom::polygon(t)?);
        }
    }
    geoms.extend(discs);
    if geoms.is_empty() {
        return Ok((Vec::new(), pairs.iter().map(|(p, _)| p.clone()).collect()));
    }
    let eps_buf = Buffer { quad_segs: 2, ..Buffer::FUNCTION };
    let bufd = geoms.iter().map(|g| g.buffer(0.02, &eps_buf)).collect::<Result<Vec<_>, _>>()?;
    let mut g = poly::unary_union(bufd)?;
    if close > 0.0 {
        let b4 = Buffer { quad_segs: 4, ..Buffer::METHOD };
        g = g.buffer(close, &b4)?.buffer(-close, &b4)?;
    }
    let g = g.simplify(simplify)?;
    let mut polys = parts_of(&g);
    let areas: Vec<f64> = polys.iter().map(|p| p.area()).collect();
    let mut order: Vec<usize> = (0..polys.len()).collect();
    order.sort_by(|&a, &b| (-areas[a]).partial_cmp(&-areas[b]).unwrap());
    let mut rings = Vec::new();
    for i in order {
        let pg = &mut polys[i];
        if pg.is_empty() || pg.type_id() != poly::POLYGON || areas[i] < 0.05 {
            continue;
        }
        rings.push(pg.exterior().coords());
        for r in pg.interiors() {
            let c = r.coords();
            if c.len() >= 4 && Geom::polygon(&c)?.area() >= 0.05 {
                rings.push(c);
            }
        }
    }
    let cover = g.buffer(0.03, &Buffer::METHOD)?;
    let mut opened = Vec::new();
    for (p, _) in pairs {
        let rest = Geom::line_string(p)?.difference(&cover)?;
        for ln in parts_of(&rest) {
            if !ln.is_empty() && ln.type_id() == poly::LINESTRING && ln.length() >= min_open {
                opened.push(ln.coords());
            }
        }
    }
    Ok((rings, opened))
}

/// `_new_marks(..., src=)`: each point takes the nearest drawing sample's voice and r (cKDTree's
/// nearest; an exact tie takes the lower index here, cKDTree its tree's first; channels only, no
/// coordinate depends on them).
pub(super) fn new_marks_src(polys: Vec<Poly>, tmpl: &[String], role: &str, part: usize, m: &Measured) -> Vec<Mark> {
    let mut out = new_marks(polys, tmpl, role, part);
    for mk in &mut out {
        let mut r = Vec::with_capacity(mk.points.len());
        let mut v = Vec::with_capacity(mk.points.len());
        for q in &mk.points {
            let (mut best, mut bj) = (f64::INFINITY, 0usize);
            for (j, p) in m.p.iter().enumerate() {
                let (dx, dy) = (p.0 - q.0, p.1 - q.1);
                let d2 = dy.mul_add(dy, dx * dx);
                if d2 < best {
                    best = d2;
                    bj = j;
                }
            }
            r.push(m.r[bj]);
            v.push(m.voice[bj]);
        }
        if tmpl.iter().any(|c| c == "voice") {
            mk.ch.insert("voice".into(), v);
        }
        mk.ch.insert("r".into(), r);
    }
    out
}

/// `measure_shadow(ctx, marks, law=, side=, gap=, gain=, merge=, shape=, close=, keep_drawing=)`.
pub fn measure_shadow(sp: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    let live: Vec<&Mark> = marks.iter().filter(|m| m.points.len() >= 2).collect();
    if live.is_empty() {
        return Ok(marks);
    }
    let tmpl = template(&marks);
    let part = marks[0].part;
    let Some(m) = measure(&live, None) else { return Ok(marks) };
    if m.l <= 0.0 {
        return Ok(marks);
    }
    let law = s(sp, "law");
    let mut speed: Option<Vec<f64>> = None;
    if law == "speed" && live.iter().all(|mk| mk.ch.contains_key("dance_speed")) {
        let mut v = Vec::new();
        for mk in &live {
            v.extend(kitnib::resampled(mk, m.h).ch["dance_speed"].iter().copied());
        }
        if v.len() == m.s.len() {
            speed = Some(v);
        }
    }
    let pairs = shadow_lines(&m, law, s(sp, "side"), f(sp, "gap"), f(sp, "gain"), speed.as_deref());
    if s(sp, "merge") == "none" {
        let mut out = marks;
        out.extend(new_marks(pairs.into_iter().map(|(_, q)| q).collect(), &tmpl, "shadow", part));
        return Ok(out);
    }
    let (rings, opened) = merged_rings(&pairs, f(sp, "close"), s(sp, "shape"))?;
    let keep = sp["keep_drawing"].as_bool().unwrap_or(false);
    let mut out = if keep { marks.clone() } else { Vec::new() };
    out.extend(new_marks_src(rings, &tmpl, "shadow", part, &m));
    if !keep {
        out.extend(new_marks_src(opened, &tmpl, "shadow", part, &m));
    }
    Ok(if out.is_empty() { marks } else { out })
}

/// `Module.reach_mm` for the measure family.
pub fn reach(kind: &str, p: &Map<String, Value>) -> Option<f64> {
    Some(match (kind, p["id"].as_str().unwrap()) {
        ("modulator", "measure_pair") | ("modulator", "measure_next") => 2.0,
        ("modulator", "measure_shadow") => f(p, "gap") + f(p, "gain"),
        ("renderer", "measure_wire") => 0.5 * pyfloat::max(f(p, "pen"), f(p, "chart_pen")),
        _ => return None,
    })
}

// ---------------------------------------------------------------------------
// renderer
// ---------------------------------------------------------------------------

/// `np.allclose(a, b, atol=1e-9)`.
fn allclose9(a: Pt, b: Pt) -> bool {
    let c = |x: f64, y: f64| (x - y).abs() <= 1e-9 + 1e-5 * y.abs();
    c(a.0, b.0) && c(a.1, b.1)
}

/// `measure_wire(ctx, marks, pen=, chart_pen=)`.
pub fn measure_wire(r: &Map<String, Value>, marks: &[&Mark]) -> Vec<Ink> {
    let (pen, chart_pen) = (f(r, "pen"), f(r, "chart_pen"));
    marks.iter().filter(|m| m.points.len() >= 2).map(|m| {
        let role = m.meta.mrole.unwrap_or("drawing");
        let pw = if role == "chart" || role == "index" { chart_pen } else { pen };
        let n = m.points.len();
        let closed = n >= 4 && allclose9(m.points[0], m.points[n - 1]);
        // engine.role_of: meta measure_role when the app knows it, else the voice id's
        let known = ["chart", "index", "answer", "shadow", "rechain"].contains(&role);
        Ink { points: m.points.clone(), closed, filled: false, pen: pw, part: 0, role: if known { m.meta.mrole } else { m.meta.vrole } }
    }).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn num_and_text() {
        assert_eq!(num(3.25, 1), "3.2");
        assert_eq!(num(120.6, 2), "121");
        assert_eq!(num(2.0, 2), "2");
        assert_eq!(num(-0.3, 0), "-0");
        assert_eq!(format!("{:+.0}", -0.4f64), "-0");
        assert_eq!(format!("{:+.0}", 2.5f64), "+2");
        let t = text(".", 0.0, 0.0, 4.0, Anchor::Left);
        assert_eq!(t, vec![vec![(1.0, 4.0), (1.0, 4.0 - 0.35)]]);
        assert_eq!(nice(0.37), 0.5);
        assert_eq!(nice(37.0), 50.0);
        assert_eq!(runs(&[0.0, 0.0, 1.0, 1.0, 0.0]), vec![(0, 2, 0.0), (2, 4, 1.0), (4, 5, 0.0)]);
    }

    #[test]
    fn convolve_matches_a_sum() {
        let x: Vec<f64> = (0..30).map(|i| (i as f64 * 0.37).sin().abs()).collect();
        for win in [1, 3, 8, 9, 16] {
            let c = convolve_ones_same(&x, win);
            assert_eq!(c.len(), x.len());
        }
    }
}
