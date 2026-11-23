//! The measure family's next versions (`kit/measure_next.py`, research commit c712045): the
//! `measure_next` modulator (specimen cuts, normalised specimens, the grid / frieze / exploded /
//! taxonomy plates, histograms and the strip, index numbers that avoid the line, the re-chained third
//! drawing) and `measure_next_rechain`.
//!
//! The numerics each have their measured twin: `np.cov` + `eigh` through Accelerate
//! (`accel::cov2` / `eigh2`, `parity/gesture.py --eigh`), scipy's Ward linkage (`pdist` a plain left
//! fold, the Lance-Williams update fused as `fma(-(C dxy), dxy, fma(A dxi, dxi, (B dyi) dyi))`, the
//! mergesort and union-find relabel) and `fcluster(maxclust)`; the small matmuls of the re-chainer as
//! Accelerate's (slice 3's rule, which holds for any 2 x 2 right operand).

use std::collections::BTreeMap;

use serde_json::{Map, Value};

use crate::geom::poly::{Geom, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{Ctx, Mark, Tag};
use super::kitmeasure::{self as mp, Anchor, Measured, Poly, Specimen};
use super::kitmods;
use super::kitnib::{self, arclength};
use super::npmath::{self, percentile};
use super::regime::{maximum, minimum, Knn};
use super::scipy::{gaussian_filter1d, Mode};

fn f(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn s<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap_or("")
}

fn b(p: &Map<String, Value>, k: &str) -> bool {
    p[k].as_bool().unwrap_or(false)
}

fn int(p: &Map<String, Value>, k: &str) -> i64 {
    p[k].as_i64().unwrap()
}

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

fn ptpx(q: &[Pt]) -> f64 {
    mp::ptp(q.iter().map(|p| p.0))
}

fn ptpy(q: &[Pt]) -> f64 {
    mp::ptp(q.iter().map(|p| p.1))
}

/// `np.argmax` (the first maximum).
fn argmax(v: &[f64]) -> usize {
    let mut j = 0;
    for i in 1..v.len() {
        if v[i] > v[j] {
            j = i;
        }
    }
    j
}

/// `(n, 2) @ B` as Accelerate computes it (slice 3's rule; any 2 x 2 `B`, row-major).
pub(super) fn matmul_n22(v: &[Pt], bm: [f64; 4]) -> Vec<Pt> {
    let n = v.len();
    v.iter().enumerate().map(|(i, &(x, y))| {
        if n % 2 == 1 && n < 1600 && i == n - 1 {
            (x * bm[0] + y * bm[2], x * bm[1] + y * bm[3])
        } else {
            (y.mul_add(bm[2], x * bm[0]), y.mul_add(bm[3], x * bm[1]))
        }
    }).collect()
}

/// `A @ v` (2 x 2 times a 2-vector: numpy's matrix-vector `dgemv`).
fn matvec2(a: [f64; 4], v: Pt) -> Pt {
    let r = accel::matvec(&a, 2, 2, &[v.0, v.1]);
    (r[0], r[1])
}

// ---------------------------------------------------------------------------
// measurement + channels
// ---------------------------------------------------------------------------

/// `measure_plus(marks)`: `vd.measure` + every common channel on the same samples + the dance's speed.
struct MPlus {
    m: Measured,
    ch: BTreeMap<String, Vec<f64>>,
    speed: Option<Vec<f64>>,
}

fn live_of(marks: &[Mark]) -> Vec<&Mark> {
    marks.iter().filter(|m| m.points.len() >= 3 && kitnib::length(&m.points) > 0.0).collect()
}

fn measure_plus(marks: &[Mark]) -> Option<MPlus> {
    let live = live_of(marks);
    let m = mp::measure(&live, None)?;
    if m.l <= 0.0 {
        return None;
    }
    let mut common = live[0].channel_names();
    for mk in &live[1..] {
        let n = mk.channel_names();
        common.retain(|c| n.contains(c));
    }
    let mut ch: BTreeMap<String, Vec<f64>> = common.iter().map(|c| (c.clone(), Vec::new())).collect();
    for mk in &live {
        let q = kitnib::resampled(mk, m.h);
        for c in &common {
            ch.get_mut(c).unwrap().extend(q.chan(c));
        }
    }
    let speed = ch.get("dance_speed").filter(|v| v.len() == m.s.len()).cloned();
    Some(MPlus { m, ch, speed })
}

// ---------------------------------------------------------------------------
// specimen cuts
// ---------------------------------------------------------------------------

fn sigma(grain: f64) -> f64 {
    pyfloat::max(6.0 * grain / 0.012, 1.0)
}

fn spec(m: &Measured, a: usize, b: usize) -> Specimen {
    Specimen { a, b, p: m.p[a..b].to_vec(), turn: npmath::sum(&m.kappa[a..b]) * m.h, s0: m.s[a], s1: m.s[b - 1],
               s_mid: m.s[(a + b) / 2], length: m.s[b - 1] - m.s[a], voice: mp::mode_int(&m.voice[a..b]) }
}

fn hard(m: &Measured) -> Vec<usize> {
    (1..m.mark.len()).filter(|&i| m.mark[i] - m.mark[i - 1] != 0.0).collect()
}

/// `_select(idx, score, s, sep)`: best score first (ties by index), cuts kept `sep` apart.
fn select(idx: &[usize], score: &[f64], s_: &[f64], sep: f64) -> Vec<usize> {
    let mut order: Vec<usize> = (0..idx.len()).collect();
    order.sort_by(|&a, &b| score[a].partial_cmp(&score[b]).unwrap().then(idx[a].cmp(&idx[b])));
    let mut got: Vec<f64> = Vec::new();
    let mut out = Vec::new();
    for o in order {
        let i = idx[o];
        let si = s_[i];
        if got.iter().all(|&g| (si - g).abs() >= sep) {
            got.push(si);
            out.push(i);
        }
    }
    out.sort();
    out
}

/// `_cover(M, cuts, grain, kind)`: specimens covering the whole line.
fn cover(m: &Measured, cuts: &[i64], grain: f64) -> Vec<Specimen> {
    let (n, s_) = (m.s.len(), &m.s);
    let minlen = grain * m.l;
    let hd = hard(m);
    let mut allc: Vec<usize> = cuts.iter().filter(|&&c| 0 < c && (c as usize) < n).map(|&c| c as usize).collect();
    allc.extend(&hd);
    allc.sort();
    allc.dedup();
    let mut edges = vec![0usize];
    for c in allc {
        if c <= *edges.last().unwrap() {
            continue;
        }
        if hd.binary_search(&c).is_ok() {
            edges.push(c);
            continue;
        }
        let j = hd.partition_point(|&x| x <= c);
        let nxt = if j < hd.len() { hd[j] } else { n };
        if s_[c] - s_[*edges.last().unwrap()] >= minlen && s_[nxt - 1] - s_[c] >= minlen {
            edges.push(c);
        }
    }
    edges.push(n);
    edges.windows(2).filter(|w| w[1] - w[0] >= 4).map(|w| spec(m, w[0], w[1])).collect()
}

/// `self_crossings(M)`: (i, j), i < j - 2, segment i crosses segment j (GEOS `intersects` on the
/// two-point lines, as the STRtree query tests them), sorted, near-duplicates dropped.
fn self_crossings(m: &Measured) -> Result<Vec<(usize, usize)>, String> {
    let (p, mk) = (&m.p, &m.mark);
    if p.len() < 4 {
        return Ok(Vec::new());
    }
    let ok: Vec<usize> = (0..p.len() - 1).filter(|&i| mk[i] == mk[i + 1]).collect();
    let bx: Vec<(f64, f64, f64, f64)> = ok.iter().map(|&i| {
        let (a, c) = (p[i], p[i + 1]);
        (a.0.min(c.0), a.1.min(c.1), a.0.max(c.0), a.1.max(c.1))
    }).collect();
    // sweep on x: candidates whose envelopes overlap
    let mut order: Vec<usize> = (0..ok.len()).collect();
    order.sort_by(|&a, &b| bx[a].0.partial_cmp(&bx[b].0).unwrap());
    let mut pairs = Vec::new();
    for (u, &a) in order.iter().enumerate() {
        for &c in &order[u + 1..] {
            if bx[c].0 > bx[a].2 {
                break;
            }
            if bx[c].1 > bx[a].3 || bx[a].1 > bx[c].3 {
                continue;
            }
            let (i, j) = if ok[a] < ok[c] { (ok[a], ok[c]) } else { (ok[c], ok[a]) };
            if j <= i + 2 {
                continue;
            }
            let g1 = Geom::line_string(&[p[i], p[i + 1]])?;
            let g2 = Geom::line_string(&[p[j], p[j + 1]])?;
            if g1.intersects_plain(&g2)? {
                pairs.push((i, j));
            }
        }
    }
    pairs.sort();
    let mut out: Vec<(usize, usize)> = Vec::new();
    for (i, j) in pairs {
        if let Some(&(li, lj)) = out.last() {
            if (i as i64 - li as i64).abs() <= 2 && (j as i64 - lj as i64).abs() <= 2 {
                continue;
            }
        }
        out.push((i, j));
    }
    Ok(out)
}

/// `closest_approaches(M, grain)`: (i, j) where the line comes closest to another stretch of itself.
fn closest_approaches(m: &Measured, grain: f64) -> Vec<(usize, usize)> {
    let (p, s_, mk, h) = (&m.p, &m.s, &m.mark, m.h);
    let n = p.len();
    if n < 20 {
        return Vec::new();
    }
    let k = n.min(96);
    let tree = Knn::new(p.clone(), 1.0);
    let mut dmin = vec![f64::INFINITY; n];
    let mut part = vec![0usize; n];
    for i in 0..n {
        let nb = tree.query(p[i], k);
        let mut best: Option<(f64, usize)> = None;
        for &(d, j) in &nb {
            let far = (s_[j] - s_[i]).abs() > 50.0 * h || mk[j] != mk[i];
            let dd = if far { d } else { f64::INFINITY };
            if best.is_none_or(|b0| dd < b0.0) {
                best = Some((dd, j));
            }
        }
        let (d, j) = best.unwrap();
        dmin[i] = d;
        part[i] = j;
    }
    let fin: Vec<f64> = dmin.iter().copied().filter(|x| x.is_finite()).collect();
    if fin.is_empty() {
        return Vec::new();
    }
    let thr = pyfloat::min(percentile(&fin, 25.0), 0.04 * m.rr);
    let cand: Vec<usize> = (1..n - 1).filter(|&i| dmin[i].is_finite() && 0.25 < dmin[i] && dmin[i] <= thr
                                             && dmin[i] <= dmin[i - 1] && dmin[i] <= dmin[i + 1]).collect();
    if cand.is_empty() {
        return Vec::new();
    }
    let sc: Vec<f64> = cand.iter().map(|&i| dmin[i]).collect();
    select(&cand, &sc, s_, 2.0 * grain * m.l).into_iter().map(|i| (i, part[i])).collect()
}

/// `cut_specimens(M, cut, grain)`.
fn cut_specimens(mpl: &MPlus, cut: &str, grain: f64) -> Result<Vec<Specimen>, String> {
    let m = &mpl.m;
    let (s_, l, sig) = (&m.s, m.l, sigma(grain));
    let flat = |v: Vec<usize>| -> Vec<i64> { v.into_iter().map(|x| x as i64).collect() };
    Ok(match cut {
        "turning" => mp::specimens(m, grain, sig),
        "inflection" => {
            let k = gaussian_filter1d(&m.kappa, sig, Mode::Nearest);
            let sg = |x: f64| if x > 0.0 { 1.0 } else if x < 0.0 { -1.0 } else if x == 0.0 { 0.0 } else { f64::NAN };
            let cuts: Vec<usize> = (0..k.len().saturating_sub(1)).filter(|&i| sg(k[i + 1]) - sg(k[i]) != 0.0).map(|i| i + 1).collect();
            cover(m, &flat(cuts), grain)
        }
        "pause" => {
            let v: Vec<f64> = match &mpl.speed {
                Some(v) => v.clone(),
                None => gaussian_filter1d(&m.kappa, sig, Mode::Nearest).into_iter()
                    .map(|x| kitmods::np_pow(x.abs() * m.rr + 0.5, -1.0 / 3.0)).collect(),
            };
            let v = gaussian_filter1d(&v, sig, Mode::Nearest);
            let mins: Vec<usize> = (1..v.len().saturating_sub(1)).filter(|&i| v[i] < v[i - 1] && v[i] <= v[i + 1]).collect();
            let sel = if mins.is_empty() { Vec::new() } else {
                let sc: Vec<f64> = mins.iter().map(|&i| v[i]).collect();
                select(&mins, &sc, s_, grain * l)
            };
            cover(m, &flat(sel), grain)
        }
        "hand" => {
            let cuts: Vec<usize> = (1..m.voice.len()).filter(|&i| m.voice[i] - m.voice[i - 1] != 0.0).collect();
            cover(m, &flat(cuts), grain)
        }
        "crossing" => {
            let cs: Vec<i64> = self_crossings(m)?.into_iter().flat_map(|(i, j)| [i as i64 + 1, j as i64 + 1]).collect();
            cover(m, &cs, grain)
        }
        "loops" => {
            let mut cand: Vec<(f64, usize, usize)> = Vec::new();
            for (i, j) in self_crossings(m)? {
                if m.mark[i] != m.mark[j] {
                    continue;
                }
                let ln = s_[j] - s_[i];
                if 1.5 * grain * l <= ln && ln <= 0.25 * l {
                    cand.push((ln, i, j));
                }
            }
            cand.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap().then(a.1.cmp(&b.1)).then(a.2.cmp(&b.2)));
            let mut taken: Vec<(usize, usize)> = Vec::new();
            for (_, i, j) in cand {
                if taken.iter().all(|&(a, b2)| j + 1 < a || i > b2) {
                    taken.push((i, j + 1));
                }
            }
            let mut out: Vec<Specimen> = taken.iter().map(|&(a, b2)| spec(m, a, b2 + 1)).collect();
            out.sort_by(|a, b| a.s0.partial_cmp(&b.s0).unwrap());
            out
        }
        "approach" => {
            let cs: Vec<i64> = closest_approaches(m, grain).into_iter().flat_map(|(i, j)| [i as i64, j as i64]).collect();
            cover(m, &cs, grain)
        }
        other => return Err(format!("unknown cut {other:?}")),
    })
}

