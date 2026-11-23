//! The kit's prosody thread (`_gesture_studies/kit/prosody_modulators.py` and
//! `prosody_arrangers.answer_mark`, research commit c712045): the `prosody` modulator (events
//! heard on the line, a rhythm deciding which carry stress, the stress written as `emphasis` /
//! r / W / M), and the re-deciding of a mark's stresses against other voices (`answer_mark`, which
//! `dev_chorus` uses). Plus the two numpy / scipy pieces it needs: `scipy.signal.find_peaks` with
//! `height` and `distance`, and numpy's default (quicksort) `argsort`.
//!
//! `meta["prosody"]` is carried on the mark ([`ProsodyMeta`]) exactly as Python writes it: events
//! and length ROUNDED to 3 decimals, because `answer_mark` re-decides from those rounded values.

use std::sync::Arc;

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::kit::Mark;
use super::kitnib::{arclength, length, resampled};
use super::npmath::{self, interp};
use super::regime::{self, maximum, minimum};
use super::scipy::{self, Mode};

const PI: f64 = std::f64::consts::PI;
pub const STEP: f64 = 0.4;
const MERGE: f64 = 3.0;
pub const KINDS: [&str; 6] = ["switch", "corner", "kappa", "inflection", "token", "tempo"];
const SILENT: f64 = 0.15;

fn f(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

/// `np.clip` of a scalar.
pub fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    minimum(maximum(x, lo), hi)
}

// ---------------------------------------------------------------------------
// numpy argsort (default kind) and scipy find_peaks
// ---------------------------------------------------------------------------

/// numpy's float `less` (NaNs sort last).
fn less(a: f64, b: f64) -> bool {
    a < b || (b.is_nan() && !a.is_nan())
}

/// numpy's `aheapsort_` on `tosort[lo..=hi]` (1-based heap inside).
fn aheapsort(v: &[f64], a: &mut [usize]) {
    let mut n = a.len();
    // a[k - 1] is the 1-based a[k]
    let get = |a: &[usize], k: usize| a[k - 1];
    let mut l = n >> 1;
    while l > 0 {
        let tmp = get(a, l);
        let (mut i, mut j) = (l, l << 1);
        while j <= n {
            if j < n && less(v[get(a, j)], v[get(a, j + 1)]) {
                j += 1;
            }
            if less(v[tmp], v[get(a, j)]) {
                a[i - 1] = get(a, j);
                i = j;
                j += j;
            } else {
                break;
            }
        }
        a[i - 1] = tmp;
        l -= 1;
    }
    while n > 1 {
        let tmp = get(a, n);
        a[n - 1] = get(a, 1);
        n -= 1;
        let (mut i, mut j) = (1, 2);
        while j <= n {
            if j < n && less(v[get(a, j)], v[get(a, j + 1)]) {
                j += 1;
            }
            if less(v[tmp], v[get(a, j)]) {
                a[i - 1] = get(a, j);
                i = j;
                j += j;
            } else {
                break;
            }
        }
        a[i - 1] = tmp;
    }
}

/// `np.argsort(v)` (kind "quicksort": numpy's introsort `aquicksort_`, SMALL_QUICKSORT 15, median
/// of 3, heapsort past depth 2 * msb(n)). Not stable: its tie order is numpy's (measured: 0 of 4,000
/// tie-heavy arrays differ).
pub fn argsort_quick(v: &[f64]) -> Vec<usize> {
    let num = v.len();
    let mut t: Vec<usize> = (0..num).collect();
    if num <= 1 {
        return t;
    }
    let mut stack: Vec<(usize, usize, i64)> = Vec::new();
    let (mut pl, mut pr) = (0usize, num - 1);
    let mut cdepth: i64 = (usize::BITS - 1 - num.leading_zeros()) as i64 * 2;
    loop {
        let mut heaped = false;
        if cdepth < 0 {
            aheapsort(v, &mut t[pl..=pr]);
            heaped = true;
        } else {
            while pr - pl > 15 {
                let pm = pl + ((pr - pl) >> 1);
                if less(v[t[pm]], v[t[pl]]) {
                    t.swap(pm, pl);
                }
                if less(v[t[pr]], v[t[pm]]) {
                    t.swap(pr, pm);
                }
                if less(v[t[pm]], v[t[pl]]) {
                    t.swap(pm, pl);
                }
                let vp = v[t[pm]];
                let mut pi = pl;
                let mut pj = pr - 1;
                t.swap(pm, pj);
                loop {
                    pi += 1;
                    while less(v[t[pi]], vp) {
                        pi += 1;
                    }
                    pj -= 1;
                    while less(vp, v[t[pj]]) {
                        pj -= 1;
                    }
                    if pi >= pj {
                        break;
                    }
                    t.swap(pi, pj);
                }
                let pk = pr - 1;
                t.swap(pi, pk);
                cdepth -= 1;
                if pi - pl < pr - pi {
                    stack.push((pi + 1, pr, cdepth));
                    pr = pi - 1;
                } else {
                    stack.push((pl, pi - 1, cdepth));
                    pl = pi + 1;
                }
                if cdepth < 0 {
                    break;
                }
            }
        }
        if !heaped && cdepth >= 0 {
            for pi in pl + 1..=pr {
                let vi = t[pi];
                let vp = v[vi];
                let mut pj = pi;
                while pj > pl && less(vp, v[t[pj - 1]]) {
                    t[pj] = t[pj - 1];
                    pj -= 1;
                }
                t[pj] = vi;
            }
        } else if !heaped {
            // the depth ran out inside the partition loop: the C loop re-tests at its top
            continue;
        }
        match stack.pop() {
            None => break,
            Some((a, b, d)) => {
                pl = a;
                pr = b;
                cdepth = d;
            }
        }
    }
    t
}

