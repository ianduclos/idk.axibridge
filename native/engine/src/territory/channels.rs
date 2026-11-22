//! Meander M1 (engine.js "meander"): seeding the channels from the territory's contours and
//! migrating them (`seedChannels`, `migrate` and their helpers). Geometry only, no ink.

use std::collections::{HashMap, HashSet};

use super::base::*;
use super::Prm;
use crate::jsmath as js;

#[derive(Clone)]
pub struct Chan {
    pub id: usize,
    pub trunk: bool,
    pub ds: f64,
    pub lag: f64,
    pub kl: f64,
    pub neck_w: f64,
    pub pts: Vec<P2>,
    pub alive: bool,
    pub speed: Option<Vec<f32>>,
    pub born: i64,
    pub parent: i64,
    pub max_len: Option<f64>,
    pub full: bool,
    pub captured: bool,
    pub abandoned: bool,
    pub s0: Option<f64>,
    pub cross_at: Option<P2>,
    pub t_draw: i64,
    pub drawn: bool,
    pub present: Option<Vec<P2>>,
    pub present_speed: Vec<f64>,
}

pub fn box_filter(a: &[f64], w: usize) -> Vec<f64> {
    let n = a.len();
    let mut out = vec![0.0; n];
    let h = (w >> 1).max(1);
    let (mut s, mut c) = (0.0, 0.0);
    for v in a.iter().take(n.min(h)) {
        s += v;
        c += 1.0;
    }
    for i in 0..n {
        if i + h < n {
            s += a[i + h];
            c += 1.0;
        }
        if i >= h + 1 {
            s -= a[i - h - 1];
            c -= 1.0;
        }
        out[i] = s / c;
    }
    out
}

pub fn seg_dist(px: f64, py: f64, ax: f64, ay: f64, bx: f64, by: f64) -> f64 {
    let dx = bx - ax;
    let dy = by - ay;
    let l2 = dx * dx + dy * dy;
    let l2 = if l2 == 0.0 || l2.is_nan() { 1.0 } else { l2 };
    let t = clamp(((px - ax) * dx + (py - ay) * dy) / l2, 0.0, 1.0);
    hypot(px - ax - dx * t, py - ay - dy * t)
}

/// A 5 mm grid sampled bilinearly (`activityField`, `workMap`'s `at`).
pub struct Grid5 {
    pub g: Vec<f32>,
    pub gw: usize,
    pub gh: usize,
}

impl Grid5 {
    pub fn at(&self, x: f64, y: f64) -> f64 {
        let cs = 5.0;
        let fx = clamp(x / cs, 0.0, self.gw as f64 - 1.001);
        let fy = clamp(y / cs, 0.0, self.gh as f64 - 1.001);
        let i = fx.floor();
        let j = fy.floor();
        let u = fx - i;
        let v = fy - j;
        let c = j as usize * self.gw + i as usize;
        let g = |k: usize| self.g[k] as f64;
        (g(c) * (1.0 - u) + g(c + 1) * u) * (1.0 - v) + (g(c + self.gw) * (1.0 - u) + g(c + self.gw + 1) * u) * v
    }
}

/// `activityField(seed, contrast)` on the sheet.
pub fn activity_field(seed: f64, contrast: f64) -> Grid5 {
    let (fw, fh) = (W, H);
    let mut r = rng_for(seed, &[6160]);
    let cs = 5.0;
    let gw = (fw / cs).ceil() as usize + 1;
    let gh = (fh / cs).ceil() as usize + 1;
    let mut g = vec![0f32; gw * gh];
    struct Blob {
        x: f64,
        y: f64,
        s: f64,
        w: f64,
    }
    let mut blobs = Vec::new();
    let nb = 2 + if r.next() < 0.5 { 1 } else { 0 };
    for k in 0..nb {
        let x = 30.0 + r.next() * (fw - 60.0);
        let y = 25.0 + r.next() * (fh - 50.0);
        let s = 30.0 + r.next() * 45.0;
        let w = if k > 0 && r.next() < 0.35 { -0.7 } else { 1.0 };
        blobs.push(Blob { x, y, s, w });
    }
    let ra = r.next() * PI;
    let rl = 80.0 + 80.0 * r.next();
    let rx = 50.0 + r.next() * (fw - 100.0);
    let ry = 40.0 + r.next() * (fh - 80.0);
    let rw = 5.0 + 5.0 * r.next();
    let ax = rx - js::cos(ra) * rl / 2.0;
    let ay = ry - js::sin(ra) * rl / 2.0;
    let bx = rx + js::cos(ra) * rl / 2.0;
    let by = ry + js::sin(ra) * rl / 2.0;
    let (mut lo, mut hi) = (1e9f64, -1e9f64);
    for j in 0..gh {
        for i in 0..gw {
            let x = i as f64 * cs;
            let y = j as f64 * cs;
            let mut v = 0.0;
            for b in &blobs {
                v += b.w * js::exp(-((x - b.x) * (x - b.x) + (y - b.y) * (y - b.y)) / (2.0 * b.s * b.s));
            }
            let d = seg_dist(x, y, ax, ay, bx, by);
            v += 0.9 * js::exp(-d * d / (2.0 * rw * rw));
            g[j * gw + i] = v as f32;
            lo = js::min(lo, v);
            hi = js::max(hi, v);
        }
    }
    let span = hi - lo;
    let span = if span == 0.0 || span.is_nan() { 1.0 } else { span };
    for c in g.iter_mut() {
        *c = (0.5 + ((*c as f64 - lo) / span - 0.5) * contrast) as f32;
    }
    Grid5 { g, gw, gh }
}

