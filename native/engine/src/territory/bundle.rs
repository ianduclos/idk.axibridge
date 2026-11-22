//! Meander M2 (engine.js `bundleGeom`, `hookFrom`): a channel's present centreline drawn as a
//! band of 1-8 strands, with the tangle zones of round 2.

use super::base::*;
use super::channels::{box_filter, Chan, Event};
use super::Prm;
use crate::jsmath as js;

const V_ABS: f64 = 0.075;

#[derive(Clone)]
pub struct Strand {
    pub k: usize,
    pub i0: usize,
    pub i1: usize,
    pub pts: Vec<P2>,
    pub side: f64,
    pub zoned: bool,
}

#[derive(Clone)]
pub struct Zone {
    pub ch: usize,
    pub i0: usize,
    pub i1: usize,
    pub depth: f64,
}

pub struct Geo {
    pub c: Vec<P2>,
    pub nx: Vec<f64>,
    pub ny: Vec<f64>,
    pub th: Vec<f64>,
    pub s: Vec<f64>,
    pub b: Vec<f64>,
    pub strands: Vec<Strand>,
    pub zones: Vec<Zone>,
}

/// The chaos field χ: max over its centres of smooth(r, 0.4 r, d).
#[derive(Clone, Default)]
pub struct Chi {
    pub c: Vec<(f64, f64, f64)>,
}

impl Chi {
    pub fn at(&self, x: f64, y: f64) -> f64 {
        let mut m = 0.0;
        for &(cx, cy, r) in &self.c {
            let d = hypot(x - cx, y - cy);
            if d < r {
                m = js::max(m, smooth(r, 0.4 * r, d));
            }
        }
        m
    }
}

/// `junc(x, y, id, r)`: a point of another channel's present line within r (12 mm grid).
pub struct Junc {
    h: std::collections::HashMap<i64, Vec<[f64; 3]>>,
}

impl Junc {
    pub fn new(jp: &[[f64; 3]]) -> Junc {
        Junc { h: point_hash(jp, 12.0, |q| (q[0], q[1])) }
    }

    pub fn at(&self, x: f64, y: f64, id: usize, r: f64) -> bool {
        let gx = (x / 12.0).floor();
        let gy = (y / 12.0).floor();
        for u in -1..=1 {
            for v in -1..=1 {
                if let Some(b) = self.h.get(&hkey(gx + u as f64, gy + v as f64)) {
                    for q in b {
                        if q[2] != id as f64 && hypot(q[0] - x, q[1] - y) < r {
                            return true;
                        }
                    }
                }
            }
        }
        false
    }
}

/// The tangle state shared by every channel of one `bundles` pass.
pub struct Tg<'a> {
    pub junc: Option<&'a Junc>,
    pub rng: Rng,
    pub on: bool,
    pub left: i64,
    pub refuse: Vec<Event>,
}

struct Dip {
    i: usize,
    depth: f64,
}