// ---------------------------------------------------------------------------
// normalisation + families
// ---------------------------------------------------------------------------

/// `norm_geom(p, norm)`.
fn norm_geom(p: &[Pt], norm: &str) -> Result<Vec<Pt>, String> {
    let mut q = if norm == "chord" || norm == "size" {
        mp::chord_frame(p)
    } else {
        let c = mp::mean0(p);
        let q: Vec<Pt> = p.iter().map(|&x| sub(x, c)).collect();
        let cv = accel::cov2(&q);
        // + 1e-12 * np.eye(2): the off-diagonals gain + 0.0 as well
        let (w, v) = accel::eigh2([cv[0] + 1e-12, cv[1] + 0.0, cv[2] + 0.0, cv[3] + 1e-12])?;
        let j = argmax(&w);
        let (vx, vy) = (v[j], v[2 + j]);
        let mut q = kitmods::rot(&q, -vy.atan2(vx));
        if q[q.len() - 1].0 < q[0].0 {
            q = q.into_iter().map(|(x, y)| (-x, -y)).collect();
        }
        q
    };
    if norm.contains("size") {
        let e = pyfloat::max(maximum(ptpx(&q), ptpy(&q)), 1e-9);
        q = q.into_iter().map(|(x, y)| (x / e, y / e)).collect();
    }
    Ok(q)
}

/// `_turning_fn(p, n=16)`.
fn turning_fn(p: &[Pt]) -> Vec<f64> {
    let sv = arclength(p);
    let t = npmath::linspace(0.0, *sv.last().unwrap(), 17);
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    let (qx, qy) = (npmath::interp(&t, &sv, &xs), npmath::interp(&t, &sv, &ys));
    let th: Vec<f64> = (0..16).map(|i| (qy[i + 1] - qy[i]).atan2(qx[i + 1] - qx[i])).collect();
    let th = npmath::unwrap(&th);
    th.iter().map(|x| x - th[0]).collect()
}

/// `condensed_index(n, i, j)`.
fn cidx(n: usize, i: usize, j: usize) -> usize {
    if i < j { n * i - (i * (i + 1)) / 2 + (j - i - 1) } else { n * j - (j * (j + 1)) / 2 + (i - j - 1) }
}

/// `scipy.cluster.hierarchy.linkage(F, "ward")`: rows (a, b, distance, size).
fn linkage_ward(fm: &[Vec<f64>]) -> Vec<[f64; 4]> {
    let n = fm.len();
    let mut d = Vec::with_capacity(n * (n - 1) / 2);
    for i in 0..n {
        for j in i + 1..n {
            let mut acc = 0.0;
            for (a, b2) in fm[i].iter().zip(&fm[j]) {
                let df = (a - b2).abs();
                acc = acc + df * df;
            }
            d.push(acc.sqrt());
        }
    }
    let mut size = vec![1usize; n];
    let mut chain: Vec<usize> = Vec::new();
    let mut z: Vec<[f64; 4]> = Vec::new();
    for _ in 0..n - 1 {
        if chain.is_empty() {
            chain.push((0..n).find(|&i| size[i] > 0).unwrap());
        }
        let (mut x, mut y, mut cm);
        loop {
            x = *chain.last().unwrap();
            if chain.len() > 1 {
                y = chain[chain.len() - 2];
                cm = d[cidx(n, x, y)];
            } else {
                y = 0;
                cm = f64::INFINITY;
            }
            for i in 0..n {
                if size[i] == 0 || x == i {
                    continue;
                }
                let dd = d[cidx(n, x, i)];
                if dd < cm {
                    cm = dd;
                    y = i;
                }
            }
            if chain.len() > 1 && y == chain[chain.len() - 2] {
                break;
            }
            chain.push(y);
        }
        chain.truncate(chain.len() - 2);
        if x > y {
            std::mem::swap(&mut x, &mut y);
        }
        let (nx, ny) = (size[x], size[y]);
        z.push([x as f64, y as f64, cm, (nx + ny) as f64]);
        size[x] = 0;
        size[y] = nx + ny;
        for i in 0..n {
            let ni = size[i];
            if ni == 0 || i == y {
                continue;
            }
            let (dxi, dyi) = (d[cidx(n, i, x)], d[cidx(n, i, y)]);
            let t = 1.0 / ((nx + ny + ni) as f64);
            let (a, b2, c) = ((ni + nx) as f64 * t, (ni + ny) as f64 * t, ni as f64 * t);
            d[cidx(n, i, y)] = (-(c * cm)).mul_add(cm, (a * dxi).mul_add(dxi, (b2 * dyi) * dyi)).sqrt();
        }
    }
    // np.argsort(Z[:, 2], kind="mergesort"), then the union-find labels
    z.sort_by(|a, b2| a[2].partial_cmp(&b2[2]).unwrap());
    let mut parent: Vec<usize> = (0..2 * n - 1).collect();
    let mut sz = vec![1usize; 2 * n - 1];
    let mut next = n;
    fn find(parent: &mut [usize], mut x: usize) -> usize {
        let mut r = x;
        while parent[r] != r {
            r = parent[r];
        }
        while parent[x] != r {
            let nx = parent[x];
            parent[x] = r;
            x = nx;
        }
        r
    }
    for row in z.iter_mut() {
        let (a, b2) = (find(&mut parent, row[0] as usize), find(&mut parent, row[1] as usize));
        if a < b2 { row[0] = a as f64; row[1] = b2 as f64; } else { row[0] = b2 as f64; row[1] = a as f64; }
        parent[a] = next;
        parent[b2] = next;
        sz[next] = sz[a] + sz[b2];
        row[3] = sz[next] as f64;
        next += 1;
    }
    z
}

