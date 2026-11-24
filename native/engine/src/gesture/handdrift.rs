//! The frozen Hand Drift engine (`axibridge/sources/_hand_drift/` at research commit c897f28, and
//! `sources/hand_drift.py`), with Regimes off: grammar draws, the hybrid drift line, the line
//! grid, Douglas-Peucker at 0.01 mm and the fit-inside safety net.
//!
//! Every function names the Python it ports. Expressions keep Python's order of operations
//! (left to right, `x ** 2` as `x * x` where numpy squares an array, scalar `max`/`min` keeping
//! the first argument on ties), and every random draw happens where Python draws it.

use std::sync::Arc;

use crate::fasthash::FxHashMap;
use crate::geom::{Path, Pt};
use rayon::prelude::*;
use crate::geom::poly::{Geom, GeomLike, GeomOps};
use crate::pyfloat;

use super::npmath::{self, argpartition, asinh, hypot};
use super::nprandom::{Rng, SeedItem};

// grammar.py constants
const KAPPA_SCALE: f64 = 5.0;
const KNN: usize = 12;
const W_PREV2: f64 = 0.5;
const W_REM: f64 = 0.5;
const W_U: f64 = 0.5;
const U_SCALE: f64 = 0.25;
const PEN_PREV2: f64 = 2.0;
const JITTER_LEN: f64 = 0.08;
const JITTER_K: f64 = 0.05;
const JITTER_ANGLE: f64 = 0.05;
pub(crate) const MAX_TOKENS: usize = 200;
pub(crate) const P_FOLLOW: f64 = 0.9;
pub(crate) const MAX_RUN: usize = 1;
pub(crate) const END_FIT: f64 = 0.5;

pub const RESEARCH_SIZE: (f64, f64) = (1000.0, 1200.0);
pub const SIMPLIFY_MM: f64 = 0.01;

/// A token kind (and the START marker of the chain's context).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Start,
    Line,
    Arc,
    Clothoid,
    Corner,
}

impl Kind {
    pub fn parse(s: &str) -> Result<Kind, String> {
        Ok(match s {
            "START" => Kind::Start,
            "line" => Kind::Line,
            "arc" => Kind::Arc,
            "clothoid" => Kind::Clothoid,
            "corner" => Kind::Corner,
            _ => return Err(format!("unknown token kind {s:?}")),
        })
    }
    pub fn from_nx(code: f64) -> Result<Kind, String> {
        Ok(match code as i64 {
            0 => Kind::Line,
            1 => Kind::Arc,
            2 => Kind::Clothoid,
            3 => Kind::Corner,
            c => return Err(format!("unknown token code {c}")),
        })
    }
    pub fn is_seg(self) -> bool {
        matches!(self, Kind::Line | Kind::Arc | Kind::Clothoid)
    }
    fn slot(self) -> usize {
        self as usize
    }
}

/// A token: `[kind, l, k0, k1]` for a segment, `["corner", a]`, or `["START"]`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Tok {
    pub kind: Kind,
    /// l for a segment, the angle for a corner
    pub a: f64,
    pub k0: f64,
    pub k1: f64,
}

pub(crate) const START: Tok = Tok { kind: Kind::Start, a: 0.0, k0: 0.0, k1: 0.0 };

pub(crate) fn tok_seg(kind: Kind, l: f64, k0: f64, k1: f64) -> Tok {
    Tok { kind, a: l, k0, k1 }
}

pub(crate) fn tok_corner(a: f64) -> Tok {
    Tok { kind: Kind::Corner, a, k0: 0.0, k1: 0.0 }
}

/// A token from a kind and its params (1 for a corner, 3 for a segment, none for START).
pub fn tok_of(kind: Kind, par: &[f64]) -> Tok {
    match kind {
        Kind::Start => START,
        Kind::Corner => tok_corner(par[0]),
        k => tok_seg(k, par[0], par[1], par[2]),
    }
}

/// `stroke_length(toks)`: builtin `sum` of the segment lengths (CPython's compensated sum).
pub fn stroke_length(toks: &[Tok]) -> f64 {
    pyfloat::sum(toks.iter().filter(|t| t.kind != Kind::Corner).map(|t| t.a))
}

/// `end_heading(toks, heading)`.
pub fn end_heading(toks: &[Tok], heading: f64) -> f64 {
    let mut h = heading;
    for t in toks {
        h += if t.kind == Kind::Corner { t.a } else { 0.5 * (t.k0 + t.k1) * t.a };
    }
    h
}

/// The context scales a hand's features are divided by.
#[derive(Clone, Debug)]
pub struct Scale {
    pub angle: f64,
    pub logl: f64,
    pub ak: f64,
}

/// `_feat(tok, scale)`.
fn feat(t: &Tok, sc: &Scale) -> [f64; 3] {
    match t.kind {
        Kind::Start => [0.0, 0.0, 0.0],
        Kind::Corner => [t.a / sc.angle, 0.0, 0.0],
        _ => [
            libm_log(pyfloat::max(t.a, 1e-9)) / sc.logl,
            asinh(t.k0 / KAPPA_SCALE) / sc.ak,
            asinh(t.k1 / KAPPA_SCALE) / sc.ak,
        ],
    }
}

/// `_ctx(p2, p1, rem, u, scale)`: 8 numbers.
fn ctx(p2: &Tok, p1: &Tok, rem: f64, u: f64, sc: &Scale) -> [f64; 8] {
    let f1 = feat(p1, sc);
    let f2 = feat(p2, sc);
    let s2 = W_PREV2.sqrt();
    [
        f1[0], f1[1], f1[2],
        s2 * f2[0], s2 * f2[1], s2 * f2[2],
        W_REM.sqrt() * libm_log(pyfloat::max(rem, 1e-6)) / sc.logl,
        W_U.sqrt() * u / U_SCALE,
    ]
}