/// `bundleGeom(ch, present, speed, A, prm, rng, loose, tg, chiF)`.
#[allow(clippy::too_many_arguments)]
pub fn bundle_geom(ch: &Chan, present: &[P2], speed: &[f64], a_f: &dyn Fn(f64, f64) -> f64, prm: &Prm, rng: &mut Rng, loose: &Hand, tg: &mut Tg, chi_f: Option<&Chi>) -> Option<Geo> {
    let c = catmull_rom(&resample(present, 2.0), 0.5);
    let n = c.len();
    if n < 30 {
        return None;
    }
    let mut nx = vec![0.0; n];
    let mut ny = vec![0.0; n];
    let mut th = vec![0.0; n];
    for i in 0..n {
        let a = c[i.saturating_sub(2)];
        let b = c[(i + 2).min(n - 1)];
        th[i] = js::atan2(b[1] - a[1], b[0] - a[0]);
        nx[i] = -js::sin(th[i]);
        ny[i] = js::cos(th[i]);
    }
    let mut kap = vec![0.0; n];
    for i in 0..n {
        let i0 = i.saturating_sub(4);
        let i1 = (i + 4).min(n - 1);
        let den = (i1 - i0) as f64 * 0.5;
        let den = if den == 0.0 { 1.0 } else { den };
        kap[i] = wrap(th[i1] - th[i0]) / den;
    }
    let kap = box_filter(&kap, 16);
    let kmaj = box_filter(&kap, 120);
    let mut sgn: Vec<i8> = kmaj.iter().map(|&v| if v >= 0.0 { 1 } else { -1 }).collect();
    for _ in 0..3 {
        let mut i = 0;
        while i < n {
            let mut j = i;
            while j + 1 < n && sgn[j + 1] == sgn[i] {
                j += 1;
            }
            if j - i < 60 && (i > 0 || j < n - 1) {
                for q in i..=j {
                    sgn[q] = -sgn[q];
                }
            }
            i = j + 1;
        }
    }
    let infl: Vec<usize> = (1..n).filter(|&i| sgn[i] != sgn[i - 1]).collect();
    let d_inf: Vec<f64> = (0..n)
        .map(|i| {
            let mut d = 1e9;
            for &q in &infl {
                d = js::min(d, (q as f64 - i as f64).abs() * 0.5);
            }
            d
        })
        .collect();
    let lag_w = 8.0 + 7.0 * rng.next();
    let a = js::exp(-0.5 / lag_w);
    let mut vl = vec![0.0; n];
    for i in 0..n {
        let v = if speed.is_empty() { 0.0 } else { speed[js::round(i as f64 / (n - 1) as f64 * (speed.len() - 1) as f64) as usize] };
        vl[i] = if i > 0 { a * vl[i - 1] + (1.0 - a) * v } else { v };
    }
    let mut vs = vl.clone();
    vs.sort_by(|x, y| x.partial_cmp(y).unwrap_or(std::cmp::Ordering::Equal));
    let vlo = vs[(n as f64 * 0.15).floor() as usize];
    let vhi_own = vs[(n as f64 * 0.95).floor() as usize];
    let vhi = js::max(vhi_own, V_ABS) + 1e-9;
    let cg: Vec<f64> = (0..n).map(|i| smooth(0.012, 0.035, kap[i].abs())).collect();
    let trunk = ch.trunk;
    let s0 = match ch.s0 {
        Some(v) if v != 0.0 => v,
        _ => {
            if trunk {
                8.0
            } else {
                1.4
            }
        }
    };
    let smax = if trunk { 9.0 } else { 5.5 };
    let mut s = vec![0.0; n];
    let mut b = vec![0.0; n];
    let mut kk = vec![0usize; n];
    let mut kmax = 1usize;
    let cap_out = if chi_f.is_some() { [1, 3, 3, 5, 5, 5][(rng.next() * 6.0).floor() as usize] } else { 8 };
    for i in 0..n {
        let d_end = (i.min(n - 1 - i)) as f64 * 0.5;
        let ai = a_f(c[i][0], c[i][1]);
        let mut sv = clamp(s0 * (0.2 + 0.8 * ai) * 1.7 * js::pow(smooth(vlo, vhi, vl[i]), 0.8) * (0.35 + 0.65 * cg[i]) * prm.band, 0.3, smax);
        sv = 0.3 + (sv - 0.3) * smooth(0.0, 6.0, d_inf[i]) * smooth(0.0, 15.0, d_end);
        s[i] = sv;
        b[i] = sgn[i] as f64 * smooth(0.0, 6.0, d_inf[i]);
        let out3 = chi_f.is_some_and(|f| f.at(c[i][0], c[i][1]) < 0.5) && !tg.junc.is_some_and(|j| j.at(c[i][0], c[i][1], ch.id, 12.0));
        kk[i] = if sv < 1.6 || (out3 && cap_out == 1) {
            1
        } else {
            clamp(1.0 + js::round(sv / 0.9), 3.0, if out3 { cap_out as f64 } else { 8.0 }) as usize
        };
        kmax = kmax.max(kk[i]);
    }
    let shared = Noise1::new(rng);
    let shared2 = Noise1::new(rng);
    let ph = rng.next() * 100.0;
    let own: Vec<Noise1> = (0..kmax).map(|_| Noise1::new(rng)).collect();
    let mut off: Vec<Vec<f64>> = Vec::new();
    let mut act: Vec<Vec<u8>> = Vec::new();
    let steady: Vec<f64> = match chi_f {
        Some(f) => (0..n).map(|i| 0.45 + 0.55 * f.at(c[i][0], c[i][1])).collect(),
        None => vec![1.0; n],
    };
    for k in 0..kmax {
        let kf = k as f64;
        let mut o = vec![0.0; n];
        let mut ac = vec![0u8; n];
        for i in 0..n {
            ac[i] = u8::from(k == 0 || kk[i] > k);
            let fi = i as f64;
            let drift = steady[i] * 0.45 * loose.a * shared.at(ph + fi * 0.5 / 30.0) + (0.03 + 0.04 * kf) * s[i] * shared2.at(ph + fi * 0.5 / 25.0);
            let mine = steady[i] * 0.25 * loose.a * own[k].at(ph + 37.0 * kf + fi * 0.5 / 10.0)
                + if k > 0 { steady[i] * 0.11 * s[i] * own[k].at(ph + 211.0 + 53.0 * kf + fi * 0.5 / 18.0) } else { 0.0 };
            o[i] = if ac[i] != 0 { drift + mine + b[i] * s[i] / 2.0 * (1.0 - 2.0 * js::pow((kf + 0.5) / kk[i] as f64, 1.5)) } else { off[k - 1][i] };
        }
        off.push(box_filter(&o, 20));
        act.push(ac);
    }
    let mut coh = vec![1.0; n];
    let mut zones: Vec<Zone> = Vec::new();
    if tg.on && tg.left > 0 && kmax >= 3 && prm.tangle > 0.0 {
        let p: Vec<f64> = (0..n)
            .map(|i| if d_inf[i] < 8.0 || (i.min(n - 1 - i)) as f64 * 0.5 < 20.0 { 0.0 } else { a_f(c[i][0], c[i][1]) * s[i] / smax * vl[i] / vhi })
            .collect();
        let mut dips: Vec<Dip> = Vec::new();
        let (mut bi, mut bv) = (-1i64, 0.0);
        for i in 0..n {
            if p[i] > bv {
                bv = p[i];
                bi = i as i64;
            }
        }
        if bi >= 0 && kk[bi as usize] >= 3 {
            dips.push(Dip { i: bi as usize, depth: 1.0 });
        }
        for e in tg.refuse.iter().filter(|e| e.ch == ch.id as i64 || e.other == Some(ch.id as i64)) {
            let at = e.at.unwrap();
            let (mut j, mut jd) = (-1i64, 12.0);
            for i in 0..n {
                let d = hypot(c[i][0] - at[0], c[i][1] - at[1]);
                if d < jd {
                    jd = d;
                    j = i as i64;
                }
            }
            if j >= 0 && kk[j as usize] >= 3 && p[j as usize] > 0.0 && !dips.iter().any(|d| (d.i as i64 - j).abs() < 80) {
                dips.push(Dip { i: j as usize, depth: 0.5 });
            }
        }
        let take = 2.min(tg.left.max(0) as usize).min(dips.len());
        for d in dips.iter_mut().take(take) {
            let mut l = js::round((10.0 + 12.0 * tg.rng.next() + 6.0 * a_f(c[d.i][0], c[d.i][1])) / 0.5);
            l = js::max(l, js::round(3.0 * 1.6 * s[d.i] / 0.5 / 2.0));
            let (i0, i1, lm, lp);
            if prm.chaos > 0.5 && d.depth == 1.0 {
                l = js::round((30.0 + 20.0 * tg.rng.next()) / 0.5);
                if (d.i as f64) < (n - 1 - d.i) as f64 {
                    lm = js::round(1.5 * l);
                    lp = l;
                } else {
                    lm = l;
                    lp = js::round(1.5 * l);
                }
                i0 = js::max(0.0, d.i as f64 - lm);
                i1 = js::min(n as f64 - 1.0, d.i as f64 + lp);
            } else {
                if (n as f64) < 2.0 * l + 101.0 {
                    continue;
                }
                let ci = clamp(d.i as f64, 50.0 + l, n as f64 - 51.0 - l);
                d.i = ci as usize;
                i0 = ci - l;
                i1 = ci + l;
                lm = l;
                lp = l;
            }
            let depth = d.depth * clamp(prm.tangle, 0.0, 1.0) / 0.6;
            let mut i = i0 as usize;
            while i as f64 <= i1 {
                let li = if i < d.i { lm } else { lp };
                coh[i] = js::min(coh[i], 1.0 - js::min(0.95, depth * 0.5 * (1.0 + js::cos(PI * (i as f64 - d.i as f64) / li))));
                i += 1;
            }
            zones.push(Zone { ch: ch.id, i0: i0 as usize, i1: i1 as usize, depth });
            tg.left -= 1;
        }
    }
    if !zones.is_empty() {
        for k in 0..kmax {
            let wz = Noise1::new(&mut tg.rng);
            let lam = 12.0 + 18.0 * tg.rng.next();
            let ph2 = tg.rng.next() * 100.0;
            for z in &zones {
                for i in z.i0..=z.i1 {
                    let w = 1.0 - coh[i];
                    if w <= 0.0 {
                        continue;
                    }
                    let env = (1.0 * s[i] + 1.2) * (1.0 + 0.6 * w);
                    off[k][i] = coh[i] * off[k][i] + w * env * wz.at(ph2 + i as f64 * 0.5 / lam);
                    if w > 0.3 && k < 4 {
                        act[k][i] = 1;
                    }
                }
                let seg = box_filter(&off[k][z.i0..=z.i1], 8);
                off[k][z.i0..=z.i1].copy_from_slice(&seg);
            }
        }
        for z in &zones {
            for k in 1..kmax {
                let mut run = 0;
                for i in z.i0..=z.i1 {
                    if act[k][i] == 0 {
                        run = 0;
                        continue;
                    }
                    let near = (0..k).any(|q| act[q][i] != 0 && (off[q][i] - off[k][i]).abs() < 0.35);
                    run = if near { run + 1 } else { 0 };
                    if run > 16 {
                        act[k][i] = 0;
                    }
                }
            }
        }
    }
    let in_z = |i: usize| zones.iter().any(|z| i >= z.i0 && i <= z.i1);
    let mut strands: Vec<Strand> = Vec::new();
    let mut breaks_of: Vec<Vec<usize>> = Vec::new();
    for k in 0..kmax {
        let mut brk: Vec<usize> = Vec::new();
        let mut i = 0;
        while i < n {
            if act[k][i] == 0 {
                i += 1;
                continue;
            }
            let mut j = i;
            while j + 1 < n && act[k][j + 1] != 0 {
                j += 1;
            }
            let mut a0 = i + if k > 0 { js::round((1.0 + 4.0 * rng.next()) * 2.0) as usize } else { 0 };
            while a0 < j {
                let zoned = in_z(a0);
                let mut len = if zoned {
                    js::round((10.0 + 15.0 * rng.next()) * 2.0) as i64
                } else if k > 0 {
                    js::round((30.0 + 40.0 * rng.next()) * (1.0 - 0.07 * k as f64) * (0.55 + 0.45 * cg[a0]) * 2.0) as i64
                } else {
                    j as i64 - a0 as i64
                };
                if k == 0 && !zoned {
                    if let Some(z) = zones.iter().find(|z| z.i0 > a0 && z.i0 <= j) {
                        len = z.i0 as i64 - a0 as i64;
                    }
                }
                let mut e = (j as i64).min(a0 as i64 + len) as usize;
                if zoned {
                    let mut t = 0;
                    while t < 4 && strands.iter().any(|q| q.k != k && ((q.i1 as i64 - e as i64).abs() < 8 || (q.i0 as i64 - a0 as i64).abs() < 8)) {
                        e = j.min(e + 6);
                        t += 1;
                    }
                }
                if k > 0 && e < j && breaks_of.get(k - 1).is_some_and(|bk| bk.iter().any(|&q| (q as i64 - e as i64).abs() < 16)) {
                    e = j.min(e + 20);
                }
                if e as i64 - a0 as i64 >= 16 {
                    let pts: Vec<P2> = (a0..=e).map(|q| [c[q][0] + nx[q] * off[k][q], c[q][1] + ny[q] * off[k][q]]).collect();
                    let mid = (a0 + e) / 2;
                    let sd = js::sign(off[k][mid]);
                    let side = if sd == 0.0 || sd.is_nan() { 1.0 } else { sd };
                    strands.push(Strand { k, i0: a0, i1: e, pts, side, zoned: in_z(mid) });
                }
                brk.push(e);
                a0 = e + if in_z(e) {
                    js::round((2.0 + 4.0 * rng.next()) * 2.0) as usize
                } else {
                    js::round((3.0 + 6.0 * rng.next()) * (2.0 - cg[e.min(n - 1)]) * 2.0) as usize
                };
            }
            i = j + 1;
        }
        breaks_of.push(brk);
    }
    Some(Geo { c, nx, ny, th, s, b, strands, zones })
}

/// `hookFrom(P, toward, rng, curl)`.
pub fn hook_from(p: &[P2], toward: P2, rng: &mut Rng, curl: f64) -> Option<Vec<P2>> {
    let m = p.len();
    if m < 3 {
        return None;
    }
    let e = p[m - 1];
    let q = p[m.saturating_sub(4)];
    let tx = e[0] - q[0];
    let ty = e[1] - q[1];
    let sg = js::sign(tx * toward[1] - ty * toward[0]);
    let sgn = if sg == 0.0 || sg.is_nan() { 1.0 } else { sg };
    let len = 2.0 + 3.0 * rng.next();
    let mut out = vec![e];
    let mut a = js::atan2(ty, tx);
    let [mut x, mut y] = e;
    let mut t = 0.0;
    while t < len {
        a += sgn * curl;
        x += js::cos(a) * 0.5;
        y += js::sin(a) * 0.5;
        out.push([x, y]);
        t += 0.5;
    }
    Some(out)
}