/// `fcluster(Z, k, "maxclust")` (labels 1..; k >= n numbers the points in order; otherwise the
/// last k - 1 merges are undone and the clusters numbered in the tree's depth-first order).
fn fcluster_maxclust(z: &[[f64; 4]], n: usize, k: usize) -> Vec<usize> {
    if k >= n {
        return (1..=n).collect();
    }
    let mut mc = vec![0.0f64; n - 1];
    for i in 0..n - 1 {
        let mut v = z[i][2];
        for c in [z[i][0] as usize, z[i][1] as usize] {
            if c >= n {
                v = v.max(mc[c - n]);
            }
        }
        mc[i] = v;
    }
    let cut = mc[n - k - 1];
    let mut t = vec![0usize; n];
    let mut visited = vec![false; 2 * n - 1];
    let (mut ncl, mut leader): (usize, Option<usize>) = (0, None);
    let mut stack = vec![2 * n - 2];
    while let Some(&top) = stack.last() {
        let root = top - n;
        let (lc, rc) = (z[root][0] as usize, z[root][1] as usize);
        if leader.is_none() && mc[root] <= cut {
            leader = Some(root);
            ncl += 1;
        }
        if lc >= n && !visited[lc] {
            visited[lc] = true;
            stack.push(lc);
            continue;
        }
        if rc >= n && !visited[rc] {
            visited[rc] = true;
            stack.push(rc);
            continue;
        }
        for c in [lc, rc] {
            if c < n {
                if leader.is_none() {
                    ncl += 1;
                }
                t[c] = ncl;
            }
        }
        if leader == Some(root) {
            leader = None;
        }
        stack.pop();
    }
    t
}

/// `families(sp, k)`: family per specimen, 0 = the calmest.
fn families(sp: &[Specimen], k: usize) -> Vec<usize> {
    if sp.len() <= 1 {
        return vec![0; sp.len()];
    }
    let lens: Vec<f64> = sp.iter().map(|t| t.length).collect();
    let med = match npmath::median(&lens) { x if x == 0.0 => 1.0, x => x };
    let fm: Vec<Vec<f64>> = sp.iter().map(|t| {
        let p = &t.p;
        let d = sub(p[p.len() - 1], p[0]);
        let chord = accel::norm(&[d.0, d.1]);
        let mut row: Vec<f64> = turning_fn(p).into_iter().map(|x| x / std::f64::consts::PI).collect();
        row.push(0.6 * (pyfloat::max(t.length, 1e-6) / med).ln());
        row.push(1.5 * chord / pyfloat::max(t.length, 1e-9));
        row
    }).collect();
    let n = sp.len();
    let lab = fcluster_maxclust(&linkage_ward(&fm), n, k.min(n));
    let mut groups: Vec<usize> = lab.clone();
    groups.sort();
    groups.dedup();
    let mean_turn: Vec<f64> = groups.iter().map(|&g| {
        let v: Vec<f64> = (0..n).filter(|&i| lab[i] == g).map(|i| sp[i].turn.abs()).collect();
        npmath::mean(&v)
    }).collect();
    let mut order: Vec<usize> = (0..groups.len()).collect();
    order.sort_by(|&a, &b2| mean_turn[a].partial_cmp(&mean_turn[b2]).unwrap().then(groups[a].cmp(&groups[b2])));
    let mut rank = vec![0usize; groups.len()];
    for (r, &gi) in order.iter().enumerate() {
        rank[gi] = r;
    }
    lab.iter().map(|g| rank[groups.binary_search(g).unwrap()]).collect()
}

// ---------------------------------------------------------------------------
// plates: (polyline, role)
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, PartialEq)]
enum Role {
    Specimen,
    Trace,
    Rule,
    Label,
    Hist,
}

type Pr = Vec<(Poly, Role)>;

fn ptext(st: &str, x: f64, y: f64, h: f64, anchor: Anchor) -> Pr {
    mp::text(st, x, y, h, anchor).into_iter().map(|p| (p, Role::Label)).collect()
}

struct Item {
    q: Vec<Pt>,
    k: Vec<f64>,
    label: String,
}

/// `_trace(k, x0, x1, yc, amp, kref)`.
fn trace(k: &[f64], x0: f64, x1: f64, yc: f64, amp: f64, kref: f64) -> Pr {
    let mut k = if k.len() > 4 { gaussian_filter1d(k, 1.5, Mode::Nearest) } else { k.to_vec() };
    if k.len() > 120 {
        let xp: Vec<f64> = (0..k.len()).map(|i| i as f64).collect();
        k = npmath::interp(&npmath::linspace(0.0, (k.len() - 1) as f64, 120), &xp, &k);
    }
    let x = npmath::linspace(x0, x1, k.len());
    let kr = pyfloat::max(kref, 1e-12);
    let pts: Poly = k.iter().zip(&x).map(|(&v, &xx)| {
        let sg = if v > 0.0 { 1.0 } else if v < 0.0 { -1.0 } else { v };
        let z = sg * mp::clip(v.abs() / kr, 0.0, 1.6).sqrt();
        (xx, yc - z * amp)
    }).collect();
    vec![(mp::rule(x0, yc, x1, yc), Role::Rule), (pts, Role::Trace)]
}

#[allow(clippy::too_many_arguments)]
fn cell(it: &Item, cx0: f64, cy0: f64, cw: f64, ch: f64, sc: f64, tr: bool, kref: f64, label_h: f64) -> Pr {
    let q = &it.q;
    let (geo_h, yc) = if tr { (0.46, 0.27) } else { (0.7, 0.40) };
    let s_ = pyfloat::min(pyfloat::min(sc, 0.92 * cw / pyfloat::max(ptpx(q), 1e-9)), geo_h * ch / pyfloat::max(ptpy(q), 1e-9));
    let mid = mp::mid_of(q);
    let (ox, oy) = (cx0 + cw / 2.0, cy0 + yc * ch);
    let mut out: Pr = vec![(q.iter().map(|p| ((p.0 - mid.0) * s_ + ox, (p.1 - mid.1) * s_ + oy)).collect(), Role::Specimen)];
    if tr {
        out.extend(trace(&it.k, cx0 + 0.2 * cw, cx0 + 0.8 * cw, cy0 + 0.635 * ch, 0.065 * ch, kref));
    }
    out.extend(ptext(&it.label, cx0 + cw / 2.0, cy0 + (if tr { 0.80 } else { 0.78 }) * ch, 0.85 * label_h, Anchor::Centre));
    out
}

fn grid_scale(items: &[Item], cw: f64, ch: f64, tr: bool) -> f64 {
    let ex = pyfloat::max(percentile(&items.iter().map(|it| ptpx(&it.q)).collect::<Vec<_>>(), 92.0), 1e-9);
    let ey = pyfloat::max(percentile(&items.iter().map(|it| ptpy(&it.q)).collect::<Vec<_>>(), 92.0), 1e-9);
    pyfloat::min(0.82 * cw / ex, (if tr { 0.5 } else { 0.6 }) * ch / ey)
}

fn plate_grid(items: &[Item], bx: [f64; 4], label_h: f64, tr: bool, kref: f64) -> Pr {
    let [x0, y0, w, h] = bx;
    let n = items.len();
    if n == 0 {
        return Vec::new();
    }
    let cols = (pyfloat::round((n as f64 * w / h).sqrt()) as usize).max(1);
    let rows = n.div_ceil(cols);
    let (cw, ch) = (w / cols as f64, h / rows as f64);
    let sc = grid_scale(items, cw, ch, tr);
    let mut out = Vec::new();
    for (i, it) in items.iter().enumerate() {
        let (r, c) = (i / cols, i % cols);
        out.extend(cell(it, x0 + c as f64 * cw, y0 + r as f64 * ch, cw, ch, sc, tr, kref, label_h));
    }
    out
}

/// CPython's builtin `sum()` over a mix of exact floats (Neumaier-compensated) and numpy floats
/// (from the first numpy float on, plain adds): (value, is a numpy float).
fn py_sum_mixed(items: &[(f64, bool)]) -> f64 {
    let Some(&(first, np0)) = items.first() else { return 0.0 };
    let rest = &items[1..];
    if np0 {
        return rest.iter().fold(0.0 + first, |a, x| a + x.0);
    }
    let (mut fr, mut c): (f64, f64) = (0.0 + first, 0.0);
    for (u, &(x, np)) in rest.iter().enumerate() {
        if np {
            if c != 0.0 && c.is_finite() {
                fr += c;
            }
            return rest[u..].iter().fold(fr, |a, y| a + y.0);
        }
        let t = fr + x;
        if fr.abs() >= x.abs() { c += (fr - t) + x; } else { c += (x - t) + fr; }
        fr = t;
    }
    if c != 0.0 && c.is_finite() {
        fr += c;
    }
    fr
}