/// A pool of training transitions sharing the previous token's kind (`Grammar._pool`).
struct Pool {
    x: Vec<[f64; 8]>,
    p2: Vec<Kind>,
    nx: Vec<Kind>,
    par: Vec<Vec<f64>>,
    idx: Vec<usize>,
}

/// A learned hand (`_hand_drift/grammar.py: Grammar`), pools built.
pub struct Grammar {
    pub name: String,
    pub p1: Vec<Kind>,
    pub p2: Vec<Kind>,
    pub nx: Vec<Kind>,
    pub par: Vec<Vec<f64>>,
    pub sid: Vec<i64>,
    pub stroke_lengths: Vec<f64>,
    /// `Grammar.strokes`: the training strokes as token lists (the kit's hands; empty for the
    /// Hand Drift engine's own, which never read them)
    pub strokes: Vec<Vec<Tok>>,
    pub scale: Scale,
    /// per kind slot (line, arc, clothoid; 0.0 when the hand has none)
    pub spread: [f64; 5],
    pools: Vec<Option<Pool>>,
    kind_pools: Vec<Option<(Vec<[f64; 3]>, Vec<Vec<f64>>)>>,
}

/// The transition table as loaded: each column, one entry per record.
pub struct Table {
    pub p1: Vec<Kind>,
    pub p2: Vec<Kind>,
    pub f1: Vec<Vec<f64>>,
    pub f2: Vec<Vec<f64>>,
    pub nx: Vec<Kind>,
    pub par: Vec<Vec<f64>>,
    pub rem: Vec<f64>,
    pub u: Vec<f64>,
    pub sid: Vec<i64>,
}

impl Grammar {
    /// `Grammar(name, trans, stroke_lengths, scale, spread, kind_params).warm()`.
    pub fn new(name: &str, t: Table, stroke_lengths: Vec<f64>, scale: Scale, spread: [f64; 5],
               kind_params: [Vec<Vec<f64>>; 5]) -> Grammar {
        let mut pools = Vec::with_capacity(5);
        for k in [Kind::Start, Kind::Line, Kind::Arc, Kind::Clothoid, Kind::Corner] {
            let idx: Vec<usize> = (0..t.p1.len()).filter(|&i| t.p1[i] == k).collect();
            if idx.is_empty() {
                pools.push(None);
                continue;
            }
            let x = idx.iter().map(|&i| {
                let p2 = tok_of(t.p2[i], &t.f2[i]);
                let p1 = tok_of(k, &t.f1[i]);
                ctx(&p2, &p1, t.rem[i], t.u[i], &scale)
            }).collect();
            pools.push(Some(Pool {
                x,
                p2: idx.iter().map(|&i| t.p2[i]).collect(),
                nx: idx.iter().map(|&i| t.nx[i]).collect(),
                par: idx.iter().map(|&i| t.par[i].clone()).collect(),
                idx,
            }));
        }
        // indexed by Kind's slot (START's slot stays empty)
        let mut kind_pools = vec![None];
        for k in [Kind::Line, Kind::Arc, Kind::Clothoid, Kind::Corner] {
            let p = &kind_params[k.slot()];
            kind_pools.push(if p.is_empty() {
                None
            } else {
                Some((p.iter().map(|q| feat(&tok_of(k, q), &scale)).collect(), p.clone()))
            });
        }
        Grammar {
            name: name.to_string(),
            p1: t.p1,
            p2: t.p2,
            nx: t.nx,
            par: t.par,
            sid: t.sid,
            stroke_lengths,
            strokes: Vec::new(),
            scale,
            spread,
            pools,
            kind_pools,
        }
    }

    fn records(&self) -> usize {
        self.p1.len()
    }

    /// `Grammar.draw` (no kmatch / weights / dscale: the drift passes none).
    fn draw(&self, p2: &Tok, p1: &Tok, s: f64, length: f64, rng: &mut Rng, prev_rec: Option<usize>,
            p_follow: f64) -> (Kind, Vec<f64>, usize) {
        self.draw_knn(p2, p1, s, length, rng, prev_rec, p_follow, KNN, None)
    }

    /// `Grammar.draw(..., knn=, weights=)` (no kmatch / dscale): `weights(kinds, params)` re-weights
    /// the k nearest records (v6), and gates a followed record by one `random() < weight`.
    #[allow(clippy::too_many_arguments)]
    pub(crate) fn draw_knn(&self, p2: &Tok, p1: &Tok, s: f64, length: f64, rng: &mut Rng, prev_rec: Option<usize>,
                           p_follow: f64, knn: usize, weights: Option<&Weights>) -> (Kind, Vec<f64>, usize) {
        if let Some(pr) = prev_rec {
            if p_follow > 0.0 && rng.random() < p_follow {
                let j = pr + 1;
                if !self.sid.is_empty() && j < self.sid.len() && self.sid[j] == self.sid[pr] && self.p1[j] == p1.kind {
                    let ok = match weights {
                        None => true,
                        Some(w) => rng.random() < w(&[self.nx[j]], &[self.par[j].as_slice()])[0],
                    };
                    if ok {
                        let par = jitter(self, self.nx[j], &self.par[j], rng);
                        return (self.nx[j], par, j);
                    }
                }
            }
        }
        let (pool, p2, p1) = match &self.pools[p1.kind.slot()] {
            Some(p) => (p, *p2, *p1),
            None => (self.pools[Kind::Start.slot()].as_ref().expect("a hand has START records"), START, START),
        };
        let q = ctx(&p2, &p1, pyfloat::max(length - s, 1e-6), pyfloat::min(s / pyfloat::max(length, 1e-9), 1.0),
                    &self.scale);
        let d: Vec<f64> = pool.x.iter().zip(&pool.p2).map(|(row, &k2)| {
            let mut sq = [0.0; 8];
            for i in 0..8 {
                let v = row[i] - q[i];
                sq[i] = v * v;
            }
            npmath::sum(&sq) + PEN_PREV2 * if k2 != p2.kind { 1.0 } else { 0.0 }
        }).collect();
        let mut k = knn.min(d.len());
        let mut near = argpartition(&d, k - 1);
        let j = match weights {
            None => near[rng.integers(k as u64) as usize],
            Some(wf) => {
                let ask = |near: &[usize], k: usize| -> Vec<f64> {
                    let kinds: Vec<Kind> = near[..k].iter().map(|&i| pool.nx[i]).collect();
                    let pars: Vec<&[f64]> = near[..k].iter().map(|&i| pool.par[i].as_slice()).collect();
                    wf(&kinds, &pars)
                };
                let mut w = ask(&near, k);
                // `w.max() < 0.2` (numpy's max: a NaN wins)
                if arr_max(&w) < 0.2 && d.len() > k {
                    let k2 = (4 * k).min(d.len());
                    near = argpartition(&d, k2 - 1);
                    w = ask(&near, k2);
                    k = k2;
                }
                let sum = npmath::sum(&w);
                if sum > 0.0 {
                    let p: Vec<f64> = w.iter().map(|v| v / sum).collect();
                    near[rng.choice_p(&p)]
                } else {
                    near[rng.integers(k as u64) as usize]
                }
            }
        };
        let par = jitter(self, pool.nx[j], &pool.par[j], rng);
        (pool.nx[j], par, pool.idx[j])
    }
}