/// `scipy.signal.find_peaks(x, height=height, distance=distance)`: the peak indices.
/// `_local_maxima_1d` (plateau midpoints), `height` as `x[peak] >= height`, then
/// `_select_by_peak_distance` over `np.argsort(x[peaks])` (numpy's default sort).
pub fn find_peaks(x: &[f64], height: Option<f64>, distance: Option<usize>) -> Vec<usize> {
    let n = x.len();
    let mut peaks = Vec::new();
    if n >= 3 {
        let (mut i, i_max) = (1usize, n - 1);
        while i < i_max {
            if x[i - 1] < x[i] {
                let mut ia = i + 1;
                while ia < i_max && x[ia] == x[i] {
                    ia += 1;
                }
                if x[ia] < x[i] {
                    peaks.push((i + ia - 1) / 2);
                    i = ia;
                }
            }
            i += 1;
        }
    }
    if let Some(h) = height {
        peaks.retain(|&p| h <= x[p]);
    }
    if let Some(d) = distance {
        let m = peaks.len();
        let pri: Vec<f64> = peaks.iter().map(|&p| x[p]).collect();
        let order = argsort_quick(&pri);
        let mut keep = vec![true; m];
        for i in (0..m).rev() {
            let j = order[i];
            if !keep[j] {
                continue;
            }
            let mut k = j as i64 - 1;
            while k >= 0 && peaks[j] - peaks[k as usize] < d {
                keep[k as usize] = false;
                k -= 1;
            }
            let mut k = j + 1;
            while k < m && peaks[k] - peaks[j] < d {
                keep[k] = false;
                k += 1;
            }
        }
        peaks = peaks.into_iter().zip(keep).filter(|(_, k)| *k).map(|(p, _)| p).collect();
    }
    peaks
}

/// `np.arange(start, stop, step)` for floats: `ceil((stop - start) / step)` values, the first two
/// `start` and `start + step`, the rest `start + i * ((start + step) - start)` (numpy's fill),
/// FMA-contracted in the wheel (measured: `fma(i, delta, start)` 0 of 20,000 arrays differ; both
/// plain forms miss most of them).
pub fn arange(start: f64, stop: f64, step: f64) -> Vec<f64> {
    let n = ((stop - start) / step).ceil();
    if !(n > 0.0) {
        return Vec::new();
    }
    let n = n as usize;
    let next = start + step;
    let delta = next - start;
    (0..n).map(|i| match i {
        0 => start,
        1 => next,
        _ => (i as f64).mul_add(delta, start),
    }).collect()
}

// ---------------------------------------------------------------------------
// hearing the line
// ---------------------------------------------------------------------------

/// An event: (s mm, salience, kinds sorted).
pub type Event = (f64, f64, Vec<&'static str>);

fn kind_of(k: &str) -> &'static str {
    KINDS.iter().find(|x| **x == k).copied().unwrap_or("switch")
}

/// `np.gradient(points, axis=0)` -> `np.unwrap(np.arctan2(ty, tx))`.
pub fn theta(p: &[Pt]) -> Vec<f64> {
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    let (gx, gy) = (npmath::gradient(&xs), npmath::gradient(&ys));
    npmath::unwrap(&gx.iter().zip(&gy).map(|(&x, &y)| regime::libm_atan2(y, x)).collect::<Vec<_>>())
}

fn interp1(x: f64, xp: &[f64], fp: &[f64]) -> f64 {
    interp(&[x], xp, fp)[0]
}