fn plate_frieze(items: &[Item], bx: [f64; 4], label_h: f64, tr: bool, kref: f64) -> Pr {
    let [x0, y0, w, h] = bx;
    let gap = 2.5;
    if items.is_empty() {
        return Vec::new();
    }
    let hs: Vec<f64> = items.iter().map(|it| pyfloat::max(ptpy(&it.q), 1e-9)).collect();
    let hq = percentile(&hs, 80.0);
    let lab_w: Vec<f64> = items.iter().map(|it| mp::text_width(&it.label, 0.85 * label_h)).collect();
    let th = if tr { 2.4 * label_h } else { 0.0 };
    type Row = Vec<(usize, f64, (f64, bool))>;
    let lay = |sc: f64| -> (Vec<Row>, Vec<(f64, f64, f64)>, f64) {
        let (mut rows, mut cur, mut xw): (Vec<Row>, Row, f64) = (Vec::new(), Vec::new(), 0.0);
        for (i, it) in items.iter().enumerate() {
            let si = sc * pyfloat::min(1.0, hq / hs[i]);
            let a = ptpx(&it.q) * si;
            let wi = if lab_w[i] > a { (lab_w[i], false) } else { (a, true) };
            if !cur.is_empty() && xw + wi.0 > w {
                rows.push(std::mem::take(&mut cur));
                xw = 0.0;
            }
            cur.push((i, si, wi));
            xw += wi.0 + gap;
        }
        rows.push(cur);
        let (mut tot, mut meta) = (0.0, Vec::new());
        for r in &rows {
            let mx = |vals: Vec<f64>| vals.into_iter().fold(f64::NAN, |a, v| if a.is_nan() || v > a { v } else { a });
            let above = mx(r.iter().map(|&(i, si, _)| pyfloat::max(-(items[i].q.iter().map(|p| p.1).fold(f64::INFINITY, f64::min)) * si, 0.0)).collect());
            let below = mx(r.iter().map(|&(i, si, _)| pyfloat::max(items[i].q.iter().map(|p| p.1).fold(f64::NEG_INFINITY, f64::max) * si, 0.0)).collect());
            let rh = above + below + 1.9 * label_h + th + 1.2;
            meta.push((above, below, rh));
            tot += rh;
        }
        (rows, meta, tot)
    };
    let (mut lo, mut hi): (f64, f64) = (1e-3, 1e3);
    for _ in 0..50 {
        let mid = (lo * hi).sqrt();
        if lay(mid).2 <= h { lo = mid; } else { hi = mid; }
    }
    let (rows, meta, tot) = lay(lo);
    let mut out = Vec::new();
    let mut y = y0 + (h - tot) / 2.0;
    for (r, &(above, below, rh)) in rows.iter().zip(&meta) {
        let base = y + above;
        let ws: Vec<(f64, bool)> = r.iter().map(|t| t.2).collect();
        let xw = py_sum_mixed(&ws) + gap * (r.len() as f64 - 1.0);
        let mut x = x0 + (w - xw) / 2.0;
        for &(i, si, (wi, _)) in r {
            let q = &items[i].q;
            let qw = ptpx(q) * si;
            let qmin = q.iter().map(|p| p.0).fold(f64::INFINITY, f64::min);
            let off = (x + (wi - qw) / 2.0 - qmin * si, base);
            out.push((q.iter().map(|p| (p.0 * si + off.0, p.1 * si + off.1)).collect(), Role::Specimen));
            let mut yl = base + below + 0.5 * label_h;
            if tr {
                out.extend(trace(&items[i].k, x + 0.05 * wi, x + 0.95 * wi, yl + 0.9 * label_h, 0.7 * label_h, kref));
                yl += th;
            }
            out.extend(ptext(&items[i].label, x + wi / 2.0, yl, 0.85 * label_h, Anchor::Centre));
            x += wi + gap;
        }
        y += rh;
    }
    out
}

#[allow(clippy::too_many_arguments)]
fn plate_exploded(sp: &[Specimen], labels: &[String], bx: [f64; 4], centre: Pt, explode: f64, cap: f64, label_h: f64) -> Pr {
    let [x0, y0, w, h] = bx;
    if sp.is_empty() {
        return Vec::new();
    }
    let c = centre;
    let med = match npmath::median(&sp.iter().map(|t| t.length).collect::<Vec<_>>()) { x if x == 0.0 => 1.0, x => x };
    let moved: Vec<Vec<Pt>> = sp.iter().map(|t| {
        let mid = mp::mean0(&t.p);
        let fk = if cap > 0.0 { pyfloat::min(1.0, cap * med / pyfloat::max(t.length, 1e-9)) } else { 1.0 };
        t.p.iter().map(|q| (mid.0 + (q.0 - mid.0) * fk + explode * (mid.0 - c.0), mid.1 + (q.1 - mid.1) * fk + explode * (mid.1 - c.1))).collect()
    }).collect();
    let (mut lo, mut hi) = (moved[0][0], moved[0][0]);
    for q in moved.iter().flatten() {
        lo = (lo.0.min(q.0), lo.1.min(q.1));
        hi = (hi.0.max(q.0), hi.1.max(q.1));
    }
    let hh = h - 1.6 * label_h;
    let k = pyfloat::min(w / pyfloat::max(hi.0 - lo.0, 1e-9), hh / pyfloat::max(hi.1 - lo.1, 1e-9));
    let off = (x0 + w / 2.0 - (lo.0 + hi.0) / 2.0 * k, y0 + hh / 2.0 - (lo.1 + hi.1) / 2.0 * k);
    let cc = (c.0 * k + off.0, c.1 * k + off.1);
    let mut out = Vec::new();
    for (q, lab) in moved.iter().zip(labels) {
        let qq: Vec<Pt> = q.iter().map(|p| (p.0 * k + off.0, p.1 * k + off.1)).collect();
        let ds: Vec<f64> = qq.iter().map(|p| {
            let (dx, dy) = sub(*p, cc);
            (dx * dx + dy * dy).sqrt()
        }).collect();
        let far = qq[argmax(&ds)];
        let u = sub(far, cc);
        let nn = accel::norm(&[u.0, u.1]) + 1e-9;
        let u = (u.0 / nn, u.1 / nn);
        let at = (far.0 + u.0 * 1.3 * label_h + 0.0, far.1 + u.1 * 1.3 * label_h + -0.5 * 0.8 * label_h);
        out.push((qq, Role::Specimen));
        out.extend(ptext(lab, at.0, at.1, 0.8 * label_h, Anchor::Centre));
    }
    out
}

#[allow(clippy::too_many_arguments)]
fn plate_taxonomy(items: &[Item], fam: &[usize], bx: [f64; 4], label_h: f64, tr: bool, kref: f64, names: Option<&[String]>) -> Pr {
    let [x0, y0, w, h] = bx;
    if items.is_empty() {
        return Vec::new();
    }
    let nf = fam.iter().max().map(|m| m + 1).unwrap_or(0);
    let members: Vec<Vec<usize>> = (0..nf).map(|g| (0..fam.len()).filter(|&i| fam[i] == g).collect()).collect();
    let gut = 2.6 * label_h;
    let ww = w - gut;
    let mut best: Option<(f64, usize, usize)> = None;
    for cols in 2..=items.len().max(3) {
        let rows: usize = members.iter().filter(|m| !m.is_empty()).map(|m| m.len().div_ceil(cols)).sum();
        let (cw, ch) = (ww / cols as f64, h / rows as f64);
        let score = ((cw / ch) / 1.15).ln().abs();
        if best.is_none_or(|b0| score < b0.0 - 1e-9) {
            best = Some((score, cols, rows));
        }
    }
    let (_, cols, rows) = best.unwrap();
    let (cw, ch) = (ww / cols as f64, h / rows as f64);
    let sc = grid_scale(items, cw, ch, tr);
    let mut out = Vec::new();
    let mut r0 = 0usize;
    for (g, mem) in members.iter().enumerate() {
        if mem.is_empty() {
            continue;
        }
        let nr = mem.len().div_ceil(cols);
        let fy = y0 + r0 as f64 * ch;
        if r0 > 0 {
            out.push((mp::rule(x0, fy, x0 + w, fy), Role::Rule));
        }
        let letter = ((b'A' + g as u8) as char).to_string();
        out.extend(ptext(&letter, x0 + gut * 0.42, fy + 0.30 * ch - 0.8 * label_h, 1.6 * label_h, Anchor::Centre));
        let subt = match names { None => format!("{}", mem.len()), Some(nm) => format!("{} {}", mp::short(&nm[g]), mem.len()) };
        let dx = if names.is_some() { mp::text_width(&subt, 0.6 * label_h) / 2.0 - 0.3 * gut } else { 0.0 };
        out.extend(ptext(&subt, x0 + gut * 0.42 + dx, fy + 0.30 * ch + 1.3 * label_h,
                         (if names.is_some() { 0.6 } else { 0.75 }) * label_h, Anchor::Centre));
        for (j, &i) in mem.iter().enumerate() {
            let (r, c) = (j / cols, j % cols);
            out.extend(cell(&items[i], x0 + gut + c as f64 * cw, fy + r as f64 * ch, cw, ch, sc, tr, kref, label_h));
        }
        r0 += nr;
    }
    out
}