/// A `weights(kinds, params)` callback of `Grammar.draw`.
pub(crate) type Weights<'a> = dyn Fn(&[Kind], &[&[f64]]) -> Vec<f64> + 'a;

/// `np.max` of a non-empty array (NaN propagates).
fn arr_max(a: &[f64]) -> f64 {
    let mut m = a[0];
    for &v in &a[1..] {
        if v.is_nan() || m.is_nan() {
            return f64::NAN;
        }
        if v > m {
            m = v;
        }
    }
    m
}

/// `_jitter(g, kind, p, rng)`.
fn jitter(g: &Grammar, kind: Kind, p: &[f64], rng: &mut Rng) -> Vec<f64> {
    if kind == Kind::Corner {
        return vec![p[0] + rng.normal(0.0, JITTER_ANGLE)];
    }
    let l = p[0] * libm_exp(rng.normal(0.0, JITTER_LEN));
    let sk = JITTER_K * g.spread[kind.slot()];
    let (mut k0, mut k1) = (p[1], p[2]);
    match kind {
        Kind::Arc => {
            k0 += rng.normal(0.0, sk);
            k1 = k0;
        }
        Kind::Clothoid => {
            let a = k0 + rng.normal(0.0, sk);
            let b = k1 + rng.normal(0.0, sk);
            k0 = a;
            k1 = b;
        }
        _ => {
            k0 = 0.0;
            k1 = 0.0;
        }
    }
    vec![l, k0, k1]
}

/// `_nearest(g, kind, tok, scale)` with `scale is g.scale`.
fn nearest(g: &Grammar, kind: Kind, tok: &Tok) -> Option<Vec<f64>> {
    let (f, p) = g.kind_pools[kind.slot()].as_ref()?;
    let q = feat(tok, &g.scale);
    let mut best = 0usize;
    let mut bd = f64::INFINITY;
    for (i, row) in f.iter().enumerate() {
        let a = row[0] - q[0];
        let b = row[1] - q[1];
        let c = row[2] - q[2];
        let d = npmath::sum(&[a * a, b * b, c * c]);
        // np.argmin: the first minimum (NaN wins, as numpy's argmin does)
        if i == 0 || d < bd || (d.is_nan() && !bd.is_nan()) {
            best = i;
            bd = d;
        }
    }
    Some(p[best].clone())
}

/// `interp_params(kind, par, gA, gB, a)`.
fn interp_params(kind: Kind, par: Vec<f64>, gb: &Grammar, a: f64) -> Vec<f64> {
    if a <= 0.0 {
        return par;
    }
    let Some(nb) = nearest(gb, kind, &tok_of(kind, &par)) else { return par };
    if kind == Kind::Corner {
        return vec![(1.0 - a) * par[0] + a * nb[0]];
    }
    let l = libm_exp((1.0 - a) * libm_log(pyfloat::max(par[0], 1e-9)) + a * libm_log(pyfloat::max(nb[0], 1e-9)));
    let mut k0 = (1.0 - a) * par[1] + a * nb[1];
    let mut k1 = (1.0 - a) * par[2] + a * nb[2];
    if kind == Kind::Arc {
        k1 = k0;
    }
    if kind == Kind::Line {
        k0 = 0.0;
        k1 = 0.0;
    }
    vec![l, k0, k1]
}

/// `route_weights(u, k, plateau)`.
fn route_weights(u: f64, k: usize, plateau: f64) -> Vec<f64> {
    if k == 1 {
        return vec![1.0];
    }
    let x = clip(u, 0.0, 1.0) * (k - 1) as f64;
    let fl = x.floor();
    let i = if (k - 2) as f64 >= fl { fl } else { (k - 2) as f64 } as usize;
    let f = x - i as f64;
    let h = plateau * (k - 1) as f64 / 2.0;
    let f = clip((f - h) / pyfloat::max(1.0 - 2.0 * h, 1e-9), 0.0, 1.0);
    let mut w = vec![0.0; k];
    w[i] = 1.0 - f;
    w[i + 1] = f;
    w
}

/// `np.clip` of a scalar: `minimum(maximum(x, lo), hi)`.
fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    let m = if x >= lo || x.is_nan() { x } else { lo };
    if m <= hi || m.is_nan() { m } else { hi }
}

