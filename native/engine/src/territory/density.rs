//! Meander 4 and 5 (engine.js `densityPass`, `growField`): the density layers added over the
//! finished base drawing when the Density dial is up (continue, slash, fans, surprise, the
//! ground's planes and the grown field), clipped against a z-mask. The `info` metrics
//! engine.js gathers on the way are left out (they use no randomness and feed nothing back).

use std::collections::{HashMap, HashSet};

use super::base::*;
use super::bundle::{Chi, Junc};
use super::channels::{curvature_of, noise_walk, Chan, Snap};
use super::draw::{Line, Meander};
use super::Prm;
use crate::jsmath as js;

const DZ_CHORD: i32 = 6;
const DZ_BASE: i32 = 5;
const DZ_SURPRISE: i32 = 4;
const DZ_RIBBON: i32 = 3;
const DZ_FAN: i32 = 2;
const DZ_GROUND: i32 = 1;

/// `noise2(rng)`: 2D value noise on a hashed 4096-entry lattice.
pub struct Noise2 {
    v: Vec<f32>,
}

impl Noise2 {
    pub fn new(rng: &mut Rng) -> Noise2 {
        Noise2 { v: (0..4096).map(|_| (rng.next() * 2.0 - 1.0) as f32).collect() }
    }

    fn lat(&self, i: f64, j: f64) -> f64 {
        let h = (js::to_int32(i * 73856093.0) ^ js::to_int32(j * 19349663.0)) as u32;
        self.v[(h % 4096) as usize] as f64
    }

    pub fn at(&self, x: f64, y: f64) -> f64 {
        let i = x.floor();
        let j = y.floor();
        let fx = x - i;
        let fy = y - j;
        let u = fx * fx * (3.0 - 2.0 * fx);
        let w = fy * fy * (3.0 - 2.0 * fy);
        let (a, b, c, d) = (self.lat(i, j), self.lat(i + 1.0, j), self.lat(i, j + 1.0), self.lat(i + 1.0, j + 1.0));
        a + (b - a) * u + (c - a) * w + (a - b - c + d) * u * w
    }
}

/// `chamferLab(src, lab)`: distance on the 1 mm grid and the nearest source's label.
fn chamfer_lab(src: &[u8], lab: &[i32]) -> (Vec<f32>, Vec<i32>) {
    let mut d = vec![1e9f32; N];
    let mut l = lab.to_vec();
    for c in 0..N {
        if src[c] != 0 {
            d[c] = 0.0;
        }
    }
    let pass = |d: &mut Vec<f32>, l: &mut Vec<i32>, fwd: bool| {
        let (dx, dy): (i64, i64) = if fwd { (1, 1) } else { (-1, -1) };
        let ys: Vec<i64> = if fwd { (0..GH as i64).collect() } else { (0..GH as i64).rev().collect() };
        let xs: Vec<i64> = if fwd { (0..GW as i64).collect() } else { (0..GW as i64).rev().collect() };
        for &y in &ys {
            for &x in &xs {
                let c = (y as usize) * GW + x as usize;
                for (ox, oy, w) in [(-dx, 0, 1.0), (0, -dy, 1.0), (-dx, -dy, 1.4142), (dx, -dy, 1.4142)] {
                    let (xx, yy) = (x + ox, y + oy);
                    if xx < 0 || yy < 0 || xx >= GW as i64 || yy >= GH as i64 {
                        continue;
                    }
                    let q = yy as usize * GW + xx as usize;
                    let v = d[q] as f64 + w;
                    if v < d[c] as f64 {
                        d[c] = v as f32;
                        l[c] = l[q];
                    }
                }
            }
        }
    };
    pass(&mut d, &mut l, true);
    pass(&mut d, &mut l, false);
    (d, l)
}

fn lognorm(r: &mut Rng, med: f64, s: f64) -> f64 {
    let a = js::log(1.0 - r.next());
    med * js::exp(s * (-2.0 * a).sqrt() * js::cos(2.0 * PI * r.next()))
}

fn normal_of(p: &[P2], i: usize) -> (f64, f64) {
    let a = p[i.saturating_sub(2)];
    let b = p[(i + 2).min(p.len() - 1)];
    let l = hypot(b[0] - a[0], b[1] - a[1]);
    let l = if l == 0.0 || l.is_nan() { 1.0 } else { l };
    (-(b[1] - a[1]) / l, (b[0] - a[0]) / l)
}