fn plate_hist(values: &[f64], labels: &[String], bx: [f64; 4], what: &str, style: &str, label_h: f64) -> Pr {
    let [x0, y0, w, h] = bx;
    if values.is_empty() {
        return Vec::new();
    }
    let logx = what == "length";
    let u: Vec<f64> = if logx { values.iter().map(|&v| maximum(v, 1e-3).ln()).collect() } else { values.to_vec() };
    let nb = (pyfloat::round((values.len() as f64).sqrt()) + 1).clamp(4, if style == "tally" { 10 } else { 14 }) as usize;
    let lo = u.iter().copied().fold(f64::INFINITY, f64::min);
    let mut hi = u.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    if hi - lo < 1e-9 {
        hi = lo + 1.0;
    }
    let edges = npmath::linspace(lo, hi, nb + 1);
    let bins: Vec<usize> = u.iter().map(|&x| (edges.partition_point(|&e| e <= x) as i64 - 1).clamp(0, nb as i64 - 1) as usize).collect();
    let mut cnt = vec![0usize; nb];
    for &bb in &bins {
        cnt[bb] += 1;
    }
    let (bx0, bx1) = (x0 + 1.0, x0 + w - 1.0);
    let base = y0 + h - 1.8 * label_h;
    let top = y0 + 1.6 * label_h;
    let bw = (bx1 - bx0) / nb as f64;
    let unit = if logx { "MM, LOG" } else { "DEG" };
    let mut out = ptext(&format!("{} ({unit})  N {}", what.to_uppercase(), values.len()), x0, y0, 0.75 * label_h, Anchor::Left);
    let vmin = values.iter().copied().fold(f64::INFINITY, f64::min);
    let vmax = values.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    out.extend(ptext(&mp::num(vmin, 0), bx0, base + 0.6 * label_h, 0.75 * label_h, Anchor::Left));
    out.extend(ptext(&mp::num(vmax, 0), bx1, base + 0.6 * label_h, 0.75 * label_h, Anchor::Right));
    let mx = (*cnt.iter().max().unwrap()).max(1);
    if style == "tally" {
        let lh = pyfloat::min(pyfloat::min(0.85 * label_h, (base - top) / (mx as f64 * 1.3)),
                              bw / pyfloat::max(mp::text_width("A10", 1.0) * 1.2, 1e-9));
        if lh >= 0.9 {
            out.push((mp::rule(bx0, base, bx1, base), Role::Rule));
            for i in 0..nb {
                let mem: Vec<&String> = (0..bins.len()).filter(|&j| bins[j] == i).map(|j| &labels[j]).collect();
                for (r, lab) in mem.iter().enumerate() {
                    out.extend(ptext(lab, bx0 + (i as f64 + 0.5) * bw, base - 0.4 - (r as f64 + 1.0) * 1.3 * lh, lh, Anchor::Centre));
                }
            }
            return out;
        }
    }
    let uy = (base - top - 1.4 * label_h) / mx as f64;
    let mut pts = vec![(bx0, base)];
    for (i, &c) in cnt.iter().enumerate() {
        let y = base - c as f64 * uy;
        pts.push((bx0 + i as f64 * bw, y));
        pts.push((bx0 + (i as f64 + 1.0) * bw, y));
    }
    pts.push((bx1, base));
    pts.push((bx0, base));
    out.push((pts, Role::Hist));
    for (i, &c) in cnt.iter().enumerate() {
        if c > 0 {
            out.extend(ptext(&c.to_string(), bx0 + (i as f64 + 0.5) * bw, base - c as f64 * uy - 1.3 * label_h, 0.7 * label_h, Anchor::Centre));
        }
    }
    out
}

/// `plate_strip(sp_all, sp, labels, box, label_h)`: the line laid straight, cut as the plate.
fn plate_strip(sp_all: &[Specimen], sp: &[Specimen], labels: &[String], bx: [f64; 4], label_h: f64) -> Pr {
    let [x0, y0, w, h] = bx;
    if sp_all.is_empty() {
        return Vec::new();
    }
    let mut srt: Vec<&Specimen> = sp_all.iter().collect();
    srt.sort_by(|a, b2| a.s0.partial_cmp(&b2.s0).unwrap());
    let (mut pieces, mut chords): (Vec<(&Specimen, Vec<Pt>)>, Vec<f64>) = (Vec::new(), Vec::new());
    for t in srt {
        let p = &t.p;
        if p.len() < 2 {
            continue;
        }
        let mut d = sub(p[p.len() - 1], p[0]);
        let mut c = npmath::hypot(d.0, d.1);
        if c < 1e-9 {
            let ds: Vec<f64> = p.iter().map(|q| { let (dx, dy) = sub(*q, p[0]); (dx * dx + dy * dy).sqrt() }).collect();
            d = sub(p[argmax(&ds)], p[0]);
            c = 0.0;
        }
        let q0: Vec<Pt> = p.iter().map(|q| sub(*q, p[0])).collect();
        pieces.push((t, kitmods::rot(&q0, -d.1.atan2(d.0))));
        chords.push(c);
    }
    if pieces.is_empty() {
        return Vec::new();
    }
    let head = 1.6 * label_h;
    let lh = 0.7 * label_h;
    let lab_of = |t: &Specimen| -> Option<&String> { sp.iter().position(|u| u.a == t.a).map(|i| &labels[i]) };
    let ext: Vec<(f64, f64, f64)> = pieces.iter().zip(&chords).map(|((_, q), &c)| {
        let ymin = q.iter().map(|p| p.1).fold(f64::INFINITY, f64::min);
        let ymax = q.iter().map(|p| p.1).fold(f64::NEG_INFINITY, f64::max);
        (if c == 0.0 { ptpx(q) } else { c }, pyfloat::max(-ymin, 0.0), pyfloat::max(ymax, 0.0))
    }).collect();
    let mx = |it: &mut dyn Iterator<Item = f64>| it.fold(f64::NAN, |a, v| if a.is_nan() || v > a { v } else { a });
    type Meta = (f64, f64, Vec<Option<usize>>, f64);
    let lay = |k: f64| -> (Vec<Vec<usize>>, Vec<Meta>, f64) {
        let (mut rows, mut cur, mut xw): (Vec<Vec<usize>>, Vec<usize>, f64) = (Vec::new(), Vec::new(), 0.0);
        for (i, e) in ext.iter().enumerate() {
            if !cur.is_empty() && xw + e.0 * k > w - 2.0 {
                rows.push(std::mem::take(&mut cur));
                xw = 0.0;
            }
            cur.push(i);
            xw += e.0 * k;
        }
        rows.push(cur);
        let (mut tot, mut meta) = (head, Vec::new());
        for r in &rows {
            let up_ = mx(&mut r.iter().map(|&i| ext[i].1)) * k;
            let dn_ = mx(&mut r.iter().map(|&i| ext[i].2)) * k;
            let (mut ends, mut x, mut slots): (Vec<f64>, f64, Vec<Option<usize>>) = (Vec::new(), 0.0, Vec::new());
            for &i in r {
                let xc = x + ext[i].0 * k / 2.0;
                x += ext[i].0 * k;
                let Some(lab) = lab_of(pieces[i].0) else {
                    slots.push(None);
                    continue;
                };
                let half = mp::text_width(lab, lh) / 2.0;
                let j = ends.iter().position(|&e| xc - half > e + 0.35 * lh).unwrap_or(ends.len());
                if j == ends.len() {
                    ends.push(-1e9);
                }
                ends[j] = xc + half;
                slots.push(Some(j));
            }
            let rh = up_ + dn_ + (0.6 + 1.3 * ends.len().max(1) as f64) * lh + 0.8 * label_h;
            meta.push((up_, dn_, slots, rh));
            tot += rh;
        }
        (rows, meta, tot)
    };
    let (mut lo, mut hi): (f64, f64) = (1e-4, 1e2);
    for _ in 0..50 {
        let mid = (lo * hi).sqrt();
        let l1 = lay(mid);
        if l1.2 <= h && lay(mid).0.len() <= 4 { lo = mid; } else { hi = mid; }
    }
    let k = lo;
    let (rows, meta, _) = lay(k);
    let mut out = ptext("THE LINE LAID STRAIGHT, CUT AS THE PLATE", x0, y0, 0.75 * label_h, Anchor::Left);
    let mut y = y0 + head;
    let tk = 0.9 * lh;
    for (r, (up_, dn_, slots, rh)) in rows.iter().zip(&meta) {
        let base = y + up_;
        let mut x = x0 + 1.0;
        let mut line: Vec<Pt> = Vec::new();
        for (n, &i) in r.iter().enumerate() {
            let ((t, q), c) = (&pieces[i], chords[i]);
            let mut qq: Vec<Pt> = q.iter().map(|p| (p.0 * k + x, p.1 * k + base)).collect();
            if c == 0.0 {
                let m0 = qq.iter().map(|p| p.0).fold(f64::INFINITY, f64::min);
                let d = m0 - x;
                for p in &mut qq {
                    p.0 -= d;
                }
            }
            if line.is_empty() { line.extend(qq); } else { line.extend_from_slice(&qq[1..]); }
            if n > 0 {
                out.push((mp::rule(x, base - 0.5 * tk, x, base + 0.5 * tk), Role::Rule));
            }
            let xc = x + ext[i].0 * k / 2.0;
            x += ext[i].0 * k;
            if let Some(sl) = slots[n] {
                out.extend(ptext(lab_of(t).unwrap(), xc, base + dn_ + 0.6 * lh + sl as f64 * 1.3 * lh, lh, Anchor::Centre));
            }
        }
        out.push((line, Role::Specimen));
        y += rh;
    }
    out.retain(|(p, _)| p.len() >= 2);
    out
}