/// `HybridGrammar` (the `_hand_drift` copy): the parents speak token by token.
struct Hybrid<'a> {
    hands: &'a [Arc<Grammar>],
    interp: bool,
    offsets: Vec<usize>,
    total: f64,
    plateau: f64,
    s_offset: f64,
    log: Vec<(f64, usize)>,
}

impl Hybrid<'_> {
    fn w(&self, s: f64) -> Vec<f64> {
        let w = route_weights((self.s_offset + s) / self.total, self.hands.len(), self.plateau);
        let w: Vec<f64> = w.into_iter().map(|v| if v >= 0.0 || v.is_nan() { v } else { 0.0 }).collect();
        let sum = npmath::sum(&w);
        if sum > 0.0 {
            w.iter().map(|v| v / sum).collect()
        } else {
            let k = self.hands.len() as f64;
            let ones = vec![1.0 / k; self.hands.len()];
            let s1 = npmath::sum(&ones);
            ones.iter().map(|v| v / s1).collect()
        }
    }

    fn decode(&self, rec: Option<usize>) -> (Option<usize>, Option<usize>) {
        match rec {
            None => (None, None),
            Some(r) => {
                let h = self.offsets.partition_point(|&o| o <= r) - 1;
                (Some(h), Some(r - self.offsets[h]))
            }
        }
    }

    fn draw(&mut self, p2: &Tok, p1: &Tok, s: f64, length: f64, rng: &mut Rng, prev_rec: Option<usize>,
            p_follow: f64) -> (Kind, Vec<f64>, usize) {
        let w = self.w(s);
        let h = rng.choice_p(&w);
        let (ph, prec) = self.decode(prev_rec);
        let g = &self.hands[h];
        let same = ph == Some(h);
        let (kind, mut par, j) = g.draw(p2, p1, s, length, rng, if same { prec } else { None },
                                        if same { p_follow } else { 0.0 });
        if self.interp && self.hands.len() > 1 {
            let mut wo = w.clone();
            wo[h] = -1.0;
            let mut o = 0;
            for (i, &v) in wo.iter().enumerate() {
                if v > wo[o] {
                    o = i;
                }
            }
            let a = w[o] / pyfloat::max(w[o] + w[h], 1e-12);
            par = interp_params(kind, par, &self.hands[o], a);
        }
        self.log.push((self.s_offset + s, h));
        (kind, par, self.offsets[h] + j)
    }
}

/// `_continuity(prev, tok, lock_prev)` -> (the new prev if it changed, tok).
pub fn continuity(prev: &Tok, tok: Tok, lock_prev: bool) -> (Option<Tok>, Tok) {
    if matches!(prev.kind, Kind::Corner | Kind::Start) || tok.kind == Kind::Corner {
        return (None, tok);
    }
    let kj = prev.k1;
    let (kind, l, k0, k1) = (tok.kind, tok.a, tok.k0, tok.k1);
    if kind == Kind::Arc {
        if kj.abs() < 1e-9 {
            return (None, tok_seg(Kind::Clothoid, l, 0.0, k1));
        }
        let r = if k0.abs() > 1e-12 { clip(k0.abs() / kj.abs(), 0.25, 4.0) } else { 1.0 };
        return (None, tok_seg(Kind::Arc, l * r, kj, kj));
    }
    if kind == Kind::Line {
        if kj.abs() < 1e-9 {
            return (None, tok);
        }
        if prev.kind == Kind::Clothoid && !lock_prev {
            let pk = if prev.k0.abs() < 1e-9 { Kind::Line } else { Kind::Clothoid };
            return (Some(tok_seg(pk, prev.a, prev.k0, 0.0)), tok);
        }
        return (None, tok_seg(Kind::Clothoid, l, kj, 0.0));
    }
    (None, tok_seg(Kind::Clothoid, l, kj, k1))
}

/// `generate_tokens(gA, rng, length=, context=, p_follow=, end_fit=)` (max_run 1).
fn generate_tokens(g: &mut Hybrid, rng: &mut Rng, length: f64, context: Option<(Tok, Tok)>, p_follow: f64,
                   end_fit: f64) -> Vec<Tok> {
    generate_with(&mut |p2, p1, s, l, rng, rec, pf| g.draw(p2, p1, s, l, rng, rec, pf), rng, length, context, p_follow, end_fit,
                  MAX_TOKENS)
}

/// `generate_tokens(g, rng, length=, p_follow=, end_fit=)` on one plain `Grammar` (no context).
pub fn generate_tokens_fit(g: &Grammar, rng: &mut Rng, length: f64, p_follow: f64, end_fit: f64) -> Vec<Tok> {
    generate_with(&mut |p2, p1, s, l, rng, rec, pf| g.draw(p2, p1, s, l, rng, rec, pf), rng, length, None, p_follow, end_fit,
                  MAX_TOKENS)
}

/// `generate_tokens(g, rng, length=)` on one plain `Grammar` (restyle's call: no context, p_follow 0).
pub fn generate_tokens_plain(g: &Grammar, rng: &mut Rng, length: f64) -> Vec<Tok> {
    generate_with(&mut |p2, p1, s, l, rng, rec, pf| g.draw(p2, p1, s, l, rng, rec, pf), rng, length, None, 0.0, 0.0,
                  MAX_TOKENS)
}

/// `generate_tokens(g, rng, length=, context=, max_tokens=)` on one plain `Grammar` (the Hand
/// effect's chunked stroke: p_follow 0, no end fit, its own token cap).
pub fn generate_tokens_ctx(g: &Grammar, rng: &mut Rng, length: f64, context: Option<(Tok, Tok)>,
                           max_tokens: usize) -> Vec<Tok> {
    generate_with(&mut |p2, p1, s, l, rng, rec, pf| g.draw(p2, p1, s, l, rng, rec, pf), rng, length, context, 0.0, 0.0,
                  max_tokens)
}