/// `np.signbit(a[1:]) != np.signbit(a[:-1])` indices.
pub fn sign_changes(a: &[f64]) -> Vec<usize> {
    (0..a.len().saturating_sub(1)).filter(|&i| a[i + 1].is_sign_negative() != a[i].is_sign_negative()).collect()
}

/// `line_events(mark, listen, step)`.
pub fn line_events(m: &Mark, listen: &[&str], step: f64) -> Vec<Event> {
    let n = m.points.len();
    if n < 8 {
        return Vec::new();
    }
    let s = arclength(&m.points);
    let th = theta(&m.points);
    let mut raw: Vec<(f64, f64, &'static str)> = Vec::new();
    let d = |mm: f64| -> usize { pyfloat::round(mm / step).max(1) as usize };
    let has = |k: &str| listen.contains(&k);
    if has("corner") {
        let w = 2.5;
        let sp: Vec<f64> = s.iter().map(|v| v + w).collect();
        let sm: Vec<f64> = s.iter().map(|v| v - w).collect();
        let (a, b) = (interp(&sp, &s, &th), interp(&sm, &s, &th));
        let t: Vec<f64> = a.iter().zip(&b).map(|(x, y)| (x - y).abs()).collect();
        for i in find_peaks(&t, Some(0.6), Some(d(4.0))) {
            raw.push((s[i], clip(t[i] / (0.75 * PI), 0.2, 1.0), "corner"));
        }
    }
    if has("kappa") || has("inflection") {
        let g: Vec<f64> = npmath::gradient(&th).iter().map(|v| v / step).collect();
        if has("kappa") {
            let k1 = scipy::gaussian_filter1d(&g, 1.5 / step, Mode::Nearest);
            let a: Vec<f64> = k1.iter().map(|v| v.abs()).collect();
            let hi = npmath::percentile(&a, 99.0) + 1e-9;
            for i in find_peaks(&a, Some(npmath::percentile(&a, 90.0)), Some(d(6.0))) {
                raw.push((s[i], clip(0.8 * a[i] / hi, 0.1, 0.8), "kappa"));
            }
        }
        if has("inflection") {
            let k3 = scipy::gaussian_filter1d(&g, 3.0 / step, Mode::Nearest);
            for i in sign_changes(&k3) {
                let left = (th[i] - interp1(s[i] - 5.0, &s, &th)).abs();
                let right = (interp1(s[i] + 5.0, &s, &th) - th[i]).abs();
                let mm = pyfloat::min(left, right);
                if mm > 0.25 {
                    raw.push((s[i], 0.5 * pyfloat::min(1.0, mm / 0.8), "inflection"));
                }
            }
        }
    }
    if has("switch") {
        if let Some(vc) = m.ch.get("voice") {
            let v: Vec<f64> = vc.iter().map(|x| x.round_ties_even()).collect();
            let sw: Vec<usize> = (0..v.len() - 1).filter(|&i| v[i + 1] - v[i] != 0.0).map(|i| i + 1).collect();
            for (k, &i) in sw.iter().enumerate() {
                let b = if k + 1 < sw.len() { s[sw[k + 1]] } else { s[n - 1] };
                raw.push((s[i], 0.5 + 0.5 * pyfloat::min(1.0, (b - s[i]) / 40.0), "switch"));
            }
        }
    }
    if has("token") {
        if let Some(tc) = m.ch.get("token") {
            let tk: Vec<f64> = tc.iter().map(|x| x.round_ties_even()).collect();
            let turn = m.ch.get("tok_turn").cloned().unwrap_or_else(|| vec![0.0; n]);
            for i in (0..n - 1).filter(|&i| tk[i + 1] - tk[i] != 0.0) {
                raw.push((s[i + 1], 0.3 + 0.5 * pyfloat::min(1.0, turn[i + 1] / PI), "token"));
            }
        }
    }
    if has("tempo") {
        if let Some(dt) = m.ch.get("dance_t") {
            let g: Vec<f64> = npmath::gradient(dt).iter().map(|v| v.abs() / step).collect();
            let dw = scipy::gaussian_filter1d(&g, 1.0 / step, Mode::Nearest);
            let md = npmath::median(&dw) + 1e-12;
            let ratio: Vec<f64> = dw.iter().map(|v| v / md).collect();
            for i in find_peaks(&ratio, Some(2.5), Some(d(5.0))) {
                raw.push((s[i], clip(ratio[i].ln() / 10f64.ln(), 0.2, 1.0), "tempo"));
            }
        }
    }
    merge_events(raw)
}

/// `merge_events(raw)`.
pub fn merge_events(mut raw: Vec<(f64, f64, &'static str)>) -> Vec<Event> {
    raw.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap().then(a.2.cmp(b.2)));
    let mut out = Vec::new();
    let flush = |cl: &[(f64, f64, &'static str)], out: &mut Vec<Event>| {
        if cl.is_empty() {
            return;
        }
        // max(cl, key=(salience, -s)): the first maximum
        let mut best = cl[0];
        for e in &cl[1..] {
            if e.1 > best.1 || (e.1 == best.1 && -e.0 > -best.0) {
                best = *e;
            }
        }
        let mut kinds: Vec<&'static str> = cl.iter().map(|e| e.2).collect();
        kinds.sort();
        kinds.dedup();
        out.push((best.0, pyfloat::min(1.5, best.1 + 0.15 * (kinds.len() as f64 - 1.0)), kinds));
    };
    let mut cl: Vec<(f64, f64, &'static str)> = Vec::new();
    for e in raw {
        if !cl.is_empty() && e.0 - cl[0].0 > MERGE {
            flush(&cl, &mut out);
            cl.clear();
        }
        cl.push(e);
    }
    flush(&cl, &mut out);
    out
}

/// `relative(evs, contrast)`.
pub fn relative(evs: Vec<Event>, contrast: f64) -> Vec<Event> {
    if evs.is_empty() || contrast <= 0.0 {
        return evs;
    }
    let window = 60.0;
    let s: Vec<f64> = evs.iter().map(|e| e.0).collect();
    let v: Vec<f64> = evs.iter().map(|e| e.1).collect();
    let loc: Vec<f64> = s.iter().map(|&si| {
        let sub: Vec<f64> = s.iter().zip(&v).filter(|(x, _)| (*x - si).abs() <= window).map(|(_, y)| *y).collect();
        npmath::mean(&sub)
    }).collect();
    let mut r: Vec<f64> = v.iter().zip(&loc).map(|(&vi, &l)| vi / super::kitmods::np_pow(maximum(l, 1e-3), contrast)).collect();
    let vmax = v.iter().copied().fold(f64::NEG_INFINITY, maximum);
    let rmax = r.iter().copied().fold(f64::NEG_INFINITY, maximum);
    let k = vmax / pyfloat::max(rmax, 1e-12);
    for x in &mut r {
        *x *= k;
    }
    evs.into_iter().zip(r).map(|(e, x)| (e.0, x, e.2)).collect()
}

// ---------------------------------------------------------------------------
// deciding stress
// ---------------------------------------------------------------------------

/// `_greedy(cands, gap, cap)`: (score, s) accepted best first, at least gap apart.
pub fn greedy(mut cands: Vec<(f64, f64)>, gap: f64, cap: usize) -> Vec<(f64, f64)> {
    cands.sort_by(|a, b| (-a.0).partial_cmp(&-b.0).unwrap().then(a.1.partial_cmp(&b.1).unwrap()));
    let mut acc: Vec<(f64, f64)> = Vec::new();
    for c in cands {
        if acc.len() >= cap {
            break;
        }
        if acc.iter().all(|a| (c.1 - a.1).abs() >= gap) {
            acc.push(c);
        }
    }
    acc
}

/// Python's `max` of a list of float pairs (tuple order; the first of equal tuples).
fn max_pair(v: &[(f64, f64)]) -> (f64, f64) {
    let mut best = v[0];
    for &x in &v[1..] {
        if x.0 > best.0 || (x.0 == best.0 && x.1 > best.1) {
            best = x;
        }
    }
    best
}

fn sort_pairs(v: &mut [(f64, f64)]) {
    v.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap().then(a.1.partial_cmp(&b.1).unwrap()));
}

/// `_beats(evs, L, period)`.
fn beats(evs: &[Event], l: f64, period: f64) -> Vec<f64> {
    let mut best: Option<(f64, Vec<f64>)> = None;
    for k in 0..8 {
        let ph = period * k as f64 / 8.0;
        let b = arange(ph, l + 1e-9, period);
        let mut sc = 0.0;
        for &sb in &b {
            let mut m: Option<f64> = None;
            for e in evs {
                if (e.0 - sb).abs() <= 0.3 * period {
                    m = Some(match m { None => e.1, Some(x) => if e.1 > x { e.1 } else { x } });
                }
            }
            sc += m.unwrap_or(0.0);
        }
        if best.as_ref().is_none_or(|(bs, _)| sc > bs + 1e-12) {
            best = Some((sc, b));
        }
    }
    best.unwrap().1
}

pub struct Rhythm<'a> {
    pub rhythm: &'a str,
    pub density: f64,
    pub gap: f64,
    pub primary: f64,
    pub quiet: f64,
    pub metre: i64,
    pub phrase_min: f64,
}

/// `select_stresses(evs, L, ...)`: [(s mm, level)].
pub fn select_stresses(evs: &[Event], l: f64, r: &Rhythm) -> Vec<(f64, f64)> {
    if evs.is_empty() || l <= 0.0 {
        return Vec::new();
    }
    let cap = 1.max((r.density * l / 100.0).ceil() as i64) as usize;
    if r.rhythm == "event" {
        let acc = greedy(evs.iter().map(|e| (e.1, e.0)).collect(), r.gap, cap);
        let nl = 1.max(pyfloat::round(r.primary * acc.len() as f64)) as usize;
        let mut out: Vec<(f64, f64)> = acc.iter().enumerate().map(|(i, a)| (a.1, if i < nl { 1.0 } else { r.quiet })).collect();
        sort_pairs(&mut out);
        return out;
    }
    let period = 100.0 / r.density;
    if r.rhythm == "regular" || r.rhythm == "syncopated" {
        let bs = beats(evs, l, period);
        let mut out: Vec<(f64, f64)> = Vec::new();
        for (bi, &sb) in bs.iter().enumerate() {
            let down = bi as i64 % r.metre.max(1) == 0;
            let near: Vec<(f64, f64)> = evs.iter().filter(|e| (e.0 - sb).abs() <= 0.3 * period)
                .map(|e| (e.1 * (1.0 - 0.5 * (e.0 - sb).abs() / (0.3 * period)), e.0)).collect();
            if r.rhythm == "regular" {
                if !near.is_empty() {
                    out.push((max_pair(&near).1, if down { 1.0 } else { r.quiet }));
                }
                continue;
            }
            if down && !near.is_empty() {
                out.push((max_pair(&near).1, r.quiet));
            }
            let off: Vec<(f64, f64)> = evs.iter().filter(|e| 0.3 * period <= e.0 - sb && e.0 - sb <= 0.7 * period)
                .map(|e| (e.1, e.0)).collect();
            if !off.is_empty() {
                out.push((max_pair(&off).1, 1.0));
            }
        }
        // sorted(set(out))
        sort_pairs(&mut out);
        out.dedup_by(|a, b| a.0 == b.0 && a.1 == b.1);
        let mut order = out.clone();
        order.sort_by(|a, b| (-a.1).partial_cmp(&-b.1).unwrap().then(a.0.partial_cmp(&b.0).unwrap()));
        let mut keep: Vec<(f64, f64)> = Vec::new();
        for (s_, lv) in order {
            if keep.iter().all(|k| (s_ - k.0).abs() >= 0.5 * r.gap) {
                keep.push((s_, lv));
            }
        }
        sort_pairs(&mut keep);
        return keep;
    }
    // phrase
    let mut breaks = vec![0.0];
    for e in evs {
        if (e.2.contains(&"switch") || e.1 >= 0.85) && e.0 - breaks[breaks.len() - 1] >= r.phrase_min {
            breaks.push(e.0);
        }
    }
    breaks.push(l + 1.0);
    let mut out = Vec::new();
    for w in breaks.windows(2) {
        let (a, b) = (w[0], w[1]);
        let inner: Vec<&Event> = evs.iter().filter(|e| a + 0.5 * r.gap <= e.0 && e.0 < b - 1.0 && e.1 >= 0.3).collect();
        if inner.is_empty() {
            continue;
        }
        let last = inner[inner.len() - 1];
        out.push((last.0, 1.0));
        let prev: Vec<&&Event> = inner[..inner.len() - 1].iter().filter(|e| last.0 - e.0 >= r.gap).collect();
        if !prev.is_empty() {
            let mut best = prev[0];
            for e in &prev[1..] {
                if e.1 > best.1 || (e.1 == best.1 && e.0 > best.0) {
                    best = e;
                }
            }
            out.push((best.0, r.quiet));
        }
    }
    sort_pairs(&mut out);
    out
}

/// `with_ends(stresses, evs, L, unit, span)`: (s, level, end).
pub fn with_ends(st: &[(f64, f64)], evs: &[Event], l: f64, unit: &str, span: f64) -> Vec<[f64; 3]> {
    let mut ev_s: Vec<f64> = evs.iter().map(|e| e.0).collect();
    ev_s.sort_by(f64::total_cmp);
    st.iter().map(|&(sk, lv)| {
        if unit == "pulse" {
            return [sk, lv, sk];
        }
        let end = ev_s.iter().copied().find(|&x| x > sk + 2.0).unwrap_or(l);
        [sk, lv, clip(end, sk + span, pyfloat::min(sk + 4.0 * span, l))]
    }).collect()
}

/// `stress_profile(s, stresses, span, lead, unit)`.
pub fn stress_profile(s: &[f64], st: &[[f64; 3]], span: f64, lead: f64, unit: &str) -> Vec<f64> {
    let mut e = vec![0.0; s.len()];
    for x in st {
        let (sk, lv) = (x[0], x[1]);
        if unit == "pulse" {
            let sp = pyfloat::max(span, 1e-6);
            for (ev, &si) in e.iter_mut().zip(s) {
                let u = (si - sk - lead) / sp;
                let w = if u.abs() < 1.0 { 0.5 * (1.0 + regime::libm_cos(PI * u)) } else { 0.0 };
                *ev = maximum(*ev, lv * w);
            }
            continue;
        }
        let (a, b) = (sk + lead, x[2] + lead);
        let rp = pyfloat::min(2.0, 0.5 * span);
        for (ev, &si) in e.iter_mut().zip(s) {
            let up = clip((si - a + rp) / rp, 0.0, 1.0);
            let dn = clip((b + rp - si) / rp, 0.0, 1.0);
            *ev = maximum(*ev, lv * 0.5 * (1.0 - regime::libm_cos(PI * minimum(up, dn))));
        }
    }
    e
}

/// The prosody params `apply_stress` and `answer_mark` read.
#[derive(Clone, Debug)]
pub struct Stress {
    pub span: f64,
    pub lead: f64,
    pub unit: String,
    pub r_max: f64,
    pub w: f64,
    pub m: f64,
    pub density: f64,
    pub gap: f64,
    pub primary: f64,
    pub quiet: f64,
}

impl Stress {
    fn of(p: &Map<String, Value>) -> Stress {
        Stress { span: f(p, "span"), lead: f(p, "lead"), unit: p["unit"].as_str().unwrap().into(), r_max: f(p, "r_max"),
                 w: f(p, "W"), m: f(p, "M"), density: f(p, "density"), gap: f(p, "gap"), primary: f(p, "primary"),
                 quiet: f(p, "quiet") }
    }
}

/// `apply_stress(mark, stresses, prm)`.
pub fn apply_stress(mut m: Mark, st: &[[f64; 3]], p: &Stress) -> Mark {
    let e = stress_profile(&arclength(&m.points), st, p.span, p.lead, &p.unit);
    let n = m.points.len();
    m.ch.insert("r".into(), e.iter().map(|&v| clip(p.r_max * v, 0.0, 2.0)).collect());
    m.ch.insert("W".into(), vec![p.w; n]);
    m.ch.insert("M".into(), vec![p.m; n]);
    m.ch.insert("emphasis".into(), e);
    m
}

/// `meta["prosody"]`, as Python writes it (events and length rounded to 3 decimals).
#[derive(Clone, Debug)]
pub struct ProsodyMeta {
    pub events: Vec<Event>,
    pub length: f64,
    pub params: Stress,
}

fn listen_of(spec: &str) -> Result<Vec<&'static str>, String> {
    let got: Vec<&str> = spec.split(',').map(str::trim).filter(|k| !k.is_empty()).collect();
    let bad: Vec<&str> = got.iter().copied().filter(|k| !KINDS.contains(k)).collect();
    if !bad.is_empty() {
        return Err(format!("prosody: unknown event kind(s) {bad:?}; choose from {KINDS:?}"));
    }
    Ok(got.into_iter().map(kind_of).collect())
}