/// `densityPass(o)`: appends the density layers to `m.out`.
#[allow(clippy::cognitive_complexity)]
pub fn density_pass(seed: f64, prm: &Prm, m: &mut Meander) {
    let legacy = prm.planes.is_none();
    let mu = if legacy { 0.0 } else { clamp(prm.mutate.unwrap_or(1.0), 0.0, 1.5) };
    let train_share = if legacy { 0.0 } else { js::pow(1.0 - clamp(prm.planes.unwrap(), 0.0, 1.0), 1.3) };
    let d_ = clamp(prm.density, 0.0, if legacy { 1.0 } else { 1.5 });
    let eff_of = |v: f64| clamp(d_ * 2.0 * v, 0.0, if legacy { 1.0 } else { 3.0 });
    let cov = d_ * 2.0 * prm.cover;
    let lim = clamp(prm.ink, 5.0, 100.0) * 1000.0;
    let mut base_ink = 0.0;
    for l in &m.out {
        let mut b = 0.0;
        for s in &l.strokes {
            b += poly_len(s);
        }
        base_ink += b;
    }
    let istar = base_ink + js::max(0.0, lim - base_ink) * js::pow(js::min(1.0, d_), 1.5);
    let room = js::max(0.0, istar - base_ink);
    let ov = |v: f64| js::max(1.0, eff_of(v));
    let cap_slash = 0.03 * room * ov(prm.slash);
    let cap_surprise = 0.12 * room * ov(prm.surprise);
    let cap_cont = 0.15 * room * ov(prm.cont);
    let cap_fans = 0.12 * room;
    let chi = &m.chi;
    let junc = m.junc.as_ref();
    let ar = &m.ar;
    let geo = &m.geo;
    let chans: &Vec<Chan> = &m.chans;
    let snaps: &Vec<Snap> = &m.snaps;

    let dry = Noise2::new(&mut rng_for(seed, &[6182]));
    let chi_c: Vec<(f64, f64)> = chi.c.iter().map(|c| (c.0, c.1)).collect();
    let dry_brush_l = |p: &[P2], thr0: f64| -> Vec<Vec<P2>> {
        let a = p[0];
        let b = p[(p.len() - 1).min(40)];
        let h = js::atan2(b[1] - a[1], b[0] - a[0]);
        let c = js::cos(h);
        let sn = js::sin(h);
        let mut pcs = Vec::new();
        let mut cur: Vec<P2> = Vec::new();
        for q in p {
            if dry.at((q[0] * c + q[1] * sn) / 40.0 + 11.0, (-q[0] * sn + q[1] * c) / 5.0) > thr0 {
                if cur.len() > 8 {
                    pcs.push(std::mem::take(&mut cur));
                }
                cur.clear();
            } else {
                cur.push(*q);
            }
        }
        if cur.len() > 8 {
            pcs.push(cur);
        }
        pcs
    };
    let mut r_f = rng_for(seed, &[6180]);
    const G: f64 = 4.0;
    let fx_n = (W / G).ceil() as usize + 1;
    let fy_n = (H / G).ceil() as usize + 1;
    // base occupancy and nearest channel
    let mut base_src = vec![0u8; N];
    let mut base_lab = vec![-1i32; N];
    for l in &m.out {
        for st in &l.strokes {
            for p in resample(st, 0.7) {
                let c = cell_of(p[0], p[1]);
                base_src[c] = 1;
                base_lab[c] = l.ch as i32;
            }
        }
    }
    let (db_d, db_l) = chamfer_lab(&base_src, &base_lab);
    // θ: doubled-angle tangents, two blur scales
    let mut cxv = vec![0f32; fx_n * fy_n];
    let mut cyv = vec![0f32; fx_n * fy_n];
    let mut splat = |x: f64, y: f64, th: f64, w: f64| {
        let i = js::round(x / G);
        let j = js::round(y / G);
        if i < 0.0 || j < 0.0 || i >= fx_n as f64 || j >= fy_n as f64 {
            return;
        }
        let c = j as usize * fx_n + i as usize;
        cxv[c] = (cxv[c] as f64 + w * js::cos(2.0 * th)) as f32;
        cyv[c] = (cyv[c] as f64 + w * js::sin(2.0 * th)) as f32;
    };
    for &id in &m.geo_order {
        let g = &geo[&id];
        let mut i = 0;
        while i < g.c.len() {
            splat(g.c[i][0], g.c[i][1], g.th[i], 1.0);
            i += 4;
        }
    }
    for s in snaps {
        let mut i = 2;
        while i + 2 < s.pts.len() {
            let a = s.pts[i - 2];
            let b = s.pts[i + 2];
            splat(s.pts[i][0], s.pts[i][1], js::atan2(b[1] - a[1], b[0] - a[0]), 0.25);
            i += 3;
        }
    }
    let blur = |a: &[f32], r: i64| -> Vec<f32> {
        let mut b = a.to_vec();
        for _ in 0..3 {
            let mut c = vec![0f32; b.len()];
            for j in 0..fy_n {
                for i in 0..fx_n {
                    let (mut s, mut n) = (0.0f64, 0.0f64);
                    for u in -r..=r {
                        let x = i as i64 + u;
                        if x < 0 || x >= fx_n as i64 {
                            continue;
                        }
                        s += b[j * fx_n + x as usize] as f64;
                        n += 1.0;
                    }
                    c[j * fx_n + i] = (s / n) as f32;
                }
            }
            let mut e = vec![0f32; b.len()];
            for j in 0..fy_n {
                for i in 0..fx_n {
                    let (mut s, mut n) = (0.0f64, 0.0f64);
                    for u in -r..=r {
                        let y = j as i64 + u;
                        if y < 0 || y >= fy_n as i64 {
                            continue;
                        }
                        s += c[y as usize * fx_n + i] as f64;
                        n += 1.0;
                    }
                    e[j * fx_n + i] = (s / n) as f32;
                }
            }
            b = e;
        }
        b
    };
    let fx1 = blur(&cxv, 2);
    let fy1 = blur(&cyv, 2);
    let fx2 = blur(&cxv, 6);
    let fy2 = blur(&cyv, 6);
    let n_a = Noise1::new(&mut r_f);
    let n_b = Noise1::new(&mut r_f);
    let ph = r_f.next() * 100.0;
    let lam_n = 60.0 + 30.0 * r_f.next();
    let mut tilt_sign: HashMap<i32, f64> = HashMap::new();
    for c in chans {
        let v = if r_f.next() < 0.5 { 1.0 } else { -1.0 };
        tilt_sign.insert(c.id as i32, v);
    }
    let bil = |a: &[f32], x: f64, y: f64| -> f64 {
        let u = clamp(x / G, 0.0, fx_n as f64 - 1.001);
        let v = clamp(y / G, 0.0, fy_n as f64 - 1.001);
        let i = u.floor();
        let j = v.floor();
        let (aa, bb) = (u - i, v - j);
        let (i, j) = (i as usize, j as usize);
        let g = |k: usize| a[k] as f64;
        (g(j * fx_n + i) * (1.0 - aa) + g(j * fx_n + i + 1) * aa) * (1.0 - bb) + (g((j + 1) * fx_n + i) * (1.0 - aa) + g((j + 1) * fx_n + i + 1) * aa) * bb
    };
    let theta = |x: f64, y: f64| -> f64 {
        let bg = PI * (n_a.at(ph + 300.0 + (x + y) / 170.0) + n_b.at(ph + 400.0 + (x - y) / 190.0));
        let xx = bil(&fx1, x, y) + 1.2 * bil(&fx2, x, y) + 0.12 * js::cos(2.0 * bg);
        let yy = bil(&fy1, x, y) + 1.2 * bil(&fy2, x, y) + 0.12 * js::sin(2.0 * bg);
        let mut t = 0.5 * js::atan2(yy, xx) + rad(20.0) * (n_a.at(ph + x / lam_n) + n_b.at(ph + 50.0 + y / lam_n)) * 0.7;
        let c = cell_of(x, y);
        let db = db_d[c] as f64;
        if db < 12.0 {
            let ts = tilt_sign.get(&db_l[c]).copied().unwrap_or(1.0);
            t += (1.0 - smooth(4.0, 12.0, db)) * rad(40.0) * ts;
        }
        t
    };
    // junction pools J
    let mut jpts: Vec<P2> = Vec::new();
    for c in chans {
        if c.drawn && !c.abandoned {
            if let Some(p) = &c.present {
                let mut i = 0;
                while i < p.len() {
                    if junc.is_some_and(|j| j.at(p[i][0], p[i][1], c.id, 12.0)) {
                        jpts.push(p[i]);
                    }
                    i += 3;
                }
            }
        }
    }
    let jr = 14.0 + 10.0 * d_;
    let jh = point_hash(&jpts, jr + 12.0, |q| (q[0], q[1]));
    let j_dist = |x: f64, y: f64| -> f64 {
        let mut mm = 1e9;
        let gx = (x / (jr + 12.0)).floor();
        let gy = (y / (jr + 12.0)).floor();
        for u in -1..=1 {
            for v in -1..=1 {
                if let Some(b) = jh.get(&hkey(gx + u as f64, gy + v as f64)) {
                    for q in b {
                        mm = js::min(mm, hypot(q[0] - x, q[1] - y));
                    }
                }
            }
        }
        mm
    };
    let mut jg = vec![0u8; fx_n * fy_n];
    let mut jring = vec![1f32; fx_n * fy_n];
    for j in 0..fy_n {
        for i in 0..fx_n {
            let d = j_dist(i as f64 * G, j as f64 * G);
            jg[j * fx_n + i] = u8::from(d < jr);
            jring[j * fx_n + i] = (0.3 + 0.7 * smooth(jr, jr + 12.0, d)) as f32;
        }
    }
    let is_j = |x: f64, y: f64| -> bool {
        let jj = js::round(clamp(y / G, 0.0, fy_n as f64 - 1.0)) as usize;
        let ii = js::round(clamp(x / G, 0.0, fx_n as f64 - 1.0)) as usize;
        jg[jj * fx_n + ii] == 1
    };

    // ---- the mask: base marked with a jittered halo
    let mut msk = Sheet::new();
    let n_h = Noise1::new(&mut r_f);
    for l in &m.out {
        for st in &l.strokes {
            let mut s = 0.0;
            let p = resample(st, 0.7);
            for i in 0..p.len() {
                if i > 0 {
                    s += 0.7;
                }
                let q = p[i];
                let r = if is_j(q[0], q[1]) { 3.0 + 2.0 * d_ } else { (0.8 + d_) * (0.6 + 0.8 * (0.5 + 0.5 * n_h.at(s / 20.0 + i as f64 * 0.001))) };
                msk.mark(q[0], q[1], DZ_BASE, 0.0, r);
            }
        }
    }
    // ---- continue
    let extend = |p: &[P2], lmax: f64, rng: &mut Rng| -> Vec<P2> {
        let n = p.len();
        if n < 6 {
            return Vec::new();
        }
        let e = p[n - 1];
        let a = p[n.saturating_sub(6)];
        let mut h = js::atan2(e[1] - a[1], e[0] - a[0]);
        let k0 = {
            let mm = (n - 1).min(60);
            let b = p[n - 1 - mm];
            let c = p[n - 1 - mm / 2];
            let t1 = js::atan2(c[1] - b[1], c[0] - b[0]);
            let t2 = js::atan2(e[1] - c[1], e[0] - c[0]);
            let den = poly_len(&p[n - 1 - mm..]) / 2.0;
            let den = if den == 0.0 || den.is_nan() { 1.0 } else { den };
            wrap(t2 - t1) / den
        };
        let ld = 60.0 + 60.0 * rng.next();
        let mut out2 = Vec::new();
        let (mut x, mut y, mut turn) = (e[0], e[1], 0.0);
        let mut s2 = 0.0;
        while s2 < lmax {
            let th = theta(x, y);
            let d = wrap(2.0 * (th - h)) / 2.0;
            let k = k0 * js::exp(-s2 / ld) + 0.3 * d / 25.0;
            h += k;
            turn += k.abs();
            if turn > rad(200.0) {
                break;
            }
            x += js::cos(h);
            y += js::sin(h);
            if x < -5.0 || y < -5.0 || x > W + 5.0 || y > H + 5.0 {
                break;
            }
            out2.push([x, y]);
            s2 += 1.0;
        }
        out2
    };
    let eff_c = eff_of(prm.cont);
    let eff_s = eff_of(prm.slash);
    let eff_x = eff_of(prm.surprise);
    let mut l_cont: Vec<Vec<P2>> = Vec::new();
    let mut l_rails: Vec<Vec<P2>> = Vec::new();
    let mut l_body: Vec<(Vec<P2>, f64)> = Vec::new();
    let mut l_chords: Vec<Vec<P2>> = Vec::new();
    let mut l_wedges: Vec<Vec<P2>> = Vec::new();
    let mut l_fans: Vec<(Vec<P2>, i64)> = Vec::new();
    let mut l_surprise: Vec<Vec<P2>> = Vec::new();
    if eff_c > 0.0 {
        let mut r_c = rng_for(seed, &[6185]);
        let n_ct = js::round(eff_c * (1.0 + 1.5 * r_c.next())) as usize;
        let mut ends: Vec<(usize, Vec<P2>, f64)> = Vec::new();
        for &id in &m.geo_order {
            let g = &geo[&id];
            for end in [0, 1] {
                let c: Vec<P2> = if end == 1 {
                    g.c.clone()
                } else {
                    let mut r = g.c.clone();
                    r.reverse();
                    r
                };
                let e = c[c.len() - 1];
                if !is_j(e[0], e[1]) && e[0] > 8.0 && e[1] > 8.0 && e[0] < W - 8.0 && e[1] < H - 8.0 {
                    let u = r_c.next();
                    ends.push((id, c, u));
                }
            }
        }
        ends.sort_by(|a, b| a.2.partial_cmp(&b.2).unwrap());
        for en in ends.iter().take(n_ct) {
            let lmax = 40.0 + 110.0 * r_c.next();
            let ext = extend(&en.1, lmax, &mut r_c);
            if ext.len() < 20 {
                continue;
            }
            let k = 1 + (3.0 * r_c.next()).floor() as usize;
            for j in 0..k {
                let off = (j as f64 - (k as f64 - 1.0) / 2.0) * (0.9 + 0.8 * r_c.next());
                let full: Vec<P2> = (0..ext.len())
                    .map(|i| {
                        let (nx, ny) = normal_of(&ext, i);
                        let taper = js::min(1.0, i as f64 / 30.0);
                        [ext[i][0] + nx * off * taper, ext[i][1] + ny * off * taper]
                    })
                    .collect();
                let keep = (ext.len() as f64 * (0.7 + 0.3 * r_c.next())).floor() as usize;
                l_cont.push(full[..keep.min(full.len())].to_vec());
            }
        }
        let mut r_r = rng_for(seed, &[6184]);
        let n_r = js::round(eff_c * (1.0 + 2.0 * r_r.next())) as usize;
        let tp: Vec<P2> = chans.first().and_then(|c| c.present.clone()).unwrap_or_default();
        let th0 = point_hash(&tp, 10.0, |q| (q[0], q[1]));
        let far = |p: &[P2]| -> f64 {
            let (mut s2, mut k) = (0.0, 0.0);
            let mut i = 0;
            while i < p.len() {
                let mut bd = 60.0;
                let q = p[i];
                let gx = (q[0] / 10.0).floor();
                let gy = (q[1] / 10.0).floor();
                for u in -3..=3 {
                    for v in -3..=3 {
                        if let Some(b) = th0.get(&hkey(gx + u as f64, gy + v as f64)) {
                            for w in b {
                                bd = js::min(bd, hypot(w[0] - q[0], w[1] - q[1]));
                            }
                        }
                    }
                }
                s2 += bd;
                k += 1.0;
                i += 6;
            }
            s2 / if k == 0.0 { 1.0 } else { k }
        };
        let mut olds: Vec<(usize, f64)> = snaps.iter().enumerate().filter(|(_, sn)| sn.ch == 0 && sn.pts.len() > 30).map(|(i, sn)| (i, far(&sn.pts))).filter(|o| o.1 > 25.0).collect();
        olds.sort_by(|a, b| b.1.partial_cmp(&a.1).unwrap());
        for _ in 0..n_r {
            let mut spine: Vec<P2>;
            if !olds.is_empty() {
                let k = (r_r.next() * olds.len().min(4) as f64).floor() as usize;
                let o = olds.remove(k);
                let p = &snaps[o.0].pts;
                let mut rp = p.clone();
                rp.reverse();
                let mut a = extend(&rp, 400.0, &mut r_r);
                a.reverse();
                let b = extend(p, 400.0, &mut r_r);
                spine = a;
                spine.extend_from_slice(p);
                spine.extend(b);
            } else {
                let a = r_r.next() * PI * 2.0;
                let h = a + PI + (r_r.next() - 0.5);
                spine = noise_walk(&mut r_r, 420.0, W / 2.0 + js::cos(a) * W * 0.6, H / 2.0 + js::sin(a) * H * 0.6, h, (-W, -H, 2.0 * W, 2.0 * H));
            }
            spine = resample(&spine, 1.0);
            if spine.len() < 60 {
                continue;
            }
            let w = 5.0 + 9.0 * r_r.next();
            let nz = Noise1::new(&mut r_r);
            let ph2 = r_r.next() * 100.0;
            let per = 60.0 + 60.0 * r_r.next();
            let lit = r_r.next() < 0.55;
            let kap = curvature_of(&spine);
            let mut tw: Vec<(f64, f64)> = Vec::new();
            let mut i = 20;
            while i + 20 < spine.len() && tw.len() < 2 {
                #[allow(clippy::float_cmp)]
                if js::sign(kap[i]) != js::sign(kap[i - 1]) && r_r.next() < 0.15 {
                    tw.push((i as f64, 5.0 + 5.0 * r_r.next()));
                    i += 60;
                }
                i += 1;
            }
            let side_of = |i: f64| {
                let mut c = 1.0;
                for &(ti, th) in &tw {
                    c *= if i < ti - th {
                        1.0
                    } else if i > ti + th {
                        -1.0
                    } else {
                        js::cos(PI * (i - ti + th) / (2.0 * th))
                    };
                }
                c
            };
            let rail = |sg: f64| -> Vec<P2> {
                (0..spine.len())
                    .map(|i| {
                        let (nx, ny) = normal_of(&spine, i);
                        let ww = w / 2.0 * (0.8 + 0.4 * nz.at(ph2 + i as f64 / per)) * side_of(i as f64) * sg;
                        [spine[i][0] + nx * ww, spine[i][1] + ny * ww]
                    })
                    .collect()
            };
            l_rails.push(rail(1.0));
            l_rails.push(rail(-1.0));
            if lit {
                let k = 3 + (5.0 * r_r.next()).floor() as usize;
                let sg = if r_r.next() < 0.5 { 1.0 } else { -1.0 };
                for _ in 0..k {
                    let f = 0.15 + 0.5 * r_r.next();
                    let c: Vec<P2> = (0..spine.len())
                        .map(|i| {
                            let (nx, ny) = normal_of(&spine, i);
                            let ww = w / 2.0 * (1.0 - f) * side_of(i as f64) * sg;
                            [spine[i][0] + nx * ww, spine[i][1] + ny * ww]
                        })
                        .collect();
                    l_rails.extend(dry_brush_l(&c, 0.35));
                }
            } else {
                l_body.push((spine, w));
            }
        }
    }
    // ---- slash
    if eff_s > 0.0 {
        let mut r_s = rng_for(seed, &[6187]);
        let n_c = js::round(eff_s * (1.0 + 2.0 * r_s.next())) as usize;
        let mut cands: Vec<(Vec<P2>, f64, f64)> = Vec::new();
        for _ in 0..60 {
            let x = 20.0 + (W - 40.0) * r_s.next();
            let y = 20.0 + (H - 40.0) * r_s.next();
            let a = r_s.next() * PI;
            let len = 40.0 + 100.0 * r_s.next();
            let dx = js::cos(a);
            let dy = js::sin(a);
            let mut p = Vec::new();
            let mut s2 = -len / 2.0;
            while s2 <= len / 2.0 {
                let px = x + dx * s2;
                let py = y + dy * s2;
                if px > 3.0 && py > 3.0 && px < W - 3.0 && py < H - 3.0 {
                    p.push([px, py]);
                }
                s2 += 1.0;
            }
            if p.len() < 60 {
                continue;
            }
            let mut labs: HashSet<i32> = HashSet::new();
            let (mut in_jmm, mut cut, mut k) = (0.0, 0.0, 0.0);
            let mut i = 0;
            while i < p.len() {
                let c = cell_of(p[i][0], p[i][1]);
                if (db_d[c] as f64) < 1.2 {
                    labs.insert(db_l[c]);
                }
                if is_j(p[i][0], p[i][1]) {
                    in_jmm += 2.0;
                }
                let th = theta(p[i][0], p[i][1]);
                cut += js::sin(th - a).abs();
                k += 1.0;
                i += 2;
            }
            if in_jmm > 20.0 || labs.len() < 2 {
                continue;
            }
            let sc = labs.len() as f64 + 2.0 * cut / k + r_s.next();
            cands.push((p, a, sc));
        }
        cands.sort_by(|p, q| q.2.partial_cmp(&p.2).unwrap());
        for c in cands.iter().take(n_c) {
            let mm = 2 + (3.0 * r_s.next()).floor() as usize;
            let mut off = 0.0;
            for j in 0..mm {
                off += if j > 0 { 0.2 + 0.6 * r_s.next() } else { 0.0 };
                let da = rad((r_s.next() - 0.5) * 2.4);
                let s0a = 3.0 + 12.0 * r_s.next();
                let s0 = (s0a * if r_s.next() < 0.5 { 1.0 } else { 0.0 }).floor() as usize;
                let s1 = c.0.len() as i64 - 1 - (3.0 + 12.0 * r_s.next()).floor() as i64;
                let mid = c.0[c.0.len() / 2];
                let end = (s1.max(0) as usize).min(c.0.len());
                let seg: Vec<P2> = if s0 < end {
                    c.0[s0..end]
                        .iter()
                        .map(|p| {
                            let dx = p[0] - mid[0];
                            let dy = p[1] - mid[1];
                            [mid[0] + dx * js::cos(da) - dy * js::sin(da) - js::sin(c.1) * off, mid[1] + dx * js::sin(da) + dy * js::cos(da) + js::cos(c.1) * off]
                        })
                        .collect()
                } else {
                    Vec::new()
                };
                l_chords.push(seg);
            }
        }
        let mut r_w = rng_for(seed, &[6188]);
        let n_w = js::round(eff_s * (2.0 + 4.0 * r_w.next())) as usize;
        let mut made = 0;
        let mut t = 0;
        while t < 200 && made < n_w {
            t += 1;
            let x = 10.0 + (W - 20.0) * r_w.next();
            let y = 10.0 + (H - 20.0) * r_w.next();
            let c = cell_of(x, y);
            let dc = db_d[c] as f64;
            if dc < 6.0 || dc > 20.0 || is_j(x, y) {
                continue;
            }
            let mut labs: HashSet<i32> = HashSet::new();
            for q in 0..12 {
                let a = q as f64 * PI / 6.0;
                let cc = cell_of(x + js::cos(a) * (dc + 2.0), y + js::sin(a) * (dc + 2.0));
                if (db_d[cc] as f64) < 1.5 {
                    labs.insert(db_l[cc]);
                }
            }
            if labs.len() < 2 {
                continue;
            }
            let a = r_w.next() * PI * 2.0;
            let len = 20.0 + 50.0 * r_w.next();
            let wd = 4.0 + 10.0 * r_w.next();
            let n = 5 + (10.0 * r_w.next()).floor() as usize;
            let apex = [x + js::cos(a) * len, y + js::sin(a) * len];
            let mut z: Vec<P2> = Vec::new();
            for i in 0..n {
                let f = js::pow(i as f64 / (n as f64 - 1.0), 0.7 + 0.8 * r_w.next()) - 0.5;
                let bx = x - js::sin(a) * wd * f;
                let by = y + js::cos(a) * wd * f;
                if i % 2 == 1 {
                    z.push([bx, by]);
                    z.push(apex);
                } else {
                    z.push(apex);
                    z.push([bx, by]);
                }
            }
            l_wedges.push(resample(&z, 0.7));
            made += 1;
        }
        if r_w.next() < 0.35 * eff_s && !chi_c.is_empty() {
            let c = chi_c[0];
            let a = r_w.next() * PI;
            let b = a + rad(35.0 + 25.0 * r_w.next());
            for an in [a, b] {
                let len = 40.0 + 35.0 * r_w.next();
                let k = 3 + (3.0 * r_w.next()).floor() as usize;
                for _ in 0..k {
                    let o2 = (r_w.next() - 0.5) * 1.2;
                    let e = rad((r_w.next() - 0.5) * 3.0);
                    let p0 = [c.0 - js::cos(an + e) * len / 2.0 - js::sin(an) * o2, c.1 - js::sin(an + e) * len / 2.0 + js::cos(an) * o2];
                    let p1 = [c.0 + js::cos(an + e) * len / 2.0 - js::sin(an) * o2, c.1 + js::sin(an + e) * len / 2.0 + js::cos(an) * o2];
                    l_chords.push(resample(&[p0, p1], 1.0));
                }
            }
        }
    }
    // ---- fans: only at the top of cover
    if cov > 0.0 {
        let mut r_n = rng_for(seed, &[6186]);
        let n_f = if cov > 1.5 { 1 } else { 0 };
        let mut bends: Vec<(usize, usize, f64, f64)> = Vec::new();
        for &id in &m.geo_order {
            let g = &geo[&id];
            let n = g.c.len();
            let mut i = 20;
            while i + 20 < n {
                let k = wrap(g.th[(n - 1).min(i + 8)] - g.th[i.saturating_sub(8)]) / 8.0;
                let ak = k.abs();
                let r = 1.0 / if ak == 0.0 || ak.is_nan() { 1e-9 } else { ak };
                if (8.0..=35.0).contains(&r) {
                    bends.push((id, i, r, k));
                }
                i += 4;
            }
        }
        bends.sort_by(|a, b| a.2.partial_cmp(&b.2).unwrap());
        let mut used: HashSet<usize> = HashSet::new();
        for b in &bends {
            if l_fans.len() >= n_f {
                break;
            }
            if used.contains(&b.0) {
                continue;
            }
            let g = &geo[&b.0];
            let p = g.c[b.1];
            let sg = js::sign(b.3);
            let ctr = [p[0] + g.nx[b.1] * sg * b.2, p[1] + g.ny[b.1] * sg * b.2];
            if is_j(ctr[0], ctr[1]) || is_j(p[0], p[1]) {
                continue;
            }
            let fx = (0.3 + 0.3 * r_n.next()) * 1.6;
            let fy = (0.3 + 0.3 * r_n.next()) * 1.6;
            let pv = [p[0] + (ctr[0] - p[0]) * fx, p[1] + (ctr[1] - p[1]) * fy];
            let mut rays;
            loop {
                rays = 12 + (29.0 * r_n.next()).floor() as i64;
                if !l_fans.iter().any(|f| f.1 == rays) {
                    break;
                }
            }
            let base = js::atan2(p[1] - pv[1], p[0] - pv[0]);
            let mut z: Vec<P2> = Vec::new();
            let mut ang = base - rays as f64 / 2.0 * rad(3.5);
            for q in 0..rays {
                ang += rad(2.0 + 3.0 * r_n.next()) * if q > 0 { 1.0 } else { 0.0 };
                let reach = hypot(p[0] - pv[0], p[1] - pv[1]) * (0.6 + 0.4 * r_n.next()) + b.2 * 0.4;
                let sag = (0.04 + 0.06 * r_n.next()) * reach;
                let mut r: Vec<P2> = Vec::new();
                let mut t = 0.0;
                while t <= 1.0001 {
                    let d = reach * t;
                    let bow = js::sin(PI * t) * sag;
                    r.push([pv[0] + js::cos(ang) * d - js::sin(ang) * bow, pv[1] + js::sin(ang) * d + js::cos(ang) * bow]);
                    t += 0.05;
                }
                if q % 2 == 1 {
                    r.reverse();
                }
                z.extend(r);
            }
            l_fans.push((resample(&z, 0.7), rays));
            used.insert(b.0);
        }
    }
    // ---- surprise: thorns (a Version 8 recipe may lay a black disc)
    if eff_x > 0.0 {
        let mut r_x = rng_for(seed, &[6189]);
        let reps = if !legacy && eff_x > 1.3 { 2 } else { 1 };
        for q5 in 0..reps {
            if !(r_x.next() < 0.6 * eff_x) {
                continue;
            }
            let thorn = if legacy { r_x.next() < 0.35 } else { true };
            let at = if !chi_c.is_empty() && q5 == 0 {
                let ax = chi_c[0].0 + (r_x.next() - 0.5) * 30.0;
                let ay = chi_c[0].1 + (r_x.next() - 0.5) * 30.0;
                [ax, ay]
            } else {
                let ax = W * (0.2 + 0.6 * r_x.next());
                let ay = H * (0.2 + 0.6 * r_x.next());
                [ax, ay]
            };
            if thorn {
                let n = 5 + (7.0 * r_x.next()).floor() as usize;
                let a0 = r_x.next() * PI * 2.0;
                for q in 0..n {
                    if r_x.next() < 0.12 {
                        continue;
                    }
                    let a = a0 + q as f64 * 2.0 * PI / n as f64 + rad((r_x.next() - 0.5) * 30.0);
                    let len = 12.0 + 33.0 * r_x.next();
                    let wd = 1.5 + 3.0 * r_x.next();
                    let tip = [at[0] + js::cos(a) * len, at[1] + js::sin(a) * len];
                    for sg in [1.0, -1.0] {
                        let b0 = [at[0] - js::sin(a) * wd * sg, at[1] + js::cos(a) * wd * sg];
                        let mut r: Vec<P2> = Vec::new();
                        let mut t = 0.0;
                        while t <= 1.0001 {
                            let bow = -js::sin(PI * t) * wd * 0.3 * sg;
                            r.push([b0[0] + (tip[0] - b0[0]) * t - js::sin(a) * bow, b0[1] + (tip[1] - b0[1]) * t + js::cos(a) * bow]);
                            t += 0.05;
                        }
                        l_surprise.push(r);
                    }
                }
            } else {
                let r = 14.0 + 12.0 * r_x.next();
                let a1 = rad(30.0 + 20.0 * r_x.next());
                let a2 = rad(-40.0 - 30.0 * r_x.next());
                for a in [a1, a2] {
                    let mut o2 = -r;
                    while o2 <= r {
                        let h = js::max(0.0, r * r - o2 * o2).sqrt() * (0.8 + 0.3 * r_x.next());
                        l_surprise.push(vec![
                            [at[0] - js::cos(a) * h - js::sin(a) * o2, at[1] - js::sin(a) * h + js::cos(a) * o2],
                            [at[0] + js::cos(a) * h - js::sin(a) * o2, at[1] + js::sin(a) * h + js::cos(a) * o2],
                        ]);
                        o2 += 0.45 + 0.2 * r_x.next();
                    }
                }
            }
        }
    }
    // ---- mark top-first, then clip each layer against higher z
    let mark_all = |msk: &mut Sheet, s: &[Vec<P2>], z: i32, r: f64| {
        for p in s {
            for q in resample(p, 0.7) {
                msk.mark(q[0], q[1], z, 0.0, r);
            }
        }
    };
    mark_all(&mut msk, &l_chords, DZ_CHORD, 0.5);
    mark_all(&mut msk, &l_cont, DZ_BASE, 0.8);
    mark_all(&mut msk, &l_surprise, DZ_SURPRISE, 0.8);
    for (spine, w) in &l_body {
        for p in spine {
            msk.mark(p[0], p[1], DZ_RIBBON, 0.0, w / 2.0);
        }
    }
    mark_all(&mut msk, &l_rails, DZ_RIBBON, 0.8);
    let fans: Vec<Vec<P2>> = l_fans.iter().map(|f| f.0.clone()).collect();
    mark_all(&mut msk, &fans, DZ_FAN, 0.6);
    let clip = |msk: &Sheet, s: &[Vec<P2>], z: i32| -> Vec<Vec<P2>> {
        let mut out_s = Vec::new();
        for p in s {
            let mut cur: Vec<P2> = Vec::new();
            for q in resample(p, 0.5) {
                let o2 = if q[0] < 1.0 || q[1] < 1.0 || q[0] > W - 1.0 || q[1] > H - 1.0 { 99 } else { msk.owner[cell_of(q[0], q[1])] };
                if o2 > z {
                    if cur.len() > 3 {
                        out_s.push(std::mem::take(&mut cur));
                    }
                    cur.clear();
                } else {
                    cur.push(q);
                }
            }
            if cur.len() > 3 {
                out_s.push(cur);
            }
        }
        out_s.into_iter().filter(|q| poly_len(q) > 3.0).collect()
    };
    let cap_to = |s: Vec<Vec<P2>>, cap: f64| -> Vec<Vec<P2>> {
        let mut out_s = Vec::new();
        let mut s2 = 0.0;
        for p in s {
            let l = poly_len(&p);
            if s2 + l > cap {
                break;
            }
            s2 += l;
            out_s.push(p);
        }
        out_s
    };
    let mut layers: HashMap<&'static str, Vec<Vec<P2>>> = HashMap::new();
    layers.insert("chord", cap_to(clip(&msk, &l_chords, DZ_CHORD), cap_slash * 0.6));
    layers.insert("wedge", cap_to(clip(&msk, &l_wedges, DZ_FAN), cap_slash * 0.4 + cap_fans * 0.3));
    layers.insert("cont", cap_to(clip(&msk, &l_cont, DZ_BASE), cap_cont * 0.4));
    layers.insert("ribbon", cap_to(clip(&msk, &l_rails, DZ_RIBBON), cap_cont * 0.6));
    layers.insert("fan", cap_to(clip(&msk, &fans, DZ_FAN), cap_fans * 0.7));
    layers.insert("surprise", cap_to(clip(&msk, &l_surprise, DZ_SURPRISE), cap_surprise));
    // tone T (4 mm grid)
    let mut tg = vec![0f32; fx_n * fy_n];
    let mut gh: Vec<[f64; 4]> = Vec::new();
    for &id in &m.geo_order {
        let g = &geo[&id];
        let mut i = 0;
        while i < g.c.len() {
            gh.push([g.c[i][0], g.c[i][1], id as f64, i as f64]);
            i += 6;
        }
    }
    let gh8 = point_hash(&gh, 8.0, |q| (q[0], q[1]));
    for j in 0..fy_n {
        for i in 0..fx_n {
            let (x, y) = (i as f64 * G, j as f64 * G);
            if jg[j * fx_n + i] != 0 {
                continue;
            }
            let mut best: Option<[f64; 4]> = None;
            let mut bd = 25.0;
            let gx = (x / 8.0).floor();
            let gy = (y / 8.0).floor();
            for u in -3..=3 {
                for v in -3..=3 {
                    if let Some(b) = gh8.get(&hkey(gx + u as f64, gy + v as f64)) {
                        for q in b {
                            let d = hypot(q[0] - x, q[1] - y);
                            if d < bd {
                                bd = d;
                                best = Some(*q);
                            }
                        }
                    }
                }
            }
            let mut lobe = 1.0;
            if let Some(q) = best {
                let g = &geo[&(q[2] as usize)];
                let k = q[3] as usize;
                if g.b[k].abs() > 0.2 {
                    lobe = if ((x - g.c[k][0]) * g.nx[k] + (y - g.c[k][1]) * g.ny[k]) * g.b[k] > 0.0 { 1.5 } else { 0.6 };
                }
            }
            tg[j * fx_n + i] = ((0.35 + ar(clamp(x, 0.0, W - 1.0), clamp(y, 0.0, H - 1.0))) * (1.0 + 0.4 * chi.at(x, y)) * lobe * jring[j * fx_n + i] as f64) as f32;
        }
    }
    {
        let mut vals: Vec<f64> = tg.iter().map(|&v| v as f64).filter(|&v| v > 0.0).collect();
        vals.sort_by(|a, b| a.partial_cmp(b).unwrap());
        let want = if cov > 1.0 { 6.0 } else { 4.0 };
        if vals.len() > 10 {
            let p = |q: f64| vals[(q * (vals.len() as f64 - 1.0)).floor() as usize];
            let mx = vals[vals.len() - 1];
            let (mut lo, mut hi) = (1.0, 8.0);
            for _ in 0..20 {
                let gm = (lo + hi) / 2.0;
                if js::pow(p(0.9), gm) / js::pow(p(0.5), gm) >= want {
                    hi = gm;
                } else {
                    lo = gm;
                }
            }
            let gm = js::min(hi, if cov > 1.0 { 3.0 } else { 2.2 });
            for c in tg.iter_mut() {
                *c = if *c > 0.0 { (0.12 + 0.88 * js::pow(*c as f64 / mx, gm)) as f32 } else { 0.0 };
            }
        }
    }
    // facets
    let mut r_p = rng_for(seed, &[6190]);
    struct Fac {
        x: f64,
        y: f64,
        sp: f64,
        dth: f64,
        w: f64,
    }
    let mut fac: Vec<Fac> = Vec::new();
    let mut t = 0;
    while t < 400 && fac.len() < 70 {
        t += 1;
        let x = W * r_p.next();
        let y = H * r_p.next();
        let sp = 25.0 + 25.0 * r_p.next();
        if fac.iter().any(|f| hypot(f.x - x, f.y - y) < js::min(sp, f.sp)) {
            continue;
        }
        let dth = rad((r_p.next() - 0.5) * 50.0);
        let w = 0.25 + 1.2 * r_p.next() * r_p.next() + 0.3 * r_p.next();
        fac.push(Fac { x, y, sp, dth, w });
    }
    const FG: f64 = 2.0;
    let fw = (W / FG).ceil() as usize;
    let fh = (H / FG).ceil() as usize;
    let mut fac_id = vec![0i16; fw * fh];
    for j in 0..fh {
        for i in 0..fw {
            let x = i as f64 * FG + 1.0;
            let y = j as f64 * FG + 1.0 + 3.0 * n_a.at(ph + 700.0 + x / 25.0);
            let (mut b, mut bd) = (0usize, 1e18);
            for (k, f) in fac.iter().enumerate() {
                let d = (f.x - x) * (f.x - x) + (f.y - y) * (f.y - y);
                if d < bd {
                    bd = d;
                    b = k;
                }
            }
            fac_id[j * fw + i] = b as i16;
        }
    }
    let fac_at = |x: f64, y: f64| -> usize {
        let j = clamp((y / FG).floor(), 0.0, fh as f64 - 1.0) as usize;
        let i = clamp((x / FG).floor(), 0.0, fw as f64 - 1.0) as usize;
        fac_id[j * fw + i] as usize
    };
    let tg0 = tg.clone();
    for j in 0..fy_n {
        for i in 0..fx_n {
            let c = j * fx_n + i;
            tg[c] = (tg[c] as f64 * fac[fac_at(i as f64 * G, j as f64 * G)].w) as f32;
        }
    }
    let tone = |x: f64, y: f64| bil(&tg, x, y);
    // voids: hard-edged shards
    let mut void_m = vec![0u8; N];
    if cov > 0.0 {
        let mut r_v = rng_for(seed, &[6183]);
        let want = 1 + js::round(js::min(1.0, cov) * 3.0) as usize;
        let mut cand: Vec<(f64, f64, f64)> = Vec::new();
        let mut y = 20.0;
        while y < H - 20.0 {
            let mut x = 20.0;
            while x < W - 20.0 {
                let t = tone(x, y);
                if t > 0.45 && j_dist(x, y) > jr + 20.0 && (db_d[cell_of(x, y)] as f64) > 6.0 {
                    let cxx = x + (r_v.next() - 0.5) * 8.0;
                    let cyy = y + (r_v.next() - 0.5) * 8.0;
                    let tt = t + 0.3 * r_v.next();
                    cand.push((cxx, cyy, tt));
                }
                x += 12.0;
            }
            y += 12.0;
        }
        cand.sort_by(|a, b| b.2.partial_cmp(&a.2).unwrap());
        let mut kept: Vec<(f64, f64)> = Vec::new();
        for c in &cand {
            if kept.len() >= want {
                break;
            }
            if kept.iter().any(|k| hypot(k.0 - c.0, k.1 - c.1) < 70.0) {
                continue;
            }
            kept.push((c.0, c.1));
        }
        for c in &kept {
            let n = 5 + (3.0 * r_v.next()).floor() as usize;
            let rr = 12.0 + 23.0 * r_v.next();
            let a0 = r_v.next() * PI * 2.0;
            let stretch = 1.0 + 1.2 * r_v.next();
            let rot = theta(c.0, c.1);
            let mut poly: Vec<P2> = Vec::new();
            for q in 0..n {
                let a = a0 + q as f64 * 2.0 * PI / n as f64 + (r_v.next() - 0.5) * 0.5;
                let r = rr * (0.5 + 0.6 * r_v.next());
                let lx = js::cos(a) * r * stretch;
                let ly = js::sin(a) * r;
                poly.push([c.0 + lx * js::cos(rot) - ly * js::sin(rot), c.1 + lx * js::sin(rot) + ly * js::cos(rot)]);
            }
            let (mut minx, mut maxx, mut miny, mut maxy) = (f64::INFINITY, f64::NEG_INFINITY, f64::INFINITY, f64::NEG_INFINITY);
            for p in &poly {
                minx = js::min(minx, p[0]);
                maxx = js::max(maxx, p[0]);
                miny = js::min(miny, p[1]);
                maxy = js::max(maxy, p[1]);
            }
            let mut y = js::max(0.0, miny.floor());
            while y < js::min(H, maxy.ceil()) {
                let mut x = js::max(0.0, minx.floor());
                while x < js::min(W, maxx.ceil()) {
                    let mut inside = false;
                    let mut b = n - 1;
                    for a in 0..n {
                        let [xa, ya] = poly[a];
                        let [xb, yb] = poly[b];
                        if (ya > y + 0.5) != (yb > y + 0.5) && x + 0.5 < (xb - xa) * (y + 0.5 - ya) / (yb - ya) + xa {
                            inside = !inside;
                        }
                        b = a;
                    }
                    if inside {
                        void_m[y as usize * GW + x as usize] = 1;
                    }
                    x += 1.0;
                }
                y += 1.0;
            }
        }
    }
    // ---- ground: scrubs
    let other_ink: f64 = ["chord", "wedge", "cont", "ribbon", "fan", "surprise"].iter().map(|k| layers.get(k).map_or(0.0, |s| s.iter().map(|p| poly_len(p)).sum::<f64>())).sum();
    let ground_cap = js::max(0.0, room - other_ink) * smooth(0.0, 1.0, cov);
    let pv5 = if legacy { 1.0 } else { clamp(prm.planes.unwrap(), 0.0, 1.0) };
    let grow_cap = if legacy {
        0.0
    } else if pv5 < 0.5 {
        ground_cap - js::min(ground_cap * (0.05 + 0.4 * pv5), 1500.0 + 5000.0 * pv5)
    } else {
        ground_cap * train_share
    };
    if grow_cap > 0.0 {
        let tone0 = |x: f64, y: f64| bil(&tg0, x, y);
        let g5 = grow_field(seed, grow_cap, mu, &m.out, &layers, &void_m, &|x, y| j_dist(x, y) < 0.4 * jr, &tone0);
        for p in &g5 {
            for q in p {
                msk.mark(q[0], q[1], DZ_FAN, 0.0, 0.7);
            }
        }
        layers.insert("grow", g5);
    }
    let planes_v = if legacy { 1.0 } else { clamp(prm.planes.unwrap(), 0.0, 1.0) };
    let evt = !legacy && planes_v < 0.5;
    let z_g = if evt { DZ_BASE } else { DZ_GROUND };
    let mut evt_f: Option<HashSet<usize>> = None;
    if evt {
        let mut r_e = rng_for(seed, &[6195]);
        let mut fs: Vec<(usize, f64, f64)> = fac
            .iter()
            .enumerate()
            .map(|(k, f)| {
                let d = db_d[cell_of(clamp(f.x, 0.0, W - 1.0), clamp(f.y, 0.0, H - 1.0))] as f64;
                (k, d, r_e.next())
            })
            .collect();
        fs.retain(|f| f.1 < 10.0 && !is_j(fac[f.0].x, fac[f.0].y) && chi.at(fac[f.0].x, fac[f.0].y) < 0.3);
        fs.sort_by(|a, b| a.2.partial_cmp(&b.2).unwrap());
        evt_f = Some(fs.iter().take(1 + js::round(4.0 * planes_v) as usize).map(|f| f.0).collect());
    }
    let plane_cap = ground_cap - grow_cap;
    if plane_cap > 0.0 {
        let scrub = |mut x0: f64, mut y0: f64, r: &mut Rng, dth: f64| -> Option<Vec<P2>> {
            let f0 = fac_at(x0, y0);
            let bleed = r.next() < 0.1;
            {
                let th0 = theta(x0, y0) + dth + fac[f0].dth;
                for _ in 0..160 {
                    let bx = x0 - js::cos(th0) * 0.5;
                    let by = y0 - js::sin(th0) * 0.5;
                    if bx < 3.0 || by < 3.0 || bx > W - 3.0 || by > H - 3.0 || fac_at(bx, by) != f0 || msk.owner[cell_of(bx, by)] > z_g || void_m[cell_of(bx, by)] != 0 {
                        break;
                    }
                    x0 = bx;
                    y0 = by;
                }
            }
            let u0 = r.next();
            let passes = if u0 < 0.4 {
                1
            } else if u0 < 0.8 {
                2
            } else {
                3
            };
            let side = if r.next() < 0.5 { 1.0 } else { -1.0 };
            let nz = Noise1::new(r);
            let nph = r.next() * 100.0;
            let (mut x, mut y, mut dir) = (x0, y0, 1.0);
            let mut p: Vec<P2> = Vec::new();
            let mut s = 0.0;
            r.next();
            for k in 0..passes {
                let len = clamp(lognorm(r, 50.0, 0.5), 20.0, 130.0) * if k > 0 { 0.5 + 0.4 * r.next() } else { 1.0 };
                let (mut t, mut moved) = (0.0, 0);
                while t < len {
                    let th = theta(x, y) + dth + fac[f0].dth;
                    let lat = nz.at(nph + s / 18.0) * 0.06;
                    let nx = x + dir * js::cos(th) * 0.5 - js::sin(th) * lat;
                    let ny = y + dir * js::sin(th) * 0.5 + js::cos(th) * lat;
                    let tv = if evt { 0.6 } else { tone(nx, ny) };
                    if nx < 3.0
                        || ny < 3.0
                        || nx > W - 3.0
                        || ny > H - 3.0
                        || msk.owner[cell_of(nx, ny)] > z_g
                        || tv < 0.06 + 0.12 * (0.5 + 0.5 * dry.at(nx / 9.0, ny / 9.0))
                        || is_j(nx, ny)
                        || void_m[cell_of(nx, ny)] != 0
                        || (fac_at(nx, ny) != f0 && !bleed)
                    {
                        break;
                    }
                    x = nx;
                    y = ny;
                    p.push([x, y]);
                    t += 0.5;
                    s += 0.5;
                    moved += 1;
                }
                if moved < 4 && k == 0 {
                    return None;
                }
                if moved < 4 {
                    break;
                }
                let th = theta(x, y) + dth + fac[f0].dth;
                let a = 0.15 + 0.45 * r.next();
                let hx = dir * js::cos(th);
                let hy = dir * js::sin(th);
                let qx = -js::sin(th) * side;
                let qy = js::cos(th) * side;
                x += qx * a + hx * 0.4;
                y += qy * a + hy * 0.4;
                p.push([x, y]);
                dir = -dir;
            }
            if p.len() > 30 {
                Some(p)
            } else {
                None
            }
        };
        let dry_brush = |p: &[P2]| -> Vec<Vec<P2>> {
            let a = p[0];
            let b = p[(p.len() - 1).min(40)];
            let h = js::atan2(b[1] - a[1], b[0] - a[0]);
            let c = js::cos(h);
            let sn = js::sin(h);
            let mut pieces: Vec<Vec<P2>> = Vec::new();
            let mut cur: Vec<P2> = Vec::new();
            for q in p {
                let u = (q[0] * c + q[1] * sn) / 40.0;
                let v = (-q[0] * sn + q[1] * c) / 5.0;
                let thr = 0.55 - 0.45 * tone(q[0], q[1]);
                if dry.at(u, v) > thr {
                    if !cur.is_empty() {
                        pieces.push(std::mem::take(&mut cur));
                    }
                    cur.clear();
                } else {
                    cur.push(*q);
                }
            }
            if !cur.is_empty() {
                pieces.push(cur);
            }
            let mut merged: Vec<Vec<P2>> = Vec::new();
            for q in pieces {
                if let Some(l) = merged.last_mut() {
                    let e = l[l.len() - 1];
                    if hypot(q[0][0] - e[0], q[0][1] - e[1]) < 1.0 {
                        l.extend(q);
                        continue;
                    }
                }
                merged.push(q);
            }
            merged.into_iter().filter(|q| poly_len(q) >= 6.0).collect()
        };
        const C: f64 = 10.0;
        struct Cell {
            i: i64,
            x0: f64,
            y0: f64,
            w: f64,
            cross: bool,
        }
        let mut cells: Vec<Cell> = Vec::new();
        for cy2 in 0..(H / C).ceil() as i64 {
            for cx2 in 0..(W / C).ceil() as i64 {
                let x = cx2 as f64 * C + C / 2.0;
                let y = cy2 as f64 * C + C / 2.0;
                let t = if evt { js::max(0.5, tone(x, y)) } else { tone(x, y) };
                if t <= 0.02 || evt_f.as_ref().is_some_and(|e| !e.contains(&fac_at(x, y))) {
                    continue;
                }
                let cross = chi.at(x, y) > 0.5 || cov > 1.0 || (dry.at(x / 30.0 + 7.0, y / 30.0 + 3.0) > 0.45 && t > 0.6);
                cells.push(Cell { i: cy2 * 100 + cx2, x0: cx2 as f64 * C, y0: cy2 as f64 * C, w: js::pow(t, 1.3), cross });
            }
        }
        struct Cq {
            c: usize,
            j: i64,
            u: f64,
            x: f64,
            y: f64,
            cr: bool,
        }
        let mut cand: Vec<Cq> = Vec::new();
        for (ci, c) in cells.iter().enumerate() {
            let mut r = rng_for(seed, &[6181, c.i]);
            for j in 0..14 {
                let u = r.next();
                let x = c.x0 + C * r.next();
                let y = c.y0 + C * r.next();
                let cr = c.cross && r.next() < 0.5;
                cand.push(Cq { c: ci, j, u, x, y, cr });
            }
        }
        let made: std::cell::RefCell<HashMap<i64, Vec<Vec<P2>>>> = std::cell::RefCell::new(HashMap::new());
        let make = |q: &Cq| -> Vec<Vec<P2>> {
            let k = cells[q.c].i * 16 + q.j;
            if let Some(v) = made.borrow().get(&k) {
                return v.clone();
            }
            let mut r = rng_for(seed, &[6181, cells[q.c].i, q.j + 1]);
            let dth = if q.cr { rad(25.0 + 15.0 * r.next()) } else { 0.0 };
            let p = scrub(q.x, q.y, &mut r, dth);
            let v = p.map_or_else(Vec::new, |p| dry_brush(&p));
            made.borrow_mut().insert(k, v.clone());
            v
        };
        let ink_at = |dm: f64| -> (f64, Vec<Vec<Vec<P2>>>) {
            let mut s = 0.0;
            let mut keep = Vec::new();
            for q in &cand {
                if q.u < clamp(dm * cells[q.c].w, 0.0, 1.0) {
                    let ps = make(q);
                    if !ps.is_empty() {
                        for p in &ps {
                            s += poly_len(p);
                        }
                        keep.push(ps);
                    }
                }
            }
            (s, keep)
        };
        let (mut lo, mut hi) = (0.0, 1.0);
        let mut res = ink_at(hi);
        while res.0 < plane_cap && hi < 64.0 {
            lo = hi;
            hi *= 2.0;
            res = ink_at(hi);
        }
        for _ in 0..7 {
            let mid = (lo + hi) / 2.0;
            let r2 = ink_at(mid);
            if r2.0 > plane_cap {
                hi = mid;
            } else {
                lo = mid;
                res = r2;
            }
        }
        layers.insert("ground", res.1.into_iter().flatten().collect());
    }
    // ---- order the density strokes (greedy nearest end, with reversal), then emit per layer
    let order = |s: &[Vec<P2>]| -> Vec<Vec<P2>> {
        let mut left: Vec<Vec<P2>> = s.to_vec();
        let mut out_s: Vec<Vec<P2>> = Vec::new();
        let mut cur = [0.0, 0.0];
        while !left.is_empty() {
            let (mut bi, mut bd, mut rev) = (0usize, 1e18, false);
            for (i, p) in left.iter().enumerate() {
                let (a, b) = (p[0], p[p.len() - 1]);
                let da = (a[0] - cur[0]) * (a[0] - cur[0]) + (a[1] - cur[1]) * (a[1] - cur[1]);
                let db = (b[0] - cur[0]) * (b[0] - cur[0]) + (b[1] - cur[1]) * (b[1] - cur[1]);
                if da < bd {
                    bd = da;
                    bi = i;
                    rev = false;
                }
                if db < bd {
                    bd = db;
                    bi = i;
                    rev = true;
                }
            }
            let mut q = left.remove(bi);
            if rev {
                q.reverse();
            }
            cur = q[q.len() - 1];
            if let Some(l) = out_s.last_mut() {
                let e = l[l.len() - 1];
                if hypot(q[0][0] - e[0], q[0][1] - e[1]) < 1.2 {
                    l.extend(q);
                    continue;
                }
            }
            out_s.push(q);
        }
        out_s
    };
    let mut added: Vec<Line> = Vec::new();
    for k in ["grow", "ground", "fan", "wedge", "ribbon", "cont", "surprise", "chord"] {
        if let Some(s) = layers.get(k).filter(|s| !s.is_empty()) {
            added.push(Line { kind: "density", ch: -1, strokes: order(s) });
        }
    }
    m.out.extend(added);
}