type DrawFn<'a> = dyn FnMut(&Tok, &Tok, f64, f64, &mut Rng, Option<usize>, f64) -> (Kind, Vec<f64>, usize) + 'a;

fn generate_with(draw: &mut DrawFn, rng: &mut Rng, length: f64, context: Option<(Tok, Tok)>, p_follow: f64,
                 end_fit: f64, max_tokens: usize) -> Vec<Tok> {
    let (mut p2, mut p1) = context.unwrap_or((START, START));
    let mut toks: Vec<Tok> = Vec::new();
    let mut s = 0.0;
    let mut draws = 0;
    let mut rec: Option<usize> = None;
    let mut run = 0usize;
    while toks.len() < max_tokens && draws < 4 * max_tokens {
        draws += 1;
        let (kind, p, rec_) = draw(&p2, &p1, s, length, rng, rec, if run < MAX_RUN { p_follow } else { 0.0 });
        run = if rec.is_some_and(|r| rec_ == r + 1) { run + 1 } else { 0 };
        rec = Some(rec_);
        let tok = if kind == Kind::Corner { tok_corner(p[0]) } else { tok_seg(kind, p[0], p[1], p[2]) };
        if kind == Kind::Corner && toks.is_empty() && p1.kind == Kind::Start {
            continue;
        }
        if kind == Kind::Corner && toks.last().is_some_and(|t| t.kind == Kind::Corner) {
            continue;
        }
        let (newprev, tok) = continuity(&p1, tok, toks.is_empty());
        if let Some(np) = newprev {
            if let Some(last) = toks.last_mut() {
                *last = np;
            }
        }
        if tok.kind != Kind::Corner && s + tok.a >= length {
            let frac = pyfloat::max(length - s, 1e-9) / tok.a;
            if end_fit > 0.0 && frac < end_fit && toks.last().is_some_and(|t| t.kind.is_seg()) {
                let pv = *toks.last().unwrap();
                *toks.last_mut().unwrap() = tok_seg(pv.kind, pv.a + pyfloat::max(length - s, 0.0), pv.k0, pv.k1);
                break;
            }
            if frac >= 0.3 || toks.is_empty() {
                toks.push(tok_seg(tok.kind, tok.a * frac, tok.k0, tok.k0 + (tok.k1 - tok.k0) * frac));
            }
            break;
        }
        toks.push(tok);
        if tok.kind != Kind::Corner {
            s += tok.a;
        }
        p2 = if toks.len() >= 2 { toks[toks.len() - 2] } else { p1 };
        p1 = toks[toks.len() - 1];
    }
    while toks.last().is_some_and(|t| t.kind == Kind::Corner) {
        toks.pop();
    }
    toks
}

/// `integrate_kappa(breaks, kappas, step, start, heading)`.
fn integrate_kappa(breaks: &[f64], kappas: &[f64], step: f64, start: Pt, heading: f64) -> Vec<Pt> {
    let total = breaks[breaks.len() - 1];
    let n = ((total / step).ceil() as i64).max(1) as usize;
    let s = npmath::linspace(0.0, total, n + 1);
    let k = npmath::interp(&s, breaks, kappas);
    let ds: Vec<f64> = s.windows(2).map(|w| w[1] - w[0]).collect();
    let inc: Vec<f64> = (0..n).map(|i| 0.5 * (k[i + 1] + k[i]) * ds[i]).collect();
    let cs = npmath::cumsum(&inc);
    let mut theta = Vec::with_capacity(n + 1);
    theta.push(heading + 0.0);
    for c in &cs {
        theta.push(heading + c);
    }
    let mut out = Vec::with_capacity(n + 1);
    out.push(start);
    let (mut cx, mut cy) = (0.0, 0.0);
    for i in 0..n {
        let mid = 0.5 * (theta[i + 1] + theta[i]);
        let sx = pyfloat::cos(mid) * ds[i];
        let sy = pyfloat::sin(mid) * ds[i];
        cx = if i == 0 { sx } else { cx + sx };
        cy = if i == 0 { sy } else { cy + sy };
        out.push((start.0 + cx, start.1 + cy));
    }
    out
}

/// `tokens_to_points(toks, R, start, heading, step)`.
pub fn tokens_to_points(toks: &[Tok], r: f64, start: Pt, heading: f64, step: f64) -> Vec<Pt> {
    let mut pos = start;
    let mut h = heading;
    let mut out = vec![pos];
    let mut run: Vec<Tok> = Vec::new();
    let flush = |run: &mut Vec<Tok>, pos: &mut Pt, h: &mut f64, out: &mut Vec<Pt>| {
        if run.is_empty() {
            return;
        }
        let mut b = vec![0.0];
        let mut k = vec![run[0].k0 / r];
        for t in run.iter() {
            let last = b[b.len() - 1];
            b.push(last + t.a * r);
            k.push(t.k1 / r);
        }
        let pts = integrate_kappa(&b, &k, step, *pos, *h);
        out.extend_from_slice(&pts[1..]);
        *pos = pts[pts.len() - 1];
        let terms: Vec<f64> = (0..k.len() - 1).map(|i| 0.5 * (k[i + 1] + k[i]) * (b[i + 1] - b[i])).collect();
        *h += npmath::sum(&terms);
        run.clear();
    };
    for t in toks {
        if t.kind == Kind::Corner {
            flush(&mut run, &mut pos, &mut h, &mut out);
            h += t.a;
            continue;
        }
        run.push(*t);
    }
    flush(&mut run, &mut pos, &mut h, &mut out);
    out
}