/// `workMap(snaps, sheet)`.
pub fn work_map(snaps: &[Snap]) -> Grid5 {
    let cs = 5.0;
    let gw = (W / cs).ceil() as usize + 1;
    let gh = (H / cs).ceil() as usize + 1;
    let mut g = vec![0f32; gw * gh];
    for s in snaps {
        for i in 0..s.pts.len() {
            let x = (s.pts[i][0] / cs).floor();
            let y = (s.pts[i][1] / cs).floor();
            if x >= 0.0 && y >= 0.0 && x < gw as f64 && y < gh as f64 {
                let c = y as usize * gw + x as usize;
                let sp = s.speed.get(i).copied().unwrap_or(0.0);
                let sp = if sp.is_nan() { 0.0 } else { sp };
                g[c] = (g[c] as f64 + sp) as f32;
            }
        }
    }
    for _ in 0..3 {
        let mut t = vec![0f32; gw * gh];
        for y in 0..gh as i64 {
            for x in 0..gw as i64 {
                let (mut v, mut n) = (0.0f64, 0.0f64);
                for v2 in -1..=1i64 {
                    for u in -1..=1i64 {
                        let (xx, yy) = (x + u, y + v2);
                        if xx >= 0 && yy >= 0 && xx < gw as i64 && yy < gh as i64 {
                            v += g[(yy as usize) * gw + xx as usize] as f64;
                            n += 1.0;
                        }
                    }
                }
                t[y as usize * gw + x as usize] = (v / n) as f32;
            }
        }
        g = t;
    }
    let mut nz: Vec<f64> = g.iter().map(|&v| v as f64).filter(|&v| v > 0.0).collect();
    nz.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let top = if nz.is_empty() {
        1.0
    } else {
        let v = nz.get((nz.len() as f64 * 0.98).floor() as usize).copied().unwrap_or(0.0);
        if v == 0.0 {
            1.0
        } else {
            v
        }
    };
    for c in g.iter_mut() {
        *c = clamp(*c as f64 / top, 0.0, 1.0) as f32;
    }
    Grid5 { g, gw, gh }
}

fn chain_graph(g: &Graph, turn_max: f64) -> Vec<Vec<P2>> {
    let mut used = vec![false; g.edges.len()];
    let mut chains = Vec::new();
    let tangent_out = |eid: usize, n: usize| {
        let p = edge_from(g, eid, n);
        let k = (p.len() - 1).min(3);
        js::atan2(p[k][1] - p[0][1], p[k][0] - p[0][0])
    };
    let extend = |mut pts: Vec<P2>, mut end: usize, used: &mut Vec<bool>| -> Vec<P2> {
        for _ in 0..4 {
            let node = &g.nodes[end];
            let m = pts.len();
            if node.edges.len() < 2 || m < 4 {
                break;
            }
            let in_a = js::atan2(pts[m - 1][1] - pts[m - 4][1], pts[m - 1][0] - pts[m - 4][0]);
            let mut best = None;
            let mut bs = 1e9;
            for &eid in &node.edges {
                if used[eid] {
                    continue;
                }
                let t = wrap(tangent_out(eid, end) - in_a).abs();
                if t < bs {
                    bs = t;
                    best = Some(eid);
                }
            }
            let Some(best) = best else { break };
            if bs > rad(turn_max) {
                break;
            }
            used[best] = true;
            pts.extend_from_slice(&edge_from(g, best, end)[1..]);
            end = other_end(g, best, end);
        }
        pts
    };
    let mut order: Vec<usize> = (0..g.edges.len()).collect();
    order.sort_by(|&a, &b| {
        let (ea, eb) = (&g.edges[a], &g.edges[b]);
        let d = eb.len - ea.len;
        let d = if d == 0.0 || d.is_nan() { ea.id as f64 - eb.id as f64 } else { d };
        d.partial_cmp(&0.0).unwrap_or(std::cmp::Ordering::Equal)
    });
    for idx in order {
        let e = &g.edges[idx];
        if used[e.id] {
            continue;
        }
        used[e.id] = true;
        let pts = extend(e.pts.clone(), e.b, &mut used);
        let mut rev = pts;
        rev.reverse();
        let mut pts = extend(rev, e.a, &mut used);
        pts.reverse();
        chains.push(pts);
    }
    chains
}

/// `uncoil(P, limit)`.
pub fn uncoil(p: &[P2], limit: f64) -> Vec<P2> {
    let mut q = p.to_vec();
    let mut guard = 0;
    while guard < 40 && q.len() > 30 {
        let (mut s, mut t) = (0.0, 0.0);
        let mut i = q.len() as i64 - 2;
        while i > 1 && s < 40.0 {
            let iu = i as usize;
            s += hypot(q[iu + 1][0] - q[iu][0], q[iu + 1][1] - q[iu][1]);
            t += wrap(js::atan2(q[iu + 1][1] - q[iu][1], q[iu + 1][0] - q[iu][0]) - js::atan2(q[iu][1] - q[iu - 1][1], q[iu][0] - q[iu - 1][0]));
            i -= 1;
        }
        if t.abs() * 180.0 / PI <= limit {
            break;
        }
        let cut = js::max(2.0, js::round(q.len() as f64 * 0.04)) as usize;
        q.truncate(q.len() - cut);
        guard += 1;
    }
    q
}