// ---------------------------------------------------------------------------
// index numbers that avoid each other and the line
// ---------------------------------------------------------------------------

type Rect = (f64, f64, f64, f64);

fn rect_dist(p: Pt, r: Rect) -> f64 {
    let dx = maximum((p.0 - r.0).abs() - r.2, 0.0);
    let dy = maximum((p.1 - r.1).abs() - r.3, 0.0);
    npmath::hypot(dx, dy)
}

fn rect_gap(a: Rect, b2: Rect) -> f64 {
    let dx = pyfloat::max((a.0 - b2.0).abs() - a.2 - b2.2, 0.0);
    let dy = pyfloat::max((a.1 - b2.1).abs() - a.3 - b2.3, 0.0);
    if dx > 0.0 || dy > 0.0 {
        pyfloat::hypot(dx, dy)
    } else {
        -pyfloat::min(a.2 + b2.2 - (a.0 - b2.0).abs(), a.3 + b2.3 - (a.1 - b2.1).abs())
    }
}

/// `np.linspace(p, q, 7)[2:-1]` (numpy's array linspace: `i * step + start`, or `(i / div) * delta + start`
/// when any step is zero).
fn seg_points(p: Pt, q: Pt) -> Vec<Pt> {
    let d = sub(q, p);
    let st = (d.0 / 6.0, d.1 / 6.0);
    let zero = st.0 == 0.0 || st.1 == 0.0;
    (2..6).map(|i| {
        let fi = i as f64;
        if zero { ((fi / 6.0) * d.0 + p.0, (fi / 6.0) * d.1 + p.1) } else { (fi * st.0 + p.0, fi * st.1 + p.1) }
    }).collect()
}

/// `place_labels(M, ss, labels, label_h=, tick=1.6, avoid=, extra_pts=, bounds=)`: the polylines.
#[allow(clippy::too_many_arguments)]
fn place_labels(m: &Measured, ss: &[f64], labels: &[String], label_h: f64, avoid: bool, extra: Option<&[Pt]>,
                bounds: Option<[f64; 4]>) -> Vec<Poly> {
    let tick = 1.6;
    if !avoid {
        return mp::index_on_drawing(m, ss, labels, label_h, tick);
    }
    let mut pts = m.p.clone();
    if let Some(e) = extra {
        pts.extend_from_slice(e);
    }
    let tree = Knn::new(pts.clone(), 1.0);
    let nearest = |q: Pt| -> f64 { tree.query(q, 1)[0].0 };
    let mut rects: Vec<Rect> = Vec::new();
    let mut out = Vec::new();
    let base = tick + 0.6 + 0.55 * label_h;
    for (&s_, lab) in ss.iter().zip(labels) {
        let (p, nrm, _) = mp::at(m, s_);
        let tg = (nrm.1, -nrm.0);
        let (hw, hh) = (mp::text_width(lab, label_h) / 2.0 + 0.25, label_h / 2.0 + 0.25);
        let mut cands: Vec<(f64, Pt)> = Vec::new();
        for (k, &fk) in [1.0, 1.4, 1.9, 2.6, 3.5, 4.6, 6.0, 8.0].iter().enumerate() {
            for &t in &[0.0, 0.8, -0.8, 1.6, -1.6, 2.4, -2.4f64] {
                for sg in [1.0, -1.0] {
                    let c = (p.0 + sg * nrm.0 * base * fk + tg.0 * t * 2.0 * hw, p.1 + sg * nrm.1 * base * fk + tg.1 * t * 2.0 * hw);
                    cands.push((k as f64 + 0.6 * t.abs(), c));
                }
            }
        }
        cands.sort_by(|a, b2| a.0.partial_cmp(&b2.0).unwrap());
        let mut best: Option<(f64, (Rect, Pt))> = None;
        let mut pick: Option<(Rect, Pt)> = None;
        for &(_, c) in &cands {
            let rect = (c.0, c.1, hw, hh);
            if let Some([bx0, by0, bw, bh]) = bounds {
                if c.0 - hw < bx0 - 2.0 || c.0 + hw > bx0 + bw + 2.0 || c.1 - hh < by0 - 2.0 || c.1 + hh > by0 + bh + 2.0 {
                    continue;
                }
            }
            // query_ball_point(c, r): the points with fma(dy, dy, dx * dx) <= r * r; only their minimum counts
            let r = hw + hh + 2.0;
            let r2 = r * r;
            let mut lc = f64::INFINITY;
            let mut any = false;
            for &q in &pts {
                let (dx, dy) = (q.0 - c.0, q.1 - c.1);
                if dy.mul_add(dy, dx * dx) <= r2 {
                    any = true;
                    lc = minimum(lc, rect_dist(q, rect));
                }
            }
            if !any {
                lc = 9.0;
            }
            let q = (mp::clip(p.0, c.0 - hw, c.0 + hw), mp::clip(p.1, c.1 - hh, c.1 + hh));
            let seg = seg_points(p, q);
            let dl = sub(q, p);
            let lead = accel::norm(&[dl.0, dl.1]);
            if lead > 2.5 {
                let dm = seg.iter().map(|&x| nearest(x)).fold(f64::INFINITY, minimum);
                lc = pyfloat::min(lc, dm + 0.25);
            }
            let gc = rects.iter().map(|&r0| rect_gap(rect, r0)).fold(None, |a: Option<f64>, v| Some(match a { None => v, Some(a) => pyfloat::min(a, v) })).unwrap_or(9.0);
            let score = pyfloat::min(lc - 0.35, gc - 0.6);
            if score >= 0.0 {
                pick = Some((rect, q));
                break;
            }
            if best.is_none_or(|b0| score > b0.0) {
                best = Some((score, (rect, q)));
            }
        }
        let (rect, q) = pick.unwrap_or_else(|| best.unwrap().1);
        rects.push(rect);
        let d = sub(q, p);
        let dn = accel::norm(&[d.0, d.1]);
        if dn > 1.0 {
            let u = (d.0 / dn, d.1 / dn);
            out.push(vec![(p.0 + u.0 * 0.5, p.1 + u.1 * 0.5), (q.0 - u.0 * 0.15, q.1 - u.1 * 0.15)]);
        }
        out.extend(mp::text(lab, rect.0, rect.1 - label_h / 2.0, label_h, Anchor::Centre));
    }
    out
}

// ---------------------------------------------------------------------------
// rechain
// ---------------------------------------------------------------------------

fn rechain_order(sp: &[Specimen], order: &str, m: &Measured, rng: &mut super::nprandom::Rng) -> Result<Vec<usize>, String> {
    let n = sp.len();
    let mut idx: Vec<usize> = (0..n).collect();
    let by2 = |a: (f64, f64), b2: (f64, f64)| a.0.partial_cmp(&b2.0).unwrap().then(a.1.partial_cmp(&b2.1).unwrap());
    Ok(match order {
        "time" => idx,
        "reverse" => idx.into_iter().rev().collect(),
        "turning" => {
            idx.sort_by(|&a, &b2| by2((sp[a].turn.abs(), sp[a].s0), (sp[b2].turn.abs(), sp[b2].s0)));
            idx
        }
        "length" => {
            idx.sort_by(|&a, &b2| by2((sp[a].length, sp[a].s0), (sp[b2].length, sp[b2].s0)));
            idx
        }
        "family" => {
            let fm = families(sp, 5);
            idx.sort_by(|&a, &b2| fm[a].cmp(&fm[b2]).then(sp[a].s0.partial_cmp(&sp[b2].s0).unwrap()));
            idx
        }
        "shuffle" => rng.permutation(n),
        "sign" => {
            let mut pos: Vec<usize> = idx.iter().copied().filter(|&i| sp[i].turn >= 0.0).collect();
            let mut neg: Vec<usize> = idx.iter().copied().filter(|&i| sp[i].turn < 0.0).collect();
            pos.sort_by(|&a, &b2| sp[a].s0.partial_cmp(&sp[b2].s0).unwrap());
            neg.sort_by(|&a, &b2| sp[a].s0.partial_cmp(&sp[b2].s0).unwrap());
            let (mut pi, mut ni) = (0, 0);
            let mut out = Vec::new();
            while pi < pos.len() || ni < neg.len() {
                if pi < pos.len() { out.push(pos[pi]); pi += 1; }
                if ni < neg.len() { out.push(neg[ni]); ni += 1; }
            }
            out
        }
        "match" => {
            let k = &m.kappa;
            let ks: Vec<f64> = sp.iter().map(|t| npmath::mean(&k[t.a..(t.a + 4).min(t.b)])).collect();
            let ke: Vec<f64> = sp.iter().map(|t| npmath::mean(&k[t.b.saturating_sub(4).max(t.a)..t.b])).collect();
            let mut out = vec![0usize];
            let mut left: Vec<usize> = (1..n).collect();
            while !left.is_empty() {
                let cur = *out.last().unwrap();
                let mut bj = 0;
                for j in 1..left.len() {
                    let (a, c) = (left[j], left[bj]);
                    if by2(((ks[a] - ke[cur]).abs(), sp[a].s0), ((ks[c] - ke[cur]).abs(), sp[c].s0)) == std::cmp::Ordering::Less {
                        bj = j;
                    }
                }
                out.push(left.remove(bj));
            }
            out
        }
        other => return Err(format!("{other}")),
    })
}