/// Exact nearest-distance test against cKDTree's metric: `sqrt(fma(dy, dy, dx * dx)) < clear`
/// (the wheel computes the squared distance FMA-contracted: measured). Points go into cells at
/// least `clear` wide as the line grows, so a point within `clear` of a query is in one of the 9
/// cells around it; a query sees only the points before `cutoff` (Python's `drawn[:-24]`). Any
/// exact search gives cKDTree's answer here: only "is the nearest distance below clear" is read.
struct NearGrid {
    cell: f64,
    cells: FxHashMap<(i64, i64), Vec<u32>>,
}

impl NearGrid {
    fn new(clear: f64) -> NearGrid {
        NearGrid { cell: clear * 1.5, cells: FxHashMap::default() }
    }

    fn key(&self, p: Pt) -> (i64, i64) {
        ((p.0 / self.cell).floor() as i64, (p.1 / self.cell).floor() as i64)
    }

    fn add(&mut self, i: usize, p: Pt) {
        let k = self.key(p);
        self.cells.entry(k).or_default().push(i as u32);
    }

    fn within(&self, pts: &[Pt], cutoff: usize, q: Pt, clear: f64) -> bool {
        let (cx, cy) = self.key(q);
        for gy in cy - 1..=cy + 1 {
            for gx in cx - 1..=cx + 1 {
                let Some(c) = self.cells.get(&(gx, gy)) else { continue };
                for &i in c {
                    if i as usize >= cutoff {
                        continue;
                    }
                    let p = pts[i as usize];
                    let dx = q.0 - p.0;
                    let dy = q.1 - p.1;
                    if dy.mul_add(dy, dx * dx).sqrt() < clear {
                        return true;
                    }
                }
            }
        }
        false
    }
}

/// `drift_line(hands, rng, total=, mode=, size=, plateau=, context=)` -> the line's points.
pub fn drift_line(hands: &[Arc<Grammar>], rng: &mut Rng, total: f64, interp: bool, size: (f64, f64), plateau: f64,
              chain: bool) -> Vec<Pt> {
    drift_line_full(hands, rng, total, interp, size, plateau, chain).points
}

/// A drift line with what the kit's voices read of its stroke meta.
pub struct DriftLine {
    pub points: Vec<Pt>,
    /// `meta["tokens"]`: the chosen chunks' tokens, in order
    pub tokens: Vec<Tok>,
    /// `meta["hand_log"]`: (s in R units, hand index) of the chosen chunks
    pub hand_log: Vec<(f64, usize)>,
    /// `meta["ref_length"]`
    pub r: f64,
}

/// [`drift_line`] with its tokens, hand log and reference length.
pub fn drift_line_full(hands: &[Arc<Grammar>], rng: &mut Rng, total: f64, interp: bool, size: (f64, f64), plateau: f64,
              chain: bool) -> DriftLine {
    let k = hands.len();
    let margin = 40.0;
    let kk = 8;
    let _ = rng.integers(1 << 30);
    let mut offsets = vec![0usize];
    for g in hands {
        let last = offsets[offsets.len() - 1];
        offsets.push(last + g.records());
    }
    let mut hy = Hybrid { hands, interp, offsets, total, plateau, s_offset: 0.0, log: Vec::new() };
    let (w, h) = size;
    let r = 0.95 * hypot(w - 2.0 * margin, h - 2.0 * margin);
    let step = 1.0;
    let lo = (margin, margin);
    let hi = (w - margin, h - margin);
    let u0 = rng.uniform(0.3, 0.7);
    let u1 = rng.uniform(0.3, 0.7);
    let mut pos = (lo.0 + (hi.0 - lo.0) * u0, lo.1 + (hi.1 - lo.1) * u1);
    let mut heading = rng.uniform(0.0, 2.0 * std::f64::consts::PI);
    let mut toks: Vec<Tok> = Vec::new();
    let mut pts: Vec<Pt> = vec![pos];
    let mut hand_log: Vec<(f64, usize)> = Vec::new();
    let mut s_done = 0.0;
    let clear = 6.0;
    let mut grid = NearGrid::new(clear);
    grid.add(0, pos);
    let centre = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
    while s_done < total - 1e-6 {
        let wn = route_weights(s_done / total, k, plateau);
        let gh = &hands[rng.choice_p(&wn)];
        let ls: &[f64] = if gh.stroke_lengths.is_empty() { &[0.1] } else { &gh.stroke_lengths };
        let pick = ls[rng.integers(ls.len() as u64) as usize];
        let mut l = pyfloat::min(pick, total - s_done);
        l = pyfloat::max(l, 1e-3);
        let context = if !toks.is_empty() && chain {
            Some((if toks.len() >= 2 { toks[toks.len() - 2] } else { START }, toks[toks.len() - 1]))
        } else {
            None
        };
        let cut = (4.0 * clear / step) as usize;
        let tree = pts.len() as f64 > 8.0 * clear / step;
        let cutoff = pts.len().saturating_sub(cut); // only read when `tree` holds, where it cannot underflow; saturating so a short drawing does not panic in debug builds
        let mut best: Option<(f64, Vec<Tok>, Vec<Pt>, Vec<(f64, usize)>)> = None;
        for _ in 0..kk {
            hy.s_offset = s_done;
            hy.log.clear();
            let mut c = generate_tokens(&mut hy, rng, l, context, P_FOLLOW, END_FIT);
            if c.is_empty() {
                continue;
            }
            if !chain && !toks.is_empty() && toks[toks.len() - 1].kind.is_seg() && c[0].kind.is_seg() {
                let (_, first) = continuity(&toks[toks.len() - 1], c[0], true);
                c[0] = first;
            }
            let p = tokens_to_points(&c, r, pos, heading, step);
            let mut over = Vec::with_capacity(2 * p.len());
            for q in &p {
                over.push(max0(lo.0 - q.0) + max0(q.0 - hi.0));
                over.push(max0(lo.1 - q.1) + max0(q.1 - hi.1));
            }
            let out = npmath::sum(&over) / r;
            let crowd = if tree {
                p.iter().filter(|&&q| grid.within(&pts, cutoff, q, clear)).count() as f64 / p.len() as f64
            } else {
                0.0
            };
            let e = p[p.len() - 1];
            let (dx, dy) = (e.0 - centre.0, e.1 - centre.1);
            let pull = (dx * dx + dy * dy).sqrt() / r;
            let score = 50.0 * out + 2.0 * crowd + 0.3 * pull + 0.05 * rng.random();
            if best.as_ref().is_none_or(|b| score < b.0) {
                best = Some((score, c, p, hy.log.clone()));
            }
        }
        let Some((_, c, p, lg)) = best else { break };
        hand_log.extend(lg);
        toks.extend_from_slice(&c);
        for &q in &p[1..] {
            grid.add(pts.len(), q);
            pts.push(q);
        }
        heading = end_heading(&c, heading);
        pos = p[p.len() - 1];
        s_done += stroke_length(&c);
    }
    DriftLine { points: pts, tokens: toks, hand_log, r }
}