/// `trimRun(P, m)`: [i0, i1] of the longest run inside the sheet less a margin (i1 < i0 = none).
pub fn trim_run(p: &[P2], m: f64) -> (i64, i64) {
    let ok = |q: &P2| q[0] > m && q[0] < W - m && q[1] > m && q[1] < H - m;
    let (mut b0, mut b1, mut c0) = (0i64, -1i64, -1i64);
    for i in 0..=p.len() {
        if i < p.len() && ok(&p[i]) {
            if c0 < 0 {
                c0 = i as i64;
            }
            continue;
        }
        if c0 >= 0 && i as i64 - 1 - c0 > b1 - b0 {
            b0 = c0;
            b1 = i as i64 - 1;
        }
        c0 = -1;
    }
    (b0, b1)
}

pub fn trim_to_sheet(p: &[P2], m: f64) -> Vec<P2> {
    let (a, b) = trim_run(p, m);
    if b < a {
        return Vec::new();
    }
    p[a as usize..=b as usize].to_vec()
}

/// `noiseWalk(rng, len, x, y, h, F)`; `f` is (x0, y0, x1, y1).
pub fn noise_walk(rng: &mut Rng, len: f64, mut x: f64, mut y: f64, mut h: f64, f: (f64, f64, f64, f64)) -> Vec<P2> {
    let nz = Noise1::new(rng);
    let ph = rng.next() * 100.0;
    let mut pts = vec![[x, y]];
    let mut s = 0.0;
    while s < len {
        h += nz.at(ph + s / 45.0) * 0.12;
        let cx = (f.0 + f.2) / 2.0 - x;
        let cy = (f.1 + f.3) / 2.0 - y;
        if x < f.0 + 25.0 || x > f.2 - 25.0 || y < f.1 + 22.0 || y > f.3 - 22.0 {
            h += clamp(wrap(js::atan2(cy, cx) - h), -0.25, 0.25);
        }
        x += js::cos(h) * 2.0;
        y += js::sin(h) * 2.0;
        pts.push([x, y]);
        s += 2.0;
    }
    pts
}

pub const SHEET_F: (f64, f64, f64, f64) = (0.0, 0.0, W, H);

fn wiggle(p: &[P2], rng: &mut Rng) -> Vec<P2> {
    let nz = Noise1::new(rng);
    let ph = rng.next() * 100.0;
    let lam = 18.0 + 22.0 * rng.next();
    let n = p.len();
    let mut s = 0.0;
    (0..n)
        .map(|i| {
            if i > 0 {
                s += hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]);
            }
            let a = p[i.saturating_sub(1)];
            let b = p[(i + 1).min(n - 1)];
            let l = hypot(b[0] - a[0], b[1] - a[1]);
            let l = if l == 0.0 || l.is_nan() { 1.0 } else { l };
            let d = 1.6 * nz.at(ph + s / lam) * smooth(0.0, 10.0, (i.min(n - 1 - i)) as f64);
            [p[i][0] - (b[1] - a[1]) / l * d, p[i][1] + (b[0] - a[0]) / l * d]
        })
        .collect()
}

pub fn crossings(p: &[P2], q: &[P2]) -> usize {
    let o = |p: &P2, q: &P2, r: &P2| js::sign((q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0]));
    let mut n = 0;
    for i in 1..p.len() {
        for j in 1..q.len() {
            let (a, b, c, d) = (&p[i - 1], &p[i], &q[j - 1], &q[j]);
            if js::max(a[0], b[0]) < js::min(c[0], d[0])
                || js::max(c[0], d[0]) < js::min(a[0], b[0])
                || js::max(a[1], b[1]) < js::min(c[1], d[1])
                || js::max(c[1], d[1]) < js::min(a[1], b[1])
            {
                continue;
            }
            #[allow(clippy::float_cmp)]
            if o(a, b, c) != o(a, b, d) && o(c, d, a) != o(c, d, b) {
                n += 1;
            }
        }
    }
    n
}

/// `near(P, Q, r)`: the share of P's points within r of a point of Q.
fn near(p: &[P2], q: &[P2], r: f64) -> f64 {
    let h = point_hash(q, r, |q| (q[0], q[1]));
    let mut k = 0.0;
    for pt in p {
        let gx = (pt[0] / r).floor();
        let gy = (pt[1] / r).floor();
        let mut f = false;
        'cells: for u in -1..=1 {
            for v in -1..=1 {
                if let Some(b) = h.get(&hkey(gx + u as f64, gy + v as f64)) {
                    for qq in b {
                        if hypot(qq[0] - pt[0], qq[1] - pt[1]) < r {
                            f = true;
                            break 'cells;
                        }
                    }
                }
            }
        }
        if f {
            k += 1.0;
        }
    }
    k / p.len() as f64
}