/// `_reach(p)` of the prosody modulator.
pub fn reach(p: &Map<String, Value>) -> f64 {
    0.5 * pyfloat::max(f(p, "W"), if f(p, "r_max") > 1.0 { f(p, "M") * 1.25 } else { 0.0 }) + 0.4
}

/// The modulator `prosody`.
pub fn prosody(p: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    let listen = listen_of(p["listen"].as_str().unwrap())?;
    let sp = Stress::of(p);
    let rh = Rhythm { rhythm: p["rhythm"].as_str().unwrap(), density: sp.density, gap: sp.gap, primary: sp.primary,
                      quiet: sp.quiet, metre: p["metre"].as_i64().unwrap(), phrase_min: f(p, "phrase_min") };
    let mut out = Vec::with_capacity(marks.len());
    for m in marks {
        if m.points.len() < 2 || length(&m.points) <= 0.0 {
            out.push(m);
            continue;
        }
        let q = resampled(&m, STEP);
        let l = length(&q.points);
        let evs = relative(line_events(&q, &listen, STEP), f(p, "contrast"));
        let st = select_stresses(&evs, l, &rh);
        let st = with_ends(&st, &evs, l, &sp.unit, sp.span);
        let mut q = apply_stress(q, &st, &sp);
        let r3 = |x: f64| pyfloat::round_ndigits(x, 3);
        q.prosody = Some(Arc::new(ProsodyMeta {
            events: evs.iter().map(|e| (r3(e.0), r3(e.1), e.2.clone())).collect(),
            length: r3(l),
            params: sp.clone(),
        }));
        out.push(q);
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// answering (prosody_arrangers.answer_mark)
// ---------------------------------------------------------------------------

/// A mark as another voice hears it: its points and emphasis (`dev_chorus._heard`).
pub struct Heard {
    pub points: Vec<Pt>,
    pub emphasis: Vec<f64>,
}

impl Heard {
    pub fn of(m: &Mark) -> Heard {
        let emphasis = match m.ch.get("emphasis") {
            Some(e) => e.clone(),
            None => m.chan("r").iter().map(|&r| clip(r / 2.0, 0.0, 1.0)).collect(),
        };
        Heard { points: m.points.clone(), emphasis }
    }
}

pub struct Answer {
    pub listen_by: String,
    pub radius: f64,
    pub answer: f64,
    pub delay: f64,
    pub window: f64,
}

/// `answer_mark(m, lead_marks, ...)`: the mark's stresses re-decided so they fall where the voices
/// it listens to are silent. A mark without `meta["prosody"]` is returned as is (the caller skips
/// it, as `dev_chorus` does).
pub fn answer_mark(m: Mark, lead: &[Heard], a: &Answer) -> Mark {
    let Some(pm) = m.prosody.clone() else { return m };
    let prm = &pm.params;
    let l = pm.length;
    let evs = &pm.events;
    if evs.is_empty() {
        return m;
    }
    let s = arclength(&m.points);
    let extent = |sk: f64| -> (f64, f64) {
        if prm.unit == "pulse" {
            return (sk + prm.lead - prm.span, sk + prm.lead + prm.span);
        }
        let e = with_ends(&[(sk, 1.0)], evs, l, "segment", prm.span)[0][2];
        (sk + prm.lead - 2.0, e + prm.lead + 2.0)
    };
    let mut cands: Vec<(f64, f64)> = Vec::new();
    if a.listen_by == "time" {
        let uu = npmath::linspace(0.0, 1.0, 2001);
        let mut loud = vec![0.0; 2001];
        for lm in lead {
            let sl = arclength(&lm.points);
            let d = pyfloat::max(sl[sl.len() - 1], 1e-9);
            let u: Vec<f64> = sl.iter().map(|v| v / d).collect();
            for (x, y) in loud.iter_mut().zip(interp(&uu, &u, &lm.emphasis)) {
                *x = maximum(*x, y);
            }
        }
        let k = 0.max(pyfloat::int(a.window * 2000.0));
        let kd = 1.max(pyfloat::int(a.delay * 2000.0));
        let lden = pyfloat::max(l, 1e-9);
        for e in evs {
            let (sk, sal) = (e.0, e.1);
            let (x0, x1) = extent(sk);
            let j0 = pyfloat::round(x0 / lden * 2000.0).clamp(0, 2000);
            let j1 = pyfloat::round(x1 / lden * 2000.0).clamp(0, 2000);
            let (lo, hi) = (0.max(j0 - k) as usize, 2001.min(j1 + k + 1) as usize);
            let ld = loud[lo..hi].iter().copied().fold(f64::NEG_INFINITY, maximum);
            if ld > SILENT {
                continue;
            }
            let call = j0 != 0 && loud[0.max(j0 - kd) as usize..j0 as usize].iter().any(|&v| v >= 0.99);
            cands.push((sal * (1.0 - ld) * (1.0 + a.answer * if call { 1.0 } else { 0.0 }), sk));
        }
    } else {
        let pts_all: Vec<Pt> = lead.iter().flat_map(|h| h.points.iter().copied()).collect();
        let e_all: Vec<f64> = lead.iter().flat_map(|h| h.emphasis.iter().copied()).collect();
        let grid = BallGrid::new(&pts_all, a.radius);
        let xs: Vec<f64> = m.points.iter().map(|p| p.0).collect();
        let ys: Vec<f64> = m.points.iter().map(|p| p.1).collect();
        for e in evs {
            let (sk, sal) = (e.0, e.1);
            let (x0, x1) = extent(sk);
            let ss = npmath::linspace(pyfloat::max(x0, 0.0), pyfloat::min(x1, s[s.len() - 1]), 12);
            let px = interp(&ss, &s, &xs);
            let py = interp(&ss, &s, &ys);
            let mut any = false;
            let mut ld = f64::NEG_INFINITY;
            for (&qx, &qy) in px.iter().zip(&py) {
                grid.each_within((qx, qy), &pts_all, a.radius, |i| {
                    any = true;
                    ld = maximum(ld, e_all[i]);
                });
            }
            let ld = if any { ld } else { 0.0 };
            if ld > SILENT {
                continue;
            }
            cands.push((sal * (1.0 - ld) * (1.0 + a.answer * if any { 1.0 } else { 0.0 }), sk));
        }
    }
    let cap = 1.max((prm.density * l / 100.0).ceil() as i64) as usize;
    let acc = greedy(cands, prm.gap, cap);
    let nl = if acc.is_empty() { 0 } else { 1.max(pyfloat::round(prm.primary * acc.len() as f64)) as usize };
    let mut st: Vec<(f64, f64)> = acc.iter().enumerate().map(|(i, x)| (x.1, if i < nl { 1.0 } else { prm.quiet })).collect();
    sort_pairs(&mut st);
    let st = with_ends(&st, evs, l, &prm.unit, prm.span);
    let mut out = apply_stress(m, &st, prm);
    out.prosody = Some(pm);
    out
}

/// `cKDTree.query_ball_point(q, r)` as a set: every point within r (squared distance
/// `fma(dy, dy, dx * dx) <= r * r`, scipy's), found through a uniform grid of cell r.
struct BallGrid {
    cell: f64,
    x0: f64,
    y0: f64,
    nx: usize,
    ny: usize,
    cells: Vec<Vec<usize>>,
}

impl BallGrid {
    fn new(p: &[Pt], r: f64) -> BallGrid {
        let cell = r.max(1e-6);
        if p.is_empty() {
            return BallGrid { cell, x0: 0.0, y0: 0.0, nx: 0, ny: 0, cells: Vec::new() };
        }
        let (mut x0, mut y0, mut x1, mut y1) = (p[0].0, p[0].1, p[0].0, p[0].1);
        for q in p {
            x0 = x0.min(q.0);
            y0 = y0.min(q.1);
            x1 = x1.max(q.0);
            y1 = y1.max(q.1);
        }
        let nx = ((x1 - x0) / cell).floor() as usize + 1;
        let ny = ((y1 - y0) / cell).floor() as usize + 1;
        let mut cells = vec![Vec::new(); nx * ny];
        for (i, q) in p.iter().enumerate() {
            let cx = (((q.0 - x0) / cell).floor() as usize).min(nx - 1);
            let cy = (((q.1 - y0) / cell).floor() as usize).min(ny - 1);
            cells[cy * nx + cx].push(i);
        }
        BallGrid { cell, x0, y0, nx, ny, cells }
    }

    fn each_within(&self, q: Pt, p: &[Pt], r: f64, mut f: impl FnMut(usize)) {
        if self.nx == 0 {
            return;
        }
        let r2 = r * r;
        let cx = ((q.0 - self.x0) / self.cell).floor() as i64;
        let cy = ((q.1 - self.y0) / self.cell).floor() as i64;
        for gy in cy - 1..=cy + 1 {
            if gy < 0 || gy >= self.ny as i64 {
                continue;
            }
            for gx in cx - 1..=cx + 1 {
                if gx < 0 || gx >= self.nx as i64 {
                    continue;
                }
                for &i in &self.cells[gy as usize * self.nx + gx as usize] {
                    let (dx, dy) = (p[i].0 - q.0, p[i].1 - q.1);
                    if dy.mul_add(dy, dx * dx) <= r2 {
                        f(i);
                    }
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn argsort_quick_sorts_with_ties() {
        let v: Vec<f64> = (0..500).map(|i| ((i * 7919) % 37) as f64).collect();
        let idx = argsort_quick(&v);
        let mut seen = vec![false; v.len()];
        for w in idx.windows(2) {
            assert!(v[w[0]] <= v[w[1]]);
        }
        for &i in &idx {
            seen[i] = true;
        }
        assert!(seen.iter().all(|&b| b));
        // numpy: np.argsort([1., 0, 1, 0, 1, 0, 0, 1, 1, 0, 0, 0, 1, 1, 0, 1, 0]) (17 values: partitioned)
        let w = [1., 0., 1., 0., 1., 0., 0., 1., 1., 0., 0., 0., 1., 1., 0., 1., 0.];
        assert_eq!(argsort_quick(&w)[..8].iter().all(|&i| w[i] == 0.0), true);
    }

    #[test]
    fn find_peaks_plateaus_height_distance() {
        let x = [0.0, 1.0, 1.0, 1.0, 0.0, 3.0, 0.0, 2.0, 0.0, 0.5, 0.0];
        assert_eq!(find_peaks(&x, None, None), vec![2, 5, 7, 9]);
        assert_eq!(find_peaks(&x, Some(1.0), None), vec![2, 5, 7]);
        assert_eq!(find_peaks(&x, None, Some(3)), vec![2, 5, 9]);
    }
}