/// `np.clip(x, 0, None)` = `np.maximum(x, 0)` (keeps x on ties, as numpy does).
#[inline]
fn max0(x: f64) -> f64 {
    if x >= 0.0 || x.is_nan() { x } else { 0.0 }
}

/// The Hand Drift params a regimes-off drawing reads (`HandDriftParams`, validated).
#[derive(Clone, Debug)]
pub struct Params {
    pub route: Vec<String>,
    pub plateau: f64,
    pub interp: bool,
    pub chain: bool,
    pub length: f64,
    pub lines: usize,
    pub route_per_line: String,
    pub pen: f64,
    pub width: f64,
    pub height: f64,
    pub seed: i64,
    /// Regimes timing / field (None = off: wire)
    pub regimes: Option<super::prosody::Regimes>,
}

/// `_ink_reach(params)`: how far ink can spread from a centreline (the frame inset).
fn ink_reach(p: &Params) -> f64 {
    match &p.regimes {
        Some(r) if r.amount > 0.0 => {
            let timing = r.kind == "timing";
            let mass = r.mass_width * if timing { 1.6 } else { 1.0 };
            let jitter = if timing { 3.0 * p.pen } else { 0.0 };
            0.5 * pyfloat::max(mass, r.nib_width) + 0.5 * p.pen + jitter
        }
        _ => 0.5 * p.pen,
    }
}

/// `line_routes(params)`.
fn line_routes(p: &Params) -> Vec<Vec<String>> {
    let route = &p.route;
    let k = route.len();
    (0..p.lines).map(|i| match p.route_per_line.as_str() {
        "each" => vec![route[i % k].clone()],
        "rotate" => {
            let j = i % k;
            route[j..].iter().chain(&route[..j]).cloned().collect()
        }
        "shuffle" if i > 0 => {
            let perm = Rng::from_items(&[SeedItem::Int(p.seed as u128), SeedItem::Int(i as u128), SeedItem::Int(1)])
                .permutation(k);
            perm.iter().map(|&j| route[j].clone()).collect()
        }
        _ => route.clone(),
    }).collect()
}

/// `_grid(n, frame, boxes)`: (cols, rows, common scale).
fn grid(n: usize, frame: (f64, f64), boxes: &[(f64, f64)]) -> (usize, usize, f64) {
    let (w, h) = frame;
    let mut best: Option<(usize, usize, f64)> = None;
    for cols in 1..=n {
        let rows = n.div_ceil(cols);
        let cw = w / cols as f64;
        let ch = h / rows as f64;
        let mut s = f64::NAN;
        for (i, &(bw, bh)) in boxes.iter().enumerate() {
            let v = pyfloat::min(cw / pyfloat::max(bw, 1e-9), ch / pyfloat::max(bh, 1e-9));
            s = if i == 0 { v } else { pyfloat::min(s, v) };
        }
        if best.is_none_or(|b| s > b.2 + 1e-12) {
            best = Some((cols, rows, s));
        }
    }
    best.expect("at least one line")
}

/// `drift_centrelines(params, load_hand=...)`: every line grown, then fitted into its grid cell.
pub fn drift_centrelines(p: &Params, load: &dyn Fn(&str) -> Result<Arc<Grammar>, String>) -> Result<Vec<Vec<Pt>>, String> {
    let routes = line_routes(p);
    let grams: Vec<Vec<Arc<Grammar>>> = routes.iter()
        .map(|route| route.iter().map(|h| load(h)).collect::<Result<_, _>>())
        .collect::<Result<_, _>>()?;
    // each line has its own generator (seed + i): grown in parallel, kept in line order
    let raw: Vec<Vec<Pt>> = grams.par_iter().enumerate().map(|(i, g)| {
        let mut rng = Rng::from_int((p.seed + i as i64) as u128);
        drift_line(g, &mut rng, p.length, p.interp, RESEARCH_SIZE, p.plateau, p.chain)
    }).collect();
    let inset = ink_reach(p);
    let w = pyfloat::max(p.width - 2.0 * inset, 1.0);
    let hh = pyfloat::max(p.height - 2.0 * inset, 1.0);
    let bounds: Vec<((f64, f64), (f64, f64))> = raw.iter().map(|q| {
        let mut lo = q[0];
        let mut hi = q[0];
        for &(x, y) in q.iter().skip(1) {
            lo.0 = np_min(lo.0, x);
            lo.1 = np_min(lo.1, y);
            hi.0 = np_max(hi.0, x);
            hi.1 = np_max(hi.1, y);
        }
        (lo, hi)
    }).collect();
    let boxes: Vec<(f64, f64)> = bounds.iter().map(|(lo, hi)| (hi.0 - lo.0, hi.1 - lo.1)).collect();
    let (cols, rows, s) = grid(raw.len(), (w, hh), &boxes);
    let cw = w / cols as f64;
    let ch = hh / rows as f64;
    Ok(raw.iter().zip(&bounds).enumerate().map(|(i, (q, (lo, hi)))| {
        let (r, c) = (i / cols, i % cols);
        let centre = (inset + (c as f64 + 0.5) * cw, inset + (r as f64 + 0.5) * ch);
        let mid = ((lo.0 + hi.0) / 2.0, (lo.1 + hi.1) / 2.0);
        q.iter().map(|&(x, y)| ((x - mid.0) * s + centre.0, (y - mid.1) * s + centre.1)).collect()
    }).collect())
}