fn ext_of(m: &Measured, t: &Specimen) -> Vec<Pt> {
    let (p, mk, a, b2) = (&m.p, &m.mark, t.a, t.b);
    let pre = if a > 0 && mk[a - 1] == mk[a] { p[a - 1] } else { sub(p[a], sub(p[(a + 1).min(b2 - 1)], p[a])) };
    let post = if b2 < p.len() && mk[b2] == mk[b2 - 1] { p[b2] } else {
        let d = sub(p[b2 - 1], p[(b2 as i64 - 2).max(a as i64) as usize]);
        (p[b2 - 1].0 + d.0, p[b2 - 1].1 + d.1)
    };
    let mut v = vec![pre];
    v.extend_from_slice(&p[a..b2]);
    v.push(post);
    v
}

fn tangent(m: &Measured, i: usize, win: f64) -> Pt {
    let (mk, n) = (&m.mark, m.p.len());
    let k = pyfloat::round(win / m.h).max(1) as usize;
    let mut lo = i;
    while lo > 0 && i - lo < k && mk[lo - 1] == mk[i] {
        lo -= 1;
    }
    let mut hi = i;
    while hi < n - 1 && hi - i < k && mk[hi + 1] == mk[i] {
        hi += 1;
    }
    if hi == lo {
        return (1.0, 0.0);
    }
    let d = sub(m.p[hi], m.p[lo]);
    let nn = accel::norm(&[d.0, d.1]) + 1e-12;
    (d.0 / nn, d.1 / nn)
}

fn ang(v: Pt) -> f64 {
    v.1.atan2(v.0)
}

struct Chain {
    p: Vec<Pt>,
    ids: Vec<usize>,
    src: Vec<usize>,
    spans: BTreeMap<usize, (usize, usize)>,
}

/// `rechain(M, sp, seq, rotate=, mirror=, blend=, win=1.0)`.
fn rechain(m: &Measured, sp: &[Specimen], seq: &[usize], rotate: bool, mirror: bool, blend: f64) -> Chain {
    let win = 1.0;
    let (mut pts, mut ids, mut src, mut joins) = (Vec::<Pt>::new(), Vec::new(), Vec::new(), Vec::new());
    let mut spans = BTreeMap::new();
    let (mut exit_v, mut prev_sign): (Pt, Option<f64>) = ((0.0, 0.0), None);
    for &sid in seq {
        let t = &sp[sid];
        let mut e = ext_of(m, t);
        let mut sign = if t.turn >= 0.0 { 1.0 } else { -1.0 };
        let mut a = [1.0, 0.0, 0.0, 1.0];
        let v_in = tangent(m, t.a, win);
        if mirror && prev_sign == Some(sign) {
            let a2 = 2.0 * ang(v_in);
            let (c, s2) = (pyfloat::cos(a2), pyfloat::sin(a2));
            a = [c, s2, s2, -c];
            sign = -sign;
        }
        if let Some(&last) = pts.last() {
            if rotate {
                let w_in = matvec2(a, v_in);
                let th = ang(exit_v) - ang(w_in);
                let (c, s2) = (pyfloat::cos(th), pyfloat::sin(th));
                let r = [c, -s2, s2, c];
                // (2, 2) @ (2, 2): rows of r through Accelerate's rule
                let rows = matmul_n22(&[(r[0], r[1]), (r[2], r[3])], a);
                a = [rows[0].0, rows[0].1, rows[1].0, rows[1].1];
            }
            let e0 = e[0];
            let d: Vec<Pt> = e.iter().map(|q| sub(*q, e0)).collect();
            e = matmul_n22(&d, [a[0], a[2], a[1], a[3]]).into_iter().map(|q| (q.0 + last.0, q.1 + last.1)).collect();
            joins.push(pts.len());
        }
        let i0 = pts.len();
        pts.extend_from_slice(&e[1..e.len() - 1]);
        ids.extend(std::iter::repeat(sid).take(e.len() - 2));
        src.extend(t.a..t.b);
        spans.insert(sid, (i0, pts.len()));
        let bb = t.b;
        let nxt = if bb < m.p.len() && m.mark[bb] == m.mark[bb - 1] { bb } else { bb - 1 };
        exit_v = matvec2(a, tangent(m, nxt, win));
        prev_sign = Some(sign);
    }
    let mut p = pts;
    if blend > 0.0 && !joins.is_empty() && p.len() > 8 {
        let sv = arclength(&p);
        let ds: Vec<f64> = sv.windows(2).map(|w| w[1] - w[0]).collect();
        let h = pyfloat::max(npmath::median(&ds), 1e-6);
        let sig = pyfloat::max(blend / h / 2.0, 1.0);
        let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
        let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
        let (smx, smy) = (gaussian_filter1d(&xs, sig, Mode::Nearest), gaussian_filter1d(&ys, sig, Mode::Nearest));
        let mut wgt = vec![0.0f64; p.len()];
        for &jn in &joins {
            for (i, wv) in wgt.iter_mut().enumerate() {
                let z = (sv[i] - sv[jn]) / blend;
                *wv = maximum(*wv, (-0.5 * (z * z)).exp());
            }
        }
        let n = wgt.len();
        wgt[0] = 0.0;
        wgt[n - 1] = 0.0;
        p = p.iter().enumerate().map(|(i, q)| (q.0 + wgt[i] * (smx[i] - q.0), q.1 + wgt[i] * (smy[i] - q.1))).collect();
    }
    Chain { p, ids, src, spans }
}

/// `_chain_mark(M, ch, template, meta)`.
fn chain_mark(mpl: &MPlus, ch: &Chain, tmpl: &[String], part: usize, measure: bool) -> Mark {
    let mut mk = Mark::new(ch.p.clone());
    for c in tmpl {
        if let Some(v) = mpl.ch.get(c) {
            mk.ch.insert(c.clone(), ch.src.iter().map(|&i| v[i]).collect());
        }
    }
    mk.ch.insert("mn_specimen".into(), ch.ids.iter().map(|&i| i as f64).collect());
    mk.part = part;
    mk.meta.voices = Some(std::sync::Arc::new(mpl.m.voices.clone()));
    if measure {
        mk.meta.mrole = Some("rechain");
        mk.meta.vrole = Some("rechain");
    }
    mk
}

// ---------------------------------------------------------------------------
// modulators
// ---------------------------------------------------------------------------

/// A measure_next spec this file does not run.
pub fn unported_params(id: &str, spec: &Map<String, Value>) -> Option<String> {
    let _ = (id, spec);
    None
}