pub fn curvature_of(p: &[P2]) -> Vec<f64> {
    let n = p.len();
    let mut k = vec![0.0; n];
    for i in 1..n.saturating_sub(1) {
        let ax = p[i][0] - p[i - 1][0];
        let ay = p[i][1] - p[i - 1][1];
        let bx = p[i + 1][0] - p[i][0];
        let by = p[i + 1][1] - p[i][1];
        let den = (hypot(ax, ay) + hypot(bx, by)) / 2.0;
        let den = if den == 0.0 || den.is_nan() { 1.0 } else { den };
        k[i] = wrap(js::atan2(by, bx) - js::atan2(ay, ax)) / den;
    }
    if n > 2 {
        k[0] = k[1];
        k[n - 1] = k[n - 2];
    }
    let mut s = k;
    for _ in 0..2 {
        let t: Vec<f64> = (0..n).map(|i| (s[i.saturating_sub(1)] + 2.0 * s[i] + s[(i + 1).min(n - 1)]) / 4.0).collect();
        s = t;
    }
    s
}

fn infl_count(k: &[f64]) -> i64 {
    let (mut c, mut sg) = (0, 0);
    for &v in k {
        let s = if v > 0.004 {
            1
        } else if v < -0.004 {
            -1
        } else {
            0
        };
        if s != 0 && sg != 0 && s != sg {
            c += 1;
        }
        if s != 0 {
            sg = s;
        }
    }
    c
}

fn mk(trunk: bool, pts: &[P2], id: usize, rng: &mut Rng) -> Chan {
    let ds = if trunk { 2.0 } else { 1.2 };
    let lag = if trunk { 25.0 + 15.0 * rng.next() } else { 8.0 + 7.0 * rng.next() };
    let pts = wiggle(&resample(&smooth_pts(&resample(pts, ds), 2), ds), rng);
    Chan {
        id,
        trunk,
        ds,
        lag,
        kl: 1.0,
        neck_w: if trunk { 5.0 } else { 3.5 },
        pts,
        alive: true,
        speed: None,
        born: 0,
        parent: -1,
        max_len: None,
        full: false,
        captured: false,
        abandoned: false,
        s0: None,
        cross_at: None,
        t_draw: 0,
        drawn: false,
        present: None,
        present_speed: Vec::new(),
    }
}