/// numpy's `min` / `max` reductions on finite values (the value is what matters).
#[inline]
fn np_min(a: f64, b: f64) -> f64 {
    if b < a { b } else { a }
}

#[inline]
fn np_max(a: f64, b: f64) -> f64 {
    if b > a { b } else { a }
}

/// `_simplified(paths)`: Douglas-Peucker at 0.01 mm through GEOS (`shapely.simplify`,
/// preserve_topology=False); a result under 2 points keeps the original.
fn simplified(paths: &[Vec<Pt>]) -> Result<Vec<Vec<Pt>>, String> {
    let mut out = Vec::new();
    for p in paths.iter().filter(|p| p.len() >= 2) {
        let g = Geom::line_string(p)?.simplify_dp(SIMPLIFY_MM)?;
        let c = g.coords();
        out.push(if c.len() >= 2 { c } else { p.clone() });
    }
    Ok(out)
}

/// `hand_drift._fit_inside(paths, width, height)`.
pub fn fit_inside(paths: Vec<Path>, width: f64, height: f64) -> Vec<Path> {
    let xs = paths.iter().flat_map(|p| p.points.iter().map(|q| q.0));
    let ys = paths.iter().flat_map(|p| p.points.iter().map(|q| q.1));
    let (mut lo_x, mut hi_x, mut lo_y, mut hi_y) = (f64::NAN, f64::NAN, f64::NAN, f64::NAN);
    let mut any = false;
    for (x, y) in xs.zip(ys) {
        if !any {
            (lo_x, hi_x, lo_y, hi_y) = (x, x, y, y);
            any = true;
        } else {
            lo_x = pyfloat::min(lo_x, x);
            hi_x = pyfloat::max(hi_x, x);
            lo_y = pyfloat::min(lo_y, y);
            hi_y = pyfloat::max(hi_y, y);
        }
    }
    if !any || (lo_x >= 0.0 && lo_y >= 0.0 && hi_x <= width && hi_y <= height) {
        return paths;
    }
    let (cx, cy) = (width / 2.0, height / 2.0);
    let ax = pyfloat::max(pyfloat::max(cx - lo_x, hi_x - cx), 1e-9);
    let ay = pyfloat::max(pyfloat::max(cy - lo_y, hi_y - cy), 1e-9);
    let k = pyfloat::min(pyfloat::min(1.0, cx / ax), cy / ay) * (1.0 - 1e-9);
    paths.into_iter().map(|p| {
        let mut pts: Vec<Pt> = p.points.iter().map(|&(x, y)| (cx + (x - cx) * k, cy + (y - cy) * k)).collect();
        if p.filled {
            let n = pts.len();
            pts[n - 1] = pts[0];
        }
        Path::new(pts, p.filled)
    }).collect()
}

/// `hand_drift._closed(ring)`: closed exactly.
fn closed(ring: &[Pt]) -> Vec<Pt> {
    let mut pts = ring.to_vec();
    if pts[0] != pts[pts.len() - 1] {
        pts.push(pts[0]);
    }
    let n = pts.len();
    pts[n - 1] = pts[0];
    pts
}

/// `render_paths(params)`: the wire lines (Regimes off), or each line's regime stroke inked in
/// its nib style (outline rings filled, every other pass open), simplified and fitted.
pub fn render(p: &Params, load: &dyn Fn(&str) -> Result<Arc<Grammar>, String>,
              timing: &dyn Fn() -> Result<Arc<super::prosody::Timing>, String>) -> Result<Vec<Path>, String> {
    let lines = drift_centrelines(p, load)?;
    let Some(rg) = &p.regimes else {
        let paths = simplified(&lines)?.into_iter().map(Path::open).collect();
        return Ok(fit_inside(paths, p.width, p.height));
    };
    let strokes = super::prosody::strokes(rg, p.pen, p.width, p.height, p.seed, &lines, timing)?;
    // each line is one mark, inked independently (Python: a thread per line, kept in order)
    let per: Vec<Result<Vec<Path>, String>> = strokes.par_iter().map(|st| {
        let (rings, rest) = super::penrender::ink(std::slice::from_ref(st), &rg.ink, p.pen)?;
        let rings: Vec<Vec<Pt>> = rings.into_iter().filter(|r| r.len() >= 4).collect();
        let mut out = Vec::new();
        for (full, r) in rings.iter().zip(simplified(&rings)?) {
            let ring = if r.len() >= 4 { r } else { full.clone() };
            if ring.len() >= 4 {
                out.push(Path::new(closed(&ring), true));
            }
        }
        for q in simplified(&rest)? {
            if q.len() >= 2 {
                out.push(Path::open(q));
            }
        }
        Ok(out)
    }).collect();
    let mut paths = Vec::new();
    for r in per {
        paths.extend(r?);
    }
    Ok(fit_inside(paths, p.width, p.height))
}

extern "C" {
    #[link_name = "log"]
    fn c_log(x: f64) -> f64;
    #[link_name = "exp"]
    fn c_exp(x: f64) -> f64;
}

#[inline(never)]
pub(crate) fn libm_log(x: f64) -> f64 {
    unsafe { c_log(x) }
}

#[inline(never)]
pub(crate) fn libm_exp(x: f64) -> f64 {
    unsafe { c_exp(x) }
}