/// `measure_next(ctx, marks, ...)`.
pub fn measure_next(ctx: &Ctx, sp_: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    if live_of(&marks).is_empty() {
        return Ok(marks);
    }
    let tmpl = mp::template(&marks);
    let part = marks[0].part;
    let [x0, y0, w, h] = ctx.box_;
    let (page, split) = (s(sp_, "page"), f(sp_, "split"));
    let label_h = f(sp_, "label_h");
    let mut rbox = None;
    let (dbox, mut pbox) = if page == "margin" {
        let pad = 0.04 * h;
        ([x0, y0, w, h * (1.0 - split) - pad / 2.0], [x0, y0 + h * (1.0 - split) + pad / 2.0, w, h * split - pad / 2.0])
    } else if page == "triptych" {
        let pad = 0.035 * w;
        let side = (1.0 - split) / 2.0;
        rbox = Some([x0 + w * (side + split) + pad / 2.0, y0, w * side - pad / 2.0, h]);
        ([x0, y0, w * side - pad / 2.0, h], [x0 + w * side + pad / 2.0, y0, w * split - pad, h])
    } else {
        let pad = 0.04 * w;
        ([x0, y0, w * (1.0 - split) - pad / 2.0, h], [x0 + w * (1.0 - split) + pad / 2.0, y0, w * split - pad / 2.0, h])
    };
    let drawing = mp::refit(&marks, dbox);
    let Some(mpl) = measure_plus(&drawing) else { return Ok(marks) };
    let m = &mpl.m;
    let (cut, grain) = (s(sp_, "cut"), f(sp_, "grain"));
    let sp_all = cut_specimens(&mpl, cut, grain)?;
    if sp_all.is_empty() {
        return Ok(drawing);
    }
    let gk: Vec<f64> = gaussian_filter1d(&m.kappa, 2.0, Mode::Nearest).into_iter().map(f64::abs).collect();
    let kref = pyfloat::max(percentile(&gk, 97.0), 1e-9);
    let hist = s(sp_, "hist");
    let mut hb = None;
    if hist != "none" {
        let hh = pyfloat::max(0.2 * pbox[3], 6.0 * label_h);
        hb = Some([pbox[0], pbox[1] + pbox[3] - hh, pbox[2], hh]);
        pbox = [pbox[0], pbox[1], pbox[2], pbox[3] - hh - 0.03 * pbox[3]];
    }
    let plate = s(sp_, "plate");
    let cells = int(sp_, "cells") as usize;
    let (sp, labels, fam, fam_names): (Vec<Specimen>, Vec<String>, Vec<usize>, Option<Vec<String>>) = if plate == "taxonomy" {
        let sp0 = mp::order_specimens(sp_all.clone(), "time", cells);
        let (fam_, names) = if s(sp_, "group") == "hand" {
            let mut seen: Vec<i64> = sp0.iter().map(|t| t.voice).collect();
            seen.sort();
            seen.dedup();
            let first = |v: i64| sp0.iter().filter(|t| t.voice == v).map(|t| t.s0).fold(f64::INFINITY, |a, x| if x < a { x } else { a });
            seen.sort_by(|&a, &b2| first(a).partial_cmp(&first(b2)).unwrap());
            let fam_: Vec<usize> = sp0.iter().map(|t| seen.iter().position(|&v| v == t.voice).unwrap()).collect();
            let names: Vec<String> = seen.iter().map(|&v| if (v as usize) < m.voices.len() { m.voices[v as usize].clone() } else { "?".into() }).collect();
            (fam_, Some(names))
        } else {
            (families(&sp0, int(sp_, "families") as usize), None)
        };
        let mut order: Vec<usize> = (0..sp0.len()).collect();
        order.sort_by(|&a, &b2| fam_[a].cmp(&fam_[b2]).then(sp0[a].s0.partial_cmp(&sp0[b2].s0).unwrap()));
        let sp: Vec<Specimen> = order.iter().map(|&i| sp0[i].clone()).collect();
        let fam: Vec<usize> = order.iter().map(|&i| fam_[i]).collect();
        let mut cnt: BTreeMap<usize, usize> = BTreeMap::new();
        let labels = fam.iter().map(|&fv| {
            let c = cnt.entry(fv).or_insert(0);
            *c += 1;
            format!("{}{}", (b'A' + fv as u8) as char, c)
        }).collect();
        (sp, labels, fam, names)
    } else {
        let sp = mp::order_specimens(sp_all.clone(), s(sp_, "order"), cells);
        let labels = (0..sp.len()).map(|i| format!("{:02}", i + 1)).collect();
        (sp, labels, Vec::new(), None)
    };
    let degrees = b(sp_, "degrees");
    let plate_labels: Vec<String> = sp.iter().zip(&labels).map(|(t, lab)| {
        if degrees && (plate == "grid" || plate == "frieze") { format!("{lab} {:+.0}", pyfloat::degrees(t.turn)) } else { lab.clone() }
    }).collect();
    let norm = s(sp_, "norm");
    let norm = if plate == "taxonomy" && norm == "chord" { "axis+size" } else { norm };
    let items = sp.iter().zip(&plate_labels).map(|(t, lab)| {
        Ok(Item { q: norm_geom(&t.p, norm)?, k: m.kappa[t.a..t.b].to_vec(), label: lab.clone() })
    }).collect::<Result<Vec<Item>, String>>()?;
    let tr = b(sp_, "trace");
    let mut pr = match plate {
        "grid" => plate_grid(&items, pbox, label_h, tr, kref),
        "frieze" => plate_frieze(&items, pbox, label_h, tr, kref),
        "exploded" => plate_exploded(&sp, &labels, pbox, mp::mean0(&m.p), f(sp_, "explode"), f(sp_, "cap"), label_h),
        _ => plate_taxonomy(&items, &fam, pbox, label_h, tr, kref, fam_names.as_deref()),
    };
    if let Some(hb) = hb {
        if hist == "strip" {
            pr.extend(plate_strip(&sp_all, &sp, &labels, hb, label_h));
        } else {
            let vals: Vec<f64> = sp.iter().map(|t| if hist == "length" { t.length } else { pyfloat::degrees(t.turn) }).collect();
            pr.extend(plate_hist(&vals, &labels, hb, hist, s(sp_, "hist_style"), label_h));
        }
    }
    // _hand_roles: the lines whose role is not kept straight, redrawn through the hand
    if let Some(hand) = sp_["drawn_by"].as_str().filter(|h| !h.is_empty()) {
        let ks: &[Role] = match s(sp_, "straight") {
            "rules+labels" => &[Role::Rule, Role::Label],
            "labels" => &[Role::Label],
            "rules+labels+specimens" => &[Role::Rule, Role::Label, Role::Specimen],
            _ => &[],
        };
        let idx: Vec<usize> = (0..pr.len()).filter(|&i| !ks.contains(&pr[i].1) && pr[i].0.len() >= 2).collect();
        if !idx.is_empty() {
            let g = ctx.use_hand(hand)?;
            let mut rng = ctx.rng(&[Tag::Str("drawn_by"), Tag::Str(hand)]);
            let red = super::kitdrawn::hand_drawn(idx.iter().map(|&i| pr[i].0.clone()).collect(), &g, &mut rng, f(sp_, "amount"),
                                                  f(sp_, "keep"), None)?;
            for (i, q) in idx.into_iter().zip(red) {
                pr[i].0 = q;
            }
        }
    }
    let mut out: Vec<Mark> = Vec::new();
    let mut extra: Option<Vec<Pt>> = None;
    let shadow = s(sp_, "shadow");
    if shadow != "none" {
        let gap = if shadow == "turns" { 0.6 } else { 1.2 };
        let pairs = mp::shadow_lines(m, "kappa", shadow, gap, f(sp_, "shadow_gain"), None);
        let (rings, opened) = mp::merged_rings(&pairs, 1.0, "beads")?;
        if !rings.is_empty() {
            extra = Some(rings.iter().flatten().copied().collect());
        }
        let mut all = rings;
        all.extend(opened);
        out.extend(mp::new_marks_src(all, &tmpl, "shadow", part, m));
    } else {
        out.extend(drawing.iter().cloned());
    }
    let numbers = s(sp_, "numbers");
    let (index_h, avoid) = (f(sp_, "index_h"), b(sp_, "avoid"));
    let mut idx = Vec::new();
    if numbers == "all" || numbers == "drawing" {
        let ss: Vec<f64> = sp.iter().map(|t| t.s_mid).collect();
        idx = place_labels(m, &ss, &labels, index_h, avoid, extra.as_deref(), Some(dbox));
    }
    let (polys, proles): (Vec<Poly>, Vec<Role>) = pr.into_iter().filter(|(p, _)| p.len() >= 2).unzip();
    let mut charts = mp::new_marks(polys, &tmpl, "chart", part);
    for (mk, r) in charts.iter_mut().zip(&proles) {
        mk.meta.plate_role = Some(match r {
            Role::Specimen => "specimen",
            Role::Trace => "trace",
            Role::Rule => "rule",
            Role::Label => "label",
            Role::Hist => "hist",
        });
    }
    out.extend(charts);
    out.extend(mp::new_marks(idx, &tmpl, "index", part));
    if let Some(rbox) = rbox {
        let mut rng = ctx.rng(&[super::kit::Tag::Str("rechain")]);
        let seq = rechain_order(&sp_all, s(sp_, "rechain"), m, &mut rng)?;
        let ch = rechain(m, &sp_all, &seq, true, b(sp_, "mirror"), f(sp_, "blend"));
        let mk = chain_mark(&mpl, &ch, &tmpl, part, true);
        let mk2 = mp::refit(std::slice::from_ref(&mk), rbox).remove(0);
        let m2 = mp::measure(&[&mk2], None);
        let k_ = kitnib::length(&mk2.points) / pyfloat::max(kitnib::length(&mk.points), 1e-9);
        let s_ch = arclength(&ch.p);
        let mut ss2 = Vec::new();
        for t in &sp {
            let pos = sp_all.iter().position(|u| u.a == t.a).unwrap();
            let (i0, i1) = ch.spans[&pos];
            ss2.push(s_ch[(i0 + i1 - 1) / 2] * k_);
        }
        out.push(mk2);
        if numbers == "all" || numbers == "rechain" {
            let m2 = m2.ok_or("measure_next: the re-chained line has no length")?;
            let idx2 = place_labels(&m2, &ss2, &labels, index_h, avoid, None, Some(rbox));
            out.extend(mp::new_marks(idx2, &tmpl, "index", part));
        }
    }
    Ok(out)
}

/// `measure_next_rechain(ctx, marks, cut=, grain=, order=, rotate=, mirror=, blend=)`.
pub fn measure_next_rechain(ctx: &Ctx, sp_: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    let live: Vec<Mark> = live_of(&marks).into_iter().cloned().collect();
    if live.is_empty() {
        return Ok(marks);
    }
    let tmpl = mp::template(&marks);
    let Some(mpl) = measure_plus(&live) else { return Ok(marks) };
    let sp = cut_specimens(&mpl, s(sp_, "cut"), f(sp_, "grain"))?;
    if sp.len() < 2 {
        return Ok(marks);
    }
    let mut rng = ctx.rng(&[super::kit::Tag::Str("rechain")]);
    let seq = rechain_order(&sp, s(sp_, "order"), &mpl.m, &mut rng)?;
    let ch = rechain(&mpl.m, &sp, &seq, b(sp_, "rotate"), b(sp_, "mirror"), f(sp_, "blend"));
    let mut mk = chain_mark(&mpl, &ch, &tmpl, live[0].part, false);
    mk.meta.vrole = live[0].meta.vrole;
    mk.meta.mrole = live[0].meta.mrole;
    Ok(mp::refit(&[mk], ctx.box_))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn mixed_sum_follows_cpython() {
        assert_eq!(py_sum_mixed(&[]), 0.0);
        assert_eq!(py_sum_mixed(&[(1e16, false), (1.0, false), (-1e16, false)]), 1.0);
        assert_eq!(py_sum_mixed(&[(1e16, true), (1.0, false), (-1e16, false)]), 0.0);
    }

    #[test]
    fn maxclust_numbers_in_order_when_k_covers_n() {
        let z = linkage_ward(&[vec![0.0], vec![1.0], vec![5.0]]);
        assert_eq!(fcluster_maxclust(&z, 3, 3), vec![1, 2, 3]);
        assert_eq!(fcluster_maxclust(&z, 3, 1), vec![1, 1, 1]);
    }
}