/// `seedChannels(T, prm, rng)` (source 'territory', the sheet as the field).
pub fn seed_channels(t: &Territory, prm: &Prm, rng: &mut Rng) -> Vec<Chan> {
    let f = SHEET_F;
    let n_ch = clamp(js::round(prm.channels), 2.0, 12.0) as usize;
    let mut out: Vec<Chan> = Vec::new();
    let l = t.labels();
    let mut polys: Vec<Vec<P2>> = Vec::new();
    let inside = |p: &[f64; 3]| p[0] > 6.0 && p[0] < W - 6.0 && p[1] > 6.0 && p[1] < H - 6.0;
    for c in t.contours(&l) {
        let mut cur: Vec<P2> = Vec::new();
        for p in &c.pts {
            if inside(p) {
                cur.push([p[0], p[1]]);
            } else {
                if cur.len() > 8 {
                    polys.push(std::mem::take(&mut cur));
                }
                cur.clear();
            }
        }
        if cur.len() > 8 {
            polys.push(cur);
        }
    }
    let mut chains: Vec<Vec<P2>> = chain_graph(&contour_graph(&polys, 3.5), 110.0)
        .into_iter()
        .map(|p| {
            let mut p = trim_to_sheet(&p, 12.0);
            if p.len() > 20 && dist(&p[0], &p[p.len() - 1]) < 15.0 {
                let k = (p.len() as f64 * (0.25 + 0.2 * rng.next())).floor() as usize;
                let keep = (p.len() as f64 * 0.62).floor() as usize;
                let mut q = p[k..].to_vec();
                q.extend_from_slice(&p[..((k as f64 * 0.3).floor() as usize)]);
                q.truncate(keep);
                p = q;
            }
            p
        })
        .filter(|p| p.len() > 10)
        .collect();
    let lens: Vec<f64> = chains.iter().map(|c| poly_len(c)).collect();
    let mut order: Vec<usize> = (0..chains.len()).collect();
    order.sort_by(|&a, &b| lens[b].partial_cmp(&lens[a]).unwrap_or(std::cmp::Ordering::Equal));
    chains = order.into_iter().map(|i| std::mem::take(&mut chains[i])).collect();

    if !chains.is_empty() && poly_len(&chains[0]) >= 60.0 {
        let c = mk(true, &chains[0], out.len(), rng);
        out.push(c);
    } else {
        let (fw, fh) = (f.2 - f.0, f.3 - f.1);
        let a = rng.next() * PI * 2.0;
        let x = (f.0 + f.2) / 2.0 + js::cos(a) * fw * 0.3 * rng.next();
        let y = (f.1 + f.3) / 2.0 + js::sin(a) * fh * 0.3 * rng.next();
        let len = 160.0 + 120.0 * rng.next();
        let h = rng.next() * PI * 2.0;
        let walk = noise_walk(rng, len, x, y, h, f);
        let p = trim_to_sheet(&walk, 12.0);
        let c = mk(true, &p, out.len(), rng);
        out.push(c);
    }
    // a second river crossing the first once (complexity is always set by the bench's dials)
    {
        let mut r2 = rng_for(t.seed, &[6167]);
        if r2.next() < smooth(0.25, 0.85, prm.complexity) {
            let tp = out[0].pts.clone();
            let m = tp[tp.len() / 2];
            let (e0, e1) = (tp[0], tp[tp.len() - 1]);
            let th = js::atan2(e1[1] - e0[1], e1[0] - e0[0]);
            for _ in 0..8 {
                let side = if r2.next() < 0.5 { 1.0 } else { -1.0 };
                let d = (0.35 + 0.25 * r2.next()) * W;
                let x = m[0] - js::sin(th) * d * side;
                let y = m[1] + js::cos(th) * d * side;
                let turn = (50.0 + 60.0 * r2.next()) * PI / 180.0;
                let h0 = th + if r2.next() < 0.5 { turn } else { -turn };
                let toward = js::sin(th) * side * js::cos(h0) - js::cos(th) * side * js::sin(h0);
                let h = if toward > 0.0 { h0 } else { h0 + PI };
                let len = 180.0 + 120.0 * r2.next();
                let walk = noise_walk(&mut r2, len, clamp(x, 20.0, W - 20.0), clamp(y, 20.0, H - 20.0), h, f);
                let p = trim_to_sheet(&walk, 12.0);
                if poly_len(&p) < 100.0 || crossings(&p, &tp) != 1 {
                    continue;
                }
                let mut c = mk(true, &p, out.len(), rng);
                c.s0 = Some(5.0);
                let mut x_at: Option<(P2, usize, usize)> = None;
                'find: for i in 1..c.pts.len() {
                    for j in 1..tp.len() {
                        if crossings(&[c.pts[i - 1], c.pts[i]], &[tp[j - 1], tp[j]]) != 0 {
                            x_at = Some((c.pts[i], i, j));
                            break 'find;
                        }
                    }
                }
                let Some((xp, xi, xj)) = x_at else { continue };
                if xp[0] < 0.2 * W || xp[0] > 0.8 * W || xp[1] < 0.2 * H || xp[1] > 0.8 * H {
                    continue;
                }
                let cpts = c.pts.clone();
                out.push(c);
                out[0].cross_at = Some(xp);
                let mut rj = rng_for(t.seed, &[6172]);
                for _ in 0..2 {
                    if out.len() >= n_ch {
                        break;
                    }
                    let on_c = rj.next() < 0.5;
                    let host = if on_c { &cpts } else { &tp };
                    let hi = if on_c { xi } else { xj };
                    let q = clamp(hi as f64 + js::round((rj.next() - 0.5) * 16.0), 1.0, host.len() as f64 - 2.0) as usize;
                    let base = js::atan2(host[q + 1][1] - host[q - 1][1], host[q + 1][0] - host[q - 1][0]);
                    let sg = if rj.next() < 0.5 { 1.0 } else { -1.0 };
                    let hh = base + sg * (0.6 + 0.8 * rj.next());
                    let len = 40.0 + 50.0 * rj.next();
                    let walk = noise_walk(&mut rj, len, host[q][0] + js::cos(hh) * 6.0, host[q][1] + js::sin(hh) * 6.0, hh, f);
                    let s = trim_to_sheet(&walk, 12.0);
                    if poly_len(&s) >= 30.0 {
                        let c = mk(false, &s, out.len(), rng);
                        out.push(c);
                    }
                }
                break;
            }
        }
    }
    // graft 0.5: only inherited minors near the trunk, a share of them
    let graft = clamp(prm.graft, 0.0, 1.0);
    let rest: Vec<Vec<P2>> = if graft < 1.0 && !out.is_empty() {
        let tp = out[0].pts.clone();
        chains.iter().skip(1).filter(|p| near(p, &tp, 25.0) > 0.15).cloned().collect()
    } else {
        chains.iter().skip(1).cloned().collect()
    };
    let inherit_cap = if graft < 1.0 { 1 + js::round(graft * (n_ch as f64 - 1.0)) as usize } else { n_ch };
    for p0 in rest {
        if out.len() >= n_ch || out.len() >= inherit_cap {
            break;
        }
        let mut p = p0;
        let len = poly_len(&p);
        if len < 30.0 {
            continue;
        }
        if len > 120.0 {
            let k = ((p.len() as f64 - 120.0) * rng.next()).floor() as usize;
            p = p[k..(k + 121).min(p.len())].to_vec();
        }
        if out.iter().any(|c| near(&p, &c.pts, 5.0) > 0.35) {
            continue;
        }
        let c = mk(false, &p, out.len(), rng);
        out.push(c);
    }
    // top up: minors sprout off the trunk
    let tr = out[0].pts.clone();
    let mut tr_k: Option<Vec<f64>> = None;
    let mut tries = 0;
    while out.len() < n_ch && tries < 12 {
        tries += 1;
        let mut i = 5 + (rng.next() * js::max(1.0, tr.len() as f64 - 10.0)).floor() as usize;
        if graft < 1.0 {
            let k = tr_k.get_or_insert_with(|| curvature_of(&tr).into_iter().map(f64::abs).collect());
            let mut tot = 0.0;
            for q in 5..tr.len().saturating_sub(5) {
                tot += k[q] + 0.01;
            }
            let mut u = rng.next() * tot;
            for q in 5..tr.len().saturating_sub(5) {
                u -= k[q] + 0.01;
                if u <= 0.0 {
                    i = q;
                    break;
                }
            }
        }
        let p = tr[i.min(tr.len() - 2)];
        let q = tr[(i + 1).min(tr.len() - 1)];
        let base = js::atan2(q[1] - p[1], q[0] - p[0]);
        let sg = if rng.next() < 0.5 { 1.0 } else { -1.0 };
        let h = base + sg * (0.6 + 0.8 * rng.next());
        let len = 40.0 + 80.0 * rng.next();
        let walk = noise_walk(rng, len, p[0] + js::cos(h) * 8.0, p[1] + js::sin(h) * 8.0, h, f);
        let pp = trim_to_sheet(&walk, 12.0);
        if poly_len(&pp) < 35.0 || out.iter().any(|c| near(&pp, &c.pts, 6.0) > 0.25) {
            continue;
        }
        let c = mk(false, &pp, out.len(), rng);
        out.push(c);
    }
    for (i, c) in out.iter_mut().enumerate() {
        c.id = i;
        c.max_len = Some(js::min(if c.trunk { 460.0 } else { 230.0 }, 1.9 * poly_len(&c.pts)));
    }
    out
}