/// `growField(o)`: echo trains grown out of the lines (meander 5).
#[allow(clippy::too_many_arguments, clippy::cognitive_complexity)]
fn grow_field(seed: f64, cap: f64, mu: f64, out: &[Line], layers: &HashMap<&'static str, Vec<Vec<P2>>>, void_m: &[u8], is_j: &dyn Fn(f64, f64) -> bool, t0: &dyn Fn(f64, f64) -> f64) -> Vec<Vec<P2>> {
    let mut r_g = rng_for(seed, &[6191]);
    let mut occ = vec![-1i32; N];
    let mut g_own = vec![-1i32; N];
    let mut g_k = vec![0i32; N];
    struct Src {
        p: Vec<P2>,
        seedable: bool,
        id: usize,
    }
    let mut src: Vec<Src> = Vec::new();
    let mut add_src = |p: &[P2], seedable: bool, occ: &mut Vec<i32>| {
        if p.len() < 3 {
            return;
        }
        let id = src.len();
        src.push(Src { p: p.to_vec(), seedable, id });
        for q in resample(p, 0.5) {
            for (a, b) in [(-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5), (0.5, 0.5)] {
                let x = (q[0] + a).floor();
                let y = (q[1] + b).floor();
                if x >= 0.0 && y >= 0.0 && x < GW as f64 && y < GH as f64 {
                    occ[y as usize * GW + x as usize] = id as i32;
                }
            }
        }
    };
    for l in out {
        for st in &l.strokes {
            add_src(st, poly_len(st) >= 25.0, &mut occ);
        }
    }
    for k in ["cont", "ribbon"] {
        for st in layers.get(k).map(|v| v.as_slice()).unwrap_or(&[]) {
            add_src(st, poly_len(st) >= 25.0, &mut occ);
        }
    }
    for k in ["chord", "wedge", "fan", "surprise"] {
        for st in layers.get(k).map(|v| v.as_slice()).unwrap_or(&[]) {
            add_src(st, false, &mut occ);
        }
    }
    let cell_ok = |x: f64, y: f64| x >= 3.0 && y >= 3.0 && x <= W - 3.0 && y <= H - 3.0;
    struct GCand {
        s: usize,
        ci: usize,
        len: f64,
        sg: f64,
        sc: f64,
        r: Vec<P2>,
    }
    let mut cands: Vec<GCand> = Vec::new();
    for s in &src {
        if !s.seedable {
            continue;
        }
        let r = resample(&s.p, 1.0);
        let k = curvature_of(&r);
        let n = r.len();
        let mut alt = if r_g.next() < 0.5 { 1.0 } else { -1.0 };
        let mut i = 8 + (r_g.next() * 15.0).floor() as usize;
        while i + 8 < n {
            let (mut bi, mut bk) = (i, 0.0);
            for j in i.saturating_sub(12)..(i + 12).min(n) {
                if k[j].abs() > bk {
                    bk = k[j].abs();
                    bi = j;
                }
            }
            let bend = bk > 0.02;
            for pref in [1, 0] {
                let base = if bend {
                    js::sign(k[bi])
                } else if pref == 1 {
                    alt = -alt;
                    alt
                } else {
                    alt
                };
                let sg = base * if pref == 1 { 1.0 } else { -1.0 };
                let (nx, ny) = {
                    let a = r[bi.saturating_sub(1)];
                    let b = r[(bi + 1).min(n - 1)];
                    let l = hypot(b[0] - a[0], b[1] - a[1]);
                    let l = if l == 0.0 || l.is_nan() { 1.0 } else { l };
                    (-(b[1] - a[1]) / l * sg, (b[0] - a[0]) / l * sg)
                };
                let mut open = 0.0;
                for d in [1.5, 5.0, 10.0, 16.0] {
                    let x = r[bi][0] + nx * d;
                    let y = r[bi][1] + ny * d;
                    if !cell_ok(x, y) {
                        break;
                    }
                    let c = cell_of(x, y);
                    let oc = occ[c];
                    if (oc >= 0 && oc != s.id as i32) || is_j(x, y) || void_m[c] != 0 {
                        break;
                    }
                    open += 1.0;
                }
                if open < 2.0 {
                    continue;
                }
                let med = if bend { js::max(60.0, 0.9 * PI / if bk == 0.0 { 1.0 } else { bk }) } else { 90.0 };
                let len = clamp(lognorm(&mut r_g, med, 0.4), 40.0, 220.0);
                let sc = (0.4 + js::min(1.0, bk * 30.0)) * open * (0.3 + t0(r[bi][0], r[bi][1])) * (0.4 + r_g.next()) * if pref == 1 { 1.0 } else { 0.45 };
                let _u = r_g.next();
                cands.push(GCand { s: s.id, ci: bi, len, sg, sc, r: r.clone() });
            }
            i += 15 + (15.0 * r_g.next()).floor() as usize;
        }
    }
    cands.sort_by(|a, b| b.sc.partial_cmp(&a.sc).unwrap());
    let mut covered: HashMap<i64, f64> = HashMap::new();
    let mut trains_out: Vec<Vec<P2>> = Vec::new();
    let mut ink = 0.0;
    let mut tid: i64 = 0;
    let mut n_trains = 0;
    let dry_f = Noise2::new(&mut rng_for(seed, &[6196]));
    let finish = |p: &[P2], r: &mut Rng| -> Vec<Vec<P2>> {
        let n = p.len();
        if n < 8 {
            return vec![p.to_vec()];
        }
        let nz = Noise1::new(r);
        let ph = r.next() * 100.0;
        let amp = 0.08 + 0.16 * r.next();
        let mut q: Vec<P2> = (0..n)
            .map(|i| {
                let (nx, ny) = normal_of(p, i);
                let w = amp * (nz.at(ph + i as f64 * 0.5 / 7.0) + 0.45 * nz.at(ph + 40.0 + i as f64 * 0.5 / 1.6));
                [p[i][0] + nx * w, p[i][1] + ny * w]
            })
            .collect();
        let cut = |m: f64| -> usize { js::max(0.0, js::min(m, (n as f64 / 4.0).floor())) as usize };
        let c0 = cut((r.next() * r.next() * 10.0).floor());
        let c1 = cut((r.next() * r.next() * 10.0).floor());
        q = if c0 < n - c1 { q[c0..n - c1].to_vec() } else { Vec::new() };
        if r.next() < 0.35 && q.len() > 20 {
            let back = (q.len() as f64 * (0.4 + 0.5 * r.next())).floor() as usize;
            let off = (0.15 + 0.3 * r.next()) * if r.next() < 0.5 { 1.0 } else { -1.0 };
            let mut rr: Vec<P2> = Vec::new();
            let ql = q.len();
            let mut i = ql as i64 - 1;
            while i >= ql as i64 - back as i64 {
                let iu = i as usize;
                let (nx, ny) = normal_of(&q, iu);
                let w = off * (1.0 + 0.4 * nz.at(ph + 90.0 + iu as f64 / 20.0));
                rr.push([q[iu][0] + nx * w, q[iu][1] + ny * w]);
                i -= 1;
            }
            q.extend(rr);
        }
        if q.is_empty() {
            return Vec::new();
        }
        let a = q[0];
        let b = q[(q.len() - 1).min(30)];
        let h = js::atan2(b[1] - a[1], b[0] - a[0]);
        let c = js::cos(h);
        let sn = js::sin(h);
        let mut pcs = Vec::new();
        let mut cur: Vec<P2> = Vec::new();
        for pt in &q {
            if dry_f.at((pt[0] * c + pt[1] * sn) / 35.0 + 5.0, (-pt[0] * sn + pt[1] * c) / 4.0) > 0.55 {
                if cur.len() > 6 {
                    pcs.push(std::mem::take(&mut cur));
                }
                cur.clear();
            } else {
                cur.push(*pt);
            }
        }
        if cur.len() > 6 {
            pcs.push(cur);
        }
        pcs
    };
    #[derive(Clone)]
    struct St {
        tid: i64,
        src: usize,
        open: f64,
        g: f64,
        beta: f64,
        phi: f64,
        mcap: i64,
        k: i64,
        pinch: f64,
        lam: f64,
        ph: f64,
        child: bool,
        gen: i64,
        k0: i64,
    }
    struct Tr {
        out_p: Vec<Vec<P2>>,
        ink_t: f64,
        queue: Vec<(Vec<P2>, f64)>,
        why: &'static str,
        cur: Vec<P2>,
        k_end: i64,
    }
    let echo_train = |p0: &[P2], sg: f64, st: &St, ink: f64, g_own: &mut Vec<i32>, g_k: &mut Vec<i32>| -> Tr {
        let mut r_t = rng_for(seed, &[6192, st.tid, st.gen]);
        let nz_t = Noise1::new(&mut r_t);
        let mut out_p: Vec<Vec<P2>> = Vec::new();
        let mut slide = 0.0;
        let mut cur = resample(p0, 0.5);
        let mut g = st.g;
        let mut muts = 0;
        let mut oxb = 0;
        let l0 = poly_len(p0);
        struct Chute {
            x: f64,
            y: f64,
            w: f64,
            gr: f64,
        }
        let mut chutes: Vec<Chute> = Vec::new();
        let mut active = 0;
        let mut ink_t = 0.0;
        let mut queue: Vec<(Vec<P2>, f64)> = Vec::new();
        let mut end_why = "end";
        let mut k = st.k0;
        while k < st.k0 + st.k && ink + ink_t < cap {
            let kk = k - st.k0;
            let n = cur.len();
            if n < 16 {
                break;
            }
            let mut kap = curvature_of(&cur);
            for _ in 0..2 {
                let mut t = vec![0.0; n];
                let mut acc = 0.0;
                let w: i64 = 16;
                for i in -w..n as i64 + w {
                    if i + w < n as i64 {
                        acc += kap[((n - 1) as i64).min(i + w) as usize];
                    }
                    if i - w - 1 >= 0 {
                        acc -= kap[(i - w - 1) as usize];
                    }
                    if i >= 0 && i < n as i64 {
                        t[i as usize] = acc / (((n - 1) as i64).min(i + w) - 0.max(i - w) + 1) as f64;
                    }
                }
                kap = t;
            }
            let mut km = 0.0;
            for v in &kap {
                km += v.abs();
            }
            km = js::max(km / n as f64, 0.004);
            if km > 1.0 / 12.0 {
                break;
            }
            struct Bump {
                i: f64,
                w: f64,
                a: f64,
                lam: f64,
            }
            let mut bump: Option<Bump> = None;
            if kk >= 2 && muts < st.mcap {
                let r = r_t.next();
                if r < 0.06 * mu {
                    let f = if r_t.next() < 0.35 { 0.45 } else { 1.6 + 0.9 * r_t.next() };
                    g = clamp(g * f, 0.35, 2.2);
                    muts += 1;
                    active = 8;
                } else if r < 0.11 * mu {
                    let (mut bi, mut bk) = (0usize, 1e9);
                    for _ in 0..6 {
                        let i = (n as f64 * (0.2 + 0.6 * r_t.next())).floor() as usize;
                        if kap[i].abs() < bk {
                            bk = kap[i].abs();
                            bi = i;
                        }
                    }
                    let w = (15.0 + 30.0 * r_t.next()) / 0.5;
                    let a = g * (1.0 + 2.0 * r_t.next());
                    let lam = 14.0 + 22.0 * r_t.next();
                    bump = Some(Bump { i: bi as f64, w, a, lam });
                    muts += 1;
                    active = 30;
                } else if r < 0.15 * mu {
                    let p = cur[(n as f64 * (0.15 + 0.7 * r_t.next())).floor() as usize];
                    let w = 3.0 + 5.0 * r_t.next();
                    let gr = 1.15 + 0.25 * r_t.next();
                    chutes.push(Chute { x: p[0], y: p[1], w, gr });
                    muts += 1;
                } else if r < 0.18 * mu && !st.child && n > 120 {
                    let i = (n as f64 * (0.35 + 0.3 * r_t.next())).floor() as usize;
                    let gq = clamp(g * (0.6 + r_t.next()), 0.35, 2.2);
                    queue.push((cur[i..].to_vec(), gq));
                    cur.truncate(i + 1);
                    muts += 1;
                    k += 1;
                    continue;
                }
            }
            g = clamp(g * (1.0 + (r_t.next() - 0.5) * 0.16) * st.open, 0.3, 2.2);
            let mut s_at = vec![0f32; n];
            for i in 1..n {
                s_at[i] = (s_at[i - 1] as f64 + hypot(cur[i][0] - cur[i - 1][0], cur[i][1] - cur[i - 1][1])) as f32;
            }
            slide += (r_t.next() - 0.5) * 3.0;
            let mut e: Vec<P2> = Vec::with_capacity(n);
            for i in 0..n {
                let (nx0, ny0) = normal_of(&cur, i);
                let (nx, ny) = (nx0 * sg, ny0 * sg);
                let mut d = g * (1.0 - st.beta * clamp(kap[i] * sg / km, -2.0, 2.0) * 0.5) * (1.0 + st.phi * (i as f64 / (n - 1) as f64 - 0.5)) * (1.0 + st.pinch * nz_t.at(st.ph + (s_at[i] as f64 + slide) / st.lam));
                if let Some(bp) = &bump {
                    if (i as f64 - bp.i).abs() < bp.w / 2.0 {
                        let t = (i as f64 - bp.i) / (bp.w / 2.0);
                        d += bp.a * 0.5 * (1.0 + js::cos(PI * t)) * js::sin(2.0 * PI * (i as f64 - bp.i) * 0.5 / bp.lam);
                    }
                }
                d = clamp(d, 0.3, 5.0);
                e.push([cur[i][0] + nx * d, cur[i][1] + ny * d]);
            }
            let e0 = e.clone();
            e = (0..n)
                .filter(|&i| {
                    if i == 0 || i == n - 1 {
                        return true;
                    }
                    let (q, r0) = (e0[i + 1], e0[i - 1]);
                    let (dx, dy) = (q[0] - r0[0], q[1] - r0[1]);
                    let (ex, ey) = (cur[i + 1][0] - cur[i - 1][0], cur[i + 1][1] - cur[i - 1][1]);
                    dx * ex + dy * ey > 0.0
                })
                .map(|i| e0[i])
                .collect();
            let np = 9.min(3 + (k >> 3));
            for _ in 0..np {
                let m = e.len();
                e = (0..m)
                    .map(|i| {
                        if i == 0 || i == m - 1 {
                            e[i]
                        } else {
                            [e[i][0] + 0.22 * ((e[i - 1][0] + e[i + 1][0]) / 2.0 - e[i][0]), e[i][1] + 0.22 * ((e[i - 1][1] + e[i + 1][1]) / 2.0 - e[i][1])]
                        }
                    })
                    .collect();
            }
            e = resample(&e, 0.5);
            if e.len() < 16 {
                break;
            }
            let end_adj = |q: Vec<P2>, at_end: bool, r_t: &mut Rng| -> Vec<P2> {
                let ee = js::round((r_t.next() - 0.42) * 7.0) as i64;
                if ee < 0 {
                    let cut = (-ee) as usize;
                    return if at_end { q[..q.len().saturating_sub(cut)].to_vec() } else { q[cut.min(q.len())..].to_vec() };
                }
                if ee == 0 {
                    return q;
                }
                let m = q.len();
                let (a, b) = if at_end { (q[m - 4], q[m - 1]) } else { (q[3], q[0]) };
                let l = hypot(b[0] - a[0], b[1] - a[1]);
                let l = if l == 0.0 || l.is_nan() { 1.0 } else { l };
                let ext: Vec<P2> = (1..=ee).map(|j| [b[0] + (b[0] - a[0]) / l * 0.5 * j as f64, b[1] + (b[1] - a[1]) / l * 0.5 * j as f64]).collect();
                if at_end {
                    let mut q = q;
                    q.extend(ext);
                    q
                } else {
                    let mut r: Vec<P2> = ext.into_iter().rev().collect();
                    r.extend(q);
                    r
                }
            };
            e = end_adj(e, true, &mut r_t);
            e = end_adj(e, false, &mut r_t);
            if e.len() < 16 {
                break;
            }
            if active > 0 && oxb < 2 {
                active -= 1;
                let mut i = 0;
                'outer: while i + 40 < e.len() {
                    let mut j = i + 40;
                    while j < e.len() {
                        if (e[i][0] - e[j][0]).abs() < 1.6 && hypot(e[i][0] - e[j][0], e[i][1] - e[j][1]) < js::max(0.8, 1.5 * g) {
                            let mut lp = e[i..=j].to_vec();
                            lp.push(e[i]);
                            let (mut mnx, mut mxx, mut mny, mut mxy) = (1e9f64, -1e9f64, 1e9f64, -1e9f64);
                            for p in &lp {
                                mnx = js::min(mnx, p[0]);
                                mxx = js::max(mxx, p[0]);
                                mny = js::min(mny, p[1]);
                                mxy = js::max(mxy, p[1]);
                            }
                            if js::max(mxx - mnx, mxy - mny) >= 6.0 {
                                out_p.push(lp);
                                oxb += 1;
                            }
                            let mut ne = e[..=i].to_vec();
                            ne.extend_from_slice(&e[j..]);
                            e = ne;
                            break 'outer;
                        }
                        j += 2;
                    }
                    i += 2;
                }
            }
            let thr_k = k - js::max(3.0, (2.2 / g).ceil()) as i64;
            let blocked = |p: &P2, g_own: &Vec<i32>, g_k: &Vec<i32>| -> bool {
                if !cell_ok(p[0], p[1]) {
                    return true;
                }
                let c = cell_of(p[0], p[1]);
                let oc = occ[c];
                let go = g_own[c];
                if (oc >= 0 && oc != st.src as i32) || (go >= 0 && (go as i64 != st.tid || (g_k[c] as i64) < thr_k)) || void_m[c] != 0 || is_j(p[0], p[1]) {
                    return true;
                }
                chutes.iter().any(|ch| hypot(p[0] - ch.x, p[1] - ch.y) < ch.w / 2.0)
            };
            // runs as index ranges into e (the JS compares points by identity with e's ends)
            let mut runs: Vec<(usize, usize)> = Vec::new();
            let mut rc0: Option<usize> = None;
            for (idx, p) in e.iter().enumerate() {
                if blocked(p, g_own, g_k) {
                    if let Some(s0) = rc0 {
                        if idx - s0 >= 8 {
                            runs.push((s0, idx));
                        }
                    }
                    rc0 = None;
                } else if rc0.is_none() {
                    rc0 = Some(idx);
                }
            }
            if let Some(s0) = rc0 {
                if e.len() - s0 >= 8 {
                    runs.push((s0, e.len()));
                }
            }
            for ch in chutes.iter_mut() {
                let (mut bd, mut bp) = (1e9, None);
                for p in &e {
                    let d = hypot(p[0] - ch.x, p[1] - ch.y);
                    if d < bd {
                        bd = d;
                        bp = Some(*p);
                    }
                }
                if let Some(bp) = bp {
                    if bd < 6.0 {
                        ch.x = bp[0];
                        ch.y = bp[1];
                        ch.w = js::min(ch.w * ch.gr, 30.0);
                    }
                }
            }
            if runs.is_empty() {
                break;
            }
            runs.sort_by(|a, b| (b.1 - b.0).cmp(&(a.1 - a.0)));
            let mut run_pts: Vec<Vec<P2>> = Vec::new();
            for &(s0, s1) in &runs {
                let len = s1 - s0;
                let fa = lognorm(&mut r_t, 9.0, 0.8).floor();
                let fb = lognorm(&mut r_t, 9.0, 0.8).floor();
                let third = (len / 3) as f64;
                let a = if s0 != 0 { js::min(fa, third) as usize } else { 0 };
                let b = if s1 != e.len() { js::min(fb, third) as usize } else { 0 };
                run_pts.push(e[s0 + a..(s1 - b).max(s0 + a)].to_vec());
            }
            let late = (kk + 1) as f64 / st.k as f64;
            let drop = late > 0.7 && r_t.next() < (late - 0.7) * 1.6;
            for rn in &run_pts {
                for p in rn {
                    let c = cell_of(p[0], p[1]);
                    g_own[c] = st.tid as i32;
                    g_k[c] = k as i32;
                }
                if drop {
                    continue;
                }
                let arg: Vec<P2> = if k % 2 == 1 {
                    let mut r = rn.clone();
                    r.reverse();
                    r
                } else {
                    rn.clone()
                };
                for f in finish(&arg, &mut r_t) {
                    ink_t += poly_len(&f);
                    out_p.push(f);
                }
            }
            for rn in run_pts.iter().skip(1) {
                if rn.len() > 40 && queue.len() < 6 {
                    queue.push((rn.clone(), g));
                }
            }
            cur = run_pts[0].clone();
            if cur.len() < 20 {
                break;
            }
            if (cur.len() as f64 - 1.0) * 0.5 > 1.6 * l0 + 20.0 {
                end_why = "long";
                break;
            }
            if kk == st.k - 1 {
                end_why = "K";
            }
            k += 1;
        }
        Tr { out_p, ink_t, queue, why: end_why, cur, k_end: st.k0 + st.k }
    };
    for c in &cands {
        if ink >= cap {
            break;
        }
        let key = c.s as i64 * 2 + if c.sg > 0.0 { 1 } else { 0 };
        let cv = covered.get(&key).copied().unwrap_or(0.0);
        let l0 = (c.r.len() - 1) as f64;
        if cv + c.len > 0.8 * l0 + 30.0 {
            continue;
        }
        let i0 = js::max(0.0, js::round(c.ci as f64 - c.len / 2.0)) as usize;
        let i1 = js::min(c.r.len() as f64, js::round(c.ci as f64 + c.len / 2.0)) as usize;
        if (i1 as i64 - i0 as i64) < 25 {
            continue;
        }
        covered.insert(key, cv + (i1 - i0) as f64);
        let mut r_s = rng_for(seed, &[6193, tid]);
        let young = n_trains < 4;
        let open = 1.0 + 0.035 * r_s.next() * r_s.next() * if r_s.next() < 0.75 { 1.0 } else { 0.0 };
        let g = 0.35 + 1.0 * r_s.next() * r_s.next();
        let beta = (0.15 + 0.45 * mu) * (0.6 + 0.8 * r_s.next());
        let phi = if r_s.next() < 0.3 + 0.4 * mu {
            let sgn = if r_s.next() < 0.5 { -1.0 } else { 1.0 };
            sgn * (0.3 + 0.6 * r_s.next()) * js::min(1.0, mu + 0.3)
        } else {
            0.0
        };
        let mcap = 1 + js::round(3.0 * mu * if young { 1.5 } else { 0.7 }) as i64;
        let kq = js::round(clamp(lognorm(&mut r_s, if young { 45.0 } else { 24.0 }, 0.5), 6.0, 110.0)) as i64;
        let pinch = 0.25 + 0.45 * r_s.next();
        let lam = 15.0 + 35.0 * r_s.next();
        let ph = r_s.next() * 100.0;
        let st = St { tid, src: c.s, open, g, beta, phi, mcap, k: kq, pinch, lam, ph, child: false, gen: 0, k0: 0 };
        tid += 1;
        let mut todo: std::collections::VecDeque<(Vec<P2>, St)> = std::collections::VecDeque::new();
        todo.push_back((c.r[i0..i1].to_vec(), st));
        while let Some((p, st)) = todo.pop_front() {
            if ink >= cap {
                break;
            }
            let r = echo_train(&p, c.sg, &st, ink, &mut g_own, &mut g_k);
            if !r.out_p.is_empty() {
                trains_out.extend(r.out_p.iter().cloned());
                ink += r.ink_t;
                n_trains += 1;
            }
            for (qp, qg) in r.queue {
                let child = St { tid, g: qg, child: true, k: js::max(4.0, js::round(st.k as f64 * 0.6)) as i64, ..st.clone() };
                tid += 1;
                todo.push_back((qp, child));
            }
            if r.why != "end" && st.gen < 3 && r.cur.len() > 40 {
                let mut r_n = rng_for(seed, &[6194, st.tid, st.gen]);
                let g = clamp(st.g * (0.5 + 0.9 * r_n.next()), 0.4, 1.3);
                let pinch = 0.2 + 0.5 * r_n.next();
                let lam = 15.0 + 35.0 * r_n.next();
                let ph = r_n.next() * 100.0;
                let beta = (0.15 + 0.45 * mu) * (0.4 + 1.2 * r_n.next());
                let phi = if r_n.next() < 0.4 { (r_n.next() - 0.5) * 1.4 * js::min(1.0, mu + 0.3) } else { 0.0 };
                let mcap = 1 + js::round(3.0 * mu * r_n.next()) as i64;
                let kq = js::round(clamp(lognorm(&mut r_n, 22.0, 0.5), 6.0, 60.0)) as i64;
                let next = St { gen: st.gen + 1, k0: r.k_end, g, pinch, lam, ph, beta, phi, mcap, k: kq, ..st.clone() };
                todo.push_back((r.cur, next));
            }
        }
    }
    let _ = n_trains;
    trains_out
}

// Silence unused warnings for the kinds the bench does not reach.
#[allow(dead_code)]
fn _unused(_: &Chi, _: &Junc) {}