#[derive(Clone)]
pub struct Snap {
    pub ch: usize,
    pub t: i64,
    pub pts: Vec<P2>,
    pub speed: Vec<f64>,
    pub infl: i64,
}

#[derive(Clone)]
pub struct Event {
    pub kind: &'static str,
    pub ch: i64,
    pub other: Option<i64>,
    pub t: i64,
    pub at: Option<P2>,
    pub lp: Vec<P2>,
}

pub struct Sim {
    pub steps: i64,
    pub snaps: Vec<Snap>,
    pub events: Vec<Event>,
    pub pairs: Vec<(i64, i64)>,
}

struct Rev {
    ch: usize,
    f0: f64,
    f1: f64,
    t: i64,
}

/// `migrate(chans, A, prm, rng)`.
pub fn migrate(chans: &mut Vec<Chan>, a_f: &Grid5, prm: &Prm, rng: &mut Rng) -> Sim {
    let f = SHEET_F;
    let steps = js::round(180.0 + 420.0 * prm.drift) as i64;
    let ev = clamp(js::round(prm.events), 0.0, 3.0) as usize;
    let cap_cut = [0, 1, 2, 3][ev];
    let cap_refuse = [0, 1, 2, 2][ev];
    let cap_capture = [0, 1, 2, 2][ev];
    let (mut used_cut, mut used_refuse, mut used_capture) = (0, 0, 0);
    let mut snaps: Vec<Snap> = Vec::new();
    let mut events: Vec<Event> = Vec::new();
    let mut stalls: Vec<P2> = Vec::new();
    let mut pairs: Vec<(i64, i64)> = Vec::new();
    let mut rev: Option<Rev> = None;
    if ev >= 1 && rng.next() < 0.5 {
        let ch = if rng.next() < 0.6 { 0 } else { (rng.next() * chans.len() as f64).floor() as usize };
        let f0 = 0.1 + 0.4 * rng.next();
        let f1 = f0 + 0.25 + 0.15 * rng.next();
        let t = js::round(steps as f64 * (0.55 + 0.2 * rng.next())) as i64;
        rev = Some(Rev { ch, f0, f1, t });
    }
    let stall_w = |stalls: &[P2], x: f64, y: f64| {
        let mut d = 1e9;
        for s in stalls {
            let dx = s[0] - x;
            let dy = s[1] - y;
            if dx >= 10.0 || dx <= -10.0 || dy >= 10.0 || dy <= -10.0 {
                continue;
            }
            d = js::min(d, hypot(dx, dy));
        }
        smooth(4.0, 10.0, d)
    };
    let step = |ch: &mut Chan, t: i64, stalls: &[P2], rev: &Option<Rev>| {
        let p = &ch.pts;
        let n = p.len();
        if n < 10 {
            return;
        }
        let kap = curvature_of(p);
        let mut r0 = vec![0.0; n];
        let mut r1 = vec![0.0; n];
        for i in 0..n {
            r0[i] = ch.kl * (0.25 + 1.15 * a_f.at(p[i][0], p[i][1])) * kap[i];
        }
        let dec = js::exp(-ch.ds / ch.lag);
        let (mut num, mut den) = (0.0, 0.0);
        for i in 0..n {
            num = r0[i] + dec * num;
            den = 1.0 + dec * den;
            r1[i] = -r0[i] + 2.5 * num / den;
        }
        if let Some(rv) = rev.as_ref().filter(|rv| rv.ch == ch.id && t >= rv.t) {
            num = 0.0;
            den = 0.0;
            let i0 = (rv.f0 * n as f64).floor() as usize;
            let i1 = (n - 1).min((rv.f1 * n as f64).floor() as usize);
            let mut i = n as i64 - 1;
            while i >= i0 as i64 {
                let iu = i as usize;
                num = r0[iu] + dec * num;
                den = 1.0 + dec * den;
                if iu <= i1 {
                    r1[iu] = -r0[iu] + 2.5 * num / den;
                }
                i -= 1;
            }
        }
        let mut sp = vec![0f32; n];
        let lim = 0.5 * ch.ds;
        let mut q = p.clone();
        for i in 1..n - 1 {
            let pin = smooth(0.0, 6.0, i as f64) * smooth(0.0, 25.0 / ch.ds, (n - 1 - i) as f64);
            let (x, y) = (p[i][0], p[i][1]);
            let edge = smooth(6.0, 20.0, js::min(js::min(x - f.0, f.2 - x), js::min(y - f.1, f.3 - y)));
            let d = clamp(4.0 * r1[i], -lim, lim) * pin * edge * if stalls.is_empty() { 1.0 } else { stall_w(stalls, x, y) };
            let tx = p[i + 1][0] - p[i - 1][0];
            let ty = p[i + 1][1] - p[i - 1][1];
            let tl = hypot(tx, ty);
            let tl = if tl == 0.0 || tl.is_nan() { 1.0 } else { tl };
            q[i][0] = clamp(x + d * ty / tl, f.0 + 6.0, f.2 - 6.0);
            q[i][1] = clamp(y - d * tx / tl, f.1 + 6.0, f.3 - 6.0);
            sp[i] = d.abs() as f32;
        }
        ch.pts = q;
        ch.speed = Some(sp);
    };
    let snap = |ch: &Chan, t: i64, snaps: &mut Vec<Snap>| {
        let k = curvature_of(&ch.pts);
        let speed = match &ch.speed {
            Some(s) => s.iter().map(|&v| v as f64).collect(),
            None => vec![0.0; ch.pts.len()],
        };
        snaps.push(Snap { ch: ch.id, t, pts: ch.pts.clone(), speed, infl: infl_count(&k) });
    };
    let near_stall = |stalls: &[P2], x: f64, y: f64| stalls.iter().any(|s| hypot(s[0] - x, s[1] - y) < 12.0);
    struct Neck {
        ci: usize,
        i: usize,
        cj: usize,
        j: usize,
    }
    let find_necks = |chans: &[Chan], stalls: &[P2]| -> Vec<Neck> {
        let cell = 6.0;
        let key = |x: f64, y: f64| hkey((x / cell).floor(), (y / cell).floor());
        let mut h: HashMap<i64, Vec<(usize, usize)>> = HashMap::new();
        for (ci, ch) in chans.iter().enumerate() {
            for (i, p) in ch.pts.iter().enumerate() {
                if i % 2 == 1 {
                    continue;
                }
                h.entry(key(p[0], p[1])).or_default().push((ci, i));
            }
        }
        let mut found: Vec<Neck> = Vec::new();
        let mut seen: HashSet<(usize, usize)> = HashSet::new();
        for (ci, ch) in chans.iter().enumerate() {
            if !ch.alive {
                continue;
            }
            let n = ch.pts.len();
            let mut i = 6;
            while i + 6 < n {
                let p = ch.pts[i];
                let gx = (p[0] / cell).floor();
                let gy = (p[1] / cell).floor();
                for u in -1..=1 {
                    for v in -1..=1 {
                        let Some(b) = h.get(&hkey(gx + u as f64, gy + v as f64)) else { continue };
                        for &(cj, j) in b {
                            let o = &chans[cj];
                            let pk = (ci.min(cj), ci.max(cj));
                            if seen.contains(&pk) {
                                continue;
                            }
                            if cj == ci {
                                if (j as f64 - i as f64) * ch.ds < 40.0 {
                                    continue;
                                }
                            } else {
                                if o.alive && cj < ci {
                                    continue;
                                }
                                if j < 3 || j as i64 > o.pts.len() as i64 - 4 {
                                    continue;
                                }
                            }
                            let w = if cj == ci { ch.neck_w } else { js::max(ch.neck_w, o.neck_w) };
                            let d = hypot(o.pts[j][0] - p[0], o.pts[j][1] - p[1]);
                            if d >= w || near_stall(stalls, (p[0] + o.pts[j][0]) / 2.0, (p[1] + o.pts[j][1]) / 2.0) {
                                continue;
                            }
                            seen.insert(pk);
                            found.push(Neck { ci, i, cj, j });
                        }
                    }
                }
                i += 2;
            }
        }
        found
    };
    for t in 0..=steps {
        for ch in chans.iter_mut() {
            if !ch.alive {
                continue;
            }
            if let Some(ml) = ch.max_len {
                if ml != 0.0 && t % 3 == 0 && poly_len(&ch.pts) > ml {
                    ch.full = true;
                    continue;
                }
            }
            if ch.full {
                continue;
            }
            step(ch, t, &stalls, &rev);
        }
        if let Some(rv) = rev.as_ref().filter(|rv| rv.t == t) {
            let pts = &chans[rv.ch].pts;
            let at = pts.get((pts.len() as f64 * (rv.f0 + rv.f1) / 2.0).floor() as usize).copied().unwrap_or([0.0, 0.0]);
            events.push(Event { kind: "reversal", ch: rv.ch as i64, other: None, t, at: Some(at), lp: Vec::new() });
        }
        if t % 8 == 0 || t == steps {
            for ch in chans.iter() {
                if ch.alive {
                    snap(ch, t, &mut snaps);
                }
            }
        }
        if t % 5 == 0 {
            let mut edited: HashSet<usize> = HashSet::new();
            for nk in find_necks(chans, &stalls) {
                if edited.contains(&nk.ci) || edited.contains(&nk.cj) {
                    continue;
                }
                edited.insert(nk.ci);
                edited.insert(nk.cj);
                if t < 15 {
                    let p = chans[nk.ci].pts[nk.i];
                    let q = chans[nk.cj].pts[nk.j];
                    stalls.push([(p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0]);
                    continue;
                }
                // editor(nk, t)
                let p = chans[nk.ci].pts[nk.i];
                let q = chans[nk.cj].pts[nk.j];
                let (mx, my) = ((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0);
                let mut stall = |stalls: &mut Vec<P2>, events: &mut Vec<Event>, pairs: &mut Vec<(i64, i64)>, a: i64, b: i64| {
                    stalls.push([mx, my]);
                    if used_refuse < cap_refuse {
                        used_refuse += 1;
                        events.push(Event { kind: "refuse", ch: a, other: Some(b), t, at: Some([mx, my]), lp: Vec::new() });
                        if a != b {
                            pairs.push((a, b));
                        }
                    }
                };
                if nk.ci == nk.cj {
                    let a = &chans[nk.ci];
                    let lp = a.pts[nk.i..=nk.j].to_vec();
                    let c = centroid(&lp);
                    let mut od = 1e9;
                    for (oi, o) in chans.iter().enumerate() {
                        if oi == nk.ci {
                            continue;
                        }
                        let mut k = 0;
                        while k < o.pts.len() {
                            od = js::min(od, hypot(o.pts[k][0] - c[0], o.pts[k][1] - c[1]));
                            k += 3;
                        }
                    }
                    if used_cut < cap_cut && od > 12.0 && a_f.at(c[0], c[1]) < 0.8 {
                        used_cut += 1;
                        let a = &mut chans[nk.ci];
                        let mut np = a.pts[..=nk.i].to_vec();
                        np.extend_from_slice(&a.pts[nk.j..]);
                        a.pts = np;
                        let id = a.id as i64;
                        events.push(Event { kind: "cutoff", ch: id, other: None, t, at: Some([mx, my]), lp });
                    } else {
                        let id = chans[nk.ci].id as i64;
                        stall(&mut stalls, &mut events, &mut pairs, id, id);
                    }
                    continue;
                }
                let (a_tr, b_tr) = (chans[nk.ci].trunk, chans[nk.cj].trunk);
                if a_tr && b_tr {
                    stalls.push([mx, my]);
                    continue;
                }
                let trunk = if a_tr { Some(nk.ci) } else if b_tr { Some(nk.cj) } else { None };
                let minor = if trunk == Some(nk.ci) { nk.cj } else { nk.ci };
                let m = if trunk == Some(nk.ci) { nk.j } else { nk.i };
                let mc = &chans[minor];
                if let Some(tk) = trunk {
                    if mc.alive && !mc.captured && used_capture < cap_capture && m > 10 && mc.pts.len() as i64 - m as i64 > 12 && rng.next() < 0.7 {
                        used_capture += 1;
                        let up = mc.pts[..=m].to_vec();
                        let down = mc.pts[(m + 2).min(mc.pts.len())..].to_vec();
                        let ab = Chan {
                            id: chans.len(),
                            trunk: false,
                            ds: mc.ds,
                            lag: mc.lag,
                            kl: mc.kl,
                            neck_w: mc.neck_w,
                            pts: down,
                            alive: false,
                            speed: None,
                            born: t,
                            parent: mc.id as i64,
                            max_len: None,
                            full: false,
                            captured: false,
                            abandoned: true,
                            s0: None,
                            cross_at: None,
                            t_draw: 0,
                            drawn: false,
                            present: None,
                            present_speed: Vec::new(),
                        };
                        let (tid, mid, abid) = (chans[tk].id as i64, mc.id as i64, ab.id as i64);
                        let mm = &mut chans[minor];
                        mm.pts = up;
                        mm.captured = true;
                        chans.push(ab);
                        pairs.push((tid, mid));
                        pairs.push((mid, abid));
                        events.push(Event { kind: "capture", ch: mid, other: Some(tid), t, at: Some([mx, my]), lp: Vec::new() });
                        continue;
                    }
                }
                let (ida, idb) = (chans[nk.ci].id as i64, chans[nk.cj].id as i64);
                stall(&mut stalls, &mut events, &mut pairs, ida, idb);
            }
        }
        if t % 3 == 0 {
            for ch in chans.iter_mut() {
                if ch.alive {
                    ch.pts = resample(&ch.pts, ch.ds);
                }
            }
        }
        if t % 6 == 0 {
            for ch in chans.iter_mut() {
                if ch.alive {
                    ch.pts = smooth_pts(&ch.pts, 1);
                }
            }
        }
    }
    Sim { steps, snaps, events, pairs }
}
