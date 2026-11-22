//! Meander round 3, bridges (engine.js, inside `meander`): where lines of unrelated channels
//! cross, or a line's end points at another, a calm tangent-continuous curve joins them.

use std::collections::HashMap;

use super::base::*;
use super::bundle::Chi;
use super::draw::{Line, Pen, PutOpt};
use super::Prm;
use crate::jsmath as js;

pub struct BridgeCx<'a> {
    pub seed: f64,
    pub prm: &'a Prm,
    pub pen: &'a mut Pen,
    pub out: &'a mut Vec<Line>,
    pub chi: &'a Chi,
    pub ar: &'a dyn Fn(f64, f64) -> f64,
    pub firm: &'a Hand,
    pub hooks_at: &'a [P2],
    pub search_spots: &'a [P2],
    pub ink_all: &'a mut f64,
    pub ink_chaos: &'a mut f64,
}

struct Si {
    p: Vec<P2>,
    ch: i64,
    strand: bool,
}

#[derive(Clone, Copy)]
struct Q {
    si: usize,
    i: usize,
    x: f64,
    y: f64,
    tx: f64,
    ty: f64,
}

struct Cand {
    fillet: bool,
    si: usize,
    p: Vec<P2>,
    t: P2,
    q: Q,
    s: f64,
    at: P2,
    dead: bool,
    cover: Option<f64>,
}

pub fn bridges(cx: &mut BridgeCx) {
    let prm = cx.prm;
    let mut r_g = rng_for(cx.seed, &[6170]);
    let bd = clamp(prm.bridges, 0.0, 1.0);
    let n_b = js::round(bd * (1.0 + 2.0 * r_g.next())) as usize;
    let cap_ink = (0.03 + 0.05 * bd) * *cx.ink_all;
    let mut idx: HashMap<i64, Vec<Q>> = HashMap::new();
    let mut si_list: Vec<Si> = Vec::new();
    for e in cx.out.iter() {
        for st in &e.strokes {
            let p = resample(st, 1.0);
            if p.len() < 4 {
                continue;
            }
            let si = si_list.len();
            for (i, q) in p.iter().enumerate() {
                let a = p[i.saturating_sub(2)];
                let b = p[(i + 2).min(p.len() - 1)];
                let l = hypot(b[0] - a[0], b[1] - a[1]);
                let l = if l == 0.0 || l.is_nan() { 1.0 } else { l };
                let k = hkey((q[0] / 2.0).floor(), (q[1] / 2.0).floor());
                idx.entry(k).or_default().push(Q { si, i, x: q[0], y: q[1], tx: (b[0] - a[0]) / l, ty: (b[1] - a[1]) / l });
            }
            si_list.push(Si { p, ch: e.ch, strand: e.kind == "strand" });
        }
    }
    let rel = cx.pen.rel.clone();
    let nearest = |x: f64, y: f64, r: f64, ok: &dyn Fn(&Q) -> bool| -> Option<Q> {
        let mut best = None;
        let mut d2 = r * r;
        let gx = (x / 2.0).floor();
        let gy = (y / 2.0).floor();
        let rr = (r / 2.0).ceil() as i64;
        for u in -rr..=rr {
            for v in -rr..=rr {
                if let Some(b) = idx.get(&hkey(gx + u as f64, gy + v as f64)) {
                    for q in b {
                        let d = (q.x - x) * (q.x - x) + (q.y - y) * (q.y - y);
                        if d < d2 && ok(q) {
                            d2 = d;
                            best = Some(*q);
                        }
                    }
                }
            }
        }
        best
    };
    let foreign = |a: i64, b: i64| a != b && !rel.contains(&(a, b));
    let along = |q: &Q, sg: f64, mm: f64, si_list: &[Si]| -> Option<(P2, P2)> {
        let p = &si_list[q.si].p;
        let j = clamp(q.i as f64 + sg * js::round(mm), 1.0, p.len() as f64 - 2.0) as usize;
        if ((j as f64) - q.i as f64).abs() < mm * 0.7 {
            return None;
        }
        let (a, b) = (p[j - 1], p[j + 1]);
        let l = hypot(b[0] - a[0], b[1] - a[1]);
        let l = if l == 0.0 || l.is_nan() { 1.0 } else { l };
        Some((p[j], [sg * (b[0] - a[0]) / l, sg * (b[1] - a[1]) / l]))
    };
    let hermite = |p: P2, tp: P2, q: P2, tq: P2, k: f64| -> Vec<P2> {
        let l = hypot(q[0] - p[0], q[1] - p[1]);
        let m = js::max(4.0, js::round(l / 0.5)) as usize;
        let h = k * l;
        (0..=m)
            .map(|j| {
                let t = j as f64 / m as f64;
                let t2 = t * t;
                let t3 = t2 * t;
                let a = 2.0 * t3 - 3.0 * t2 + 1.0;
                let b = t3 - 2.0 * t2 + t;
                let c = -2.0 * t3 + 3.0 * t2;
                let d = t3 - t2;
                [a * p[0] + b * h * tp[0] + c * q[0] + d * h * tq[0], a * p[1] + b * h * tp[1] + c * q[1] + d * h * tq[1]]
            })
            .collect()
    };
    let mut cands: Vec<Cand> = Vec::new();
    {
        let pen = &*cx.pen;
        let ch_of = |x: f64, y: f64| -> i64 {
            if x < 0.0 || y < 0.0 || x >= W || y >= H {
                return -2;
            }
            let o = pen.sheet.owner[cell_of(x, y)];
            if o != 0 {
                pen.lin_of(o).unwrap_or(-1)
            } else {
                -1
            }
        };
        for (si, s) in si_list.iter().enumerate() {
            if !s.strand || s.p.len() < 15 {
                continue;
            }
            for end in [0, 1] {
                let p: Vec<P2> = if end == 1 {
                    s.p.clone()
                } else {
                    let mut r = s.p.clone();
                    r.reverse();
                    r
                };
                let n = p.len();
                let e = p[n - 1];
                let a = p[n - 4];
                let l = hypot(e[0] - a[0], e[1] - a[1]);
                let l = if l == 0.0 || l.is_nan() { 1.0 } else { l };
                let t = [(e[0] - a[0]) / l, (e[1] - a[1]) / l];
                let qx = nearest(e[0], e[1], 2.5, &|q: &Q| foreign(s.ch, si_list[q.si].ch));
                if let Some(qx) = qx {
                    let dot = t[0] * qx.tx + t[1] * qx.ty;
                    if dot.abs() < js::cos(rad(25.0)) {
                        cands.push(Cand { fillet: true, si, p, t, q: qx, s: 0.0, at: [qx.x, qx.y], dead: false, cover: None });
                    }
                    continue;
                }
                for s2 in 3..=40 {
                    let s2f = s2 as f64;
                    let x = e[0] + t[0] * s2f;
                    let y = e[1] + t[1] * s2f;
                    let c = ch_of(x, y);
                    if c == -2 || c == s.ch {
                        break;
                    }
                    if c < 0 {
                        continue;
                    }
                    if !foreign(s.ch, c) || s2 < 8 {
                        break;
                    }
                    let q = nearest(x, y, 3.0, &|q: &Q| si_list[q.si].ch == c);
                    if let Some(q) = q {
                        if (t[0] * q.tx + t[1] * q.ty).abs() <= js::sin(rad(45.0)) + 0.25 {
                            cands.push(Cand { fillet: false, si, p: p.clone(), t, q, s: s2f, at: [(e[0] + x) / 2.0, (e[1] + y) / 2.0], dead: false, cover: None });
                        }
                    }
                    break;
                }
            }
        }
    }
    let hand = Hand { a: cx.firm.a * 0.5, tremor: 0.0, lift: 0.0, over: 0.0, ..*cx.firm };
    let mut used = 0.0;
    let mut echo_n = 0;
    let busy: Vec<P2> = cx.hooks_at.iter().chain(cx.search_spots.iter()).copied().collect();
    let mut r_e6 = rng_for(cx.seed, &[6171]);
    let mut made: Vec<(bool, P2)> = Vec::new();
    while made.len() < n_b && !cands.is_empty() {
        let (mut bi, mut bs) = (-1i64, 0.0);
        for (i, c) in cands.iter_mut().enumerate() {
            if c.dead {
                continue;
            }
            if cx.chi.at(c.at[0], c.at[1]) > 0.4 {
                c.dead = true;
                continue;
            }
            if made.iter().any(|b| hypot(b.1[0] - c.at[0], b.1[1] - c.at[1]) < 40.0 || b.0 == c.fillet) {
                c.dead = true;
                continue;
            }
            if c.cover.is_none() {
                let (x, y) = (js::round(c.at[0]), js::round(c.at[1]));
                let pen = &*cx.pen;
                let ch_of = |x: f64, y: f64| -> i64 {
                    if x < 0.0 || y < 0.0 || x >= W || y >= H {
                        return -2;
                    }
                    let o = pen.sheet.owner[cell_of(x, y)];
                    if o != 0 {
                        pen.lin_of(o).unwrap_or(-1)
                    } else {
                        -1
                    }
                };
                let (mut cnt, mut tot) = (0.0, 0.0);
                for u in -10..=10i64 {
                    for v in -10..=10i64 {
                        if u * u + v * v > 100 {
                            continue;
                        }
                        tot += 1.0;
                        if ch_of(x + u as f64, y + v as f64) >= 0 {
                            cnt += 1.0;
                        }
                    }
                }
                c.cover = Some(cnt / tot);
            }
            let cover = c.cover.unwrap();
            if cover > 0.25 {
                c.dead = true;
                continue;
            }
            let rare = if busy.iter().chain(made.iter().map(|b| &b.1)).any(|b| hypot(b[0] - c.at[0], b[1] - c.at[1]) < 30.0) { 0.3 } else { 1.0 };
            let sc = (0.3 + (cx.ar)(c.at[0], c.at[1])) * rare * (1.0 - cover) * if c.fillet { 0.9 } else { 1.0 } + 0.01 * r_g.next();
            if sc > bs {
                bs = sc;
                bi = i as i64;
            }
        }
        if bi < 0 {
            break;
        }
        let bi = bi as usize;
        cands[bi].dead = true;
        let c = &cands[bi];
        let ch_a = si_list[c.si].ch;
        let ch_b = si_list[c.q.si].ch;
        let u = r_g.next();
        let k = 0.35 + 0.2 * u;
        let (sg, p0, tp, dist);
        if c.fillet {
            let l = 8.0 + 10.0 * r_g.next();
            let n = c.p.len();
            p0 = c.p[(n as f64 - 1.0 - js::round(l)).max(0.0) as usize];
            let da = [p0[0] - c.q.x, p0[1] - c.q.y];
            let la = hypot(da[0], da[1]);
            let la = if la == 0.0 || la.is_nan() { 1.0 } else { la };
            sg = if (da[0] * c.q.tx + da[1] * c.q.ty) / la > 0.0 { 1.0 } else { -1.0 };
            tp = [-da[0] / la, -da[1] / la];
            dist = l;
        } else {
            sg = if c.t[0] * c.q.tx + c.t[1] * c.q.ty >= 0.0 { 1.0 } else { -1.0 };
            p0 = c.p[c.p.len() - 1];
            tp = c.t;
            dist = c.s * (0.4 + 0.5 * r_g.next());
        }
        let Some((rp, rt)) = along(&c.q, sg, dist, &si_list) else { continue };
        let mut b = hermite(p0, tp, rp, rt, k);
        if !c.fillet && r_g.next() < 0.5 {
            let keep = js::max(4.0, b.len() as f64 - js::round((1.0 + 2.0 * r_g.next()) * 2.0)) as usize;
            b.truncate(keep);
        }
        let check = |bb: &[P2], pen: &Pen| -> bool {
            let ch_of = |x: f64, y: f64| -> i64 {
                if x < 0.0 || y < 0.0 || x >= W || y >= H {
                    return -2;
                }
                let o = pen.sheet.owner[cell_of(x, y)];
                if o != 0 {
                    pen.lin_of(o).unwrap_or(-1)
                } else {
                    -1
                }
            };
            let r = resample(bb, 1.0);
            if r.len() < 4 {
                return false;
            }
            let (mut turn, mut kmax) = (0.0, 0.0f64);
            for i in 1..r.len() - 1 {
                let d = wrap(js::atan2(r[i + 1][1] - r[i][1], r[i + 1][0] - r[i][0]) - js::atan2(r[i][1] - r[i - 1][1], r[i][0] - r[i - 1][0]));
                turn += d;
                kmax = js::max(kmax, d.abs());
            }
            if kmax > 1.0 / 3.0 || turn.abs() > PI {
                return false;
            }
            let (mut cross, mut prev) = (0, -1);
            for i in 0..r.len() {
                let p = r[i];
                if p[0] < 3.0 || p[1] < 3.0 || p[0] > W - 3.0 || p[1] > H - 3.0 {
                    return false;
                }
                if i < 3 || i + 4 > r.len() {
                    continue;
                }
                let cc = ch_of(p[0], p[1]);
                let f = cc >= 0 && cc != ch_a && cc != ch_b;
                if f && prev == 0 {
                    cross += 1;
                }
                prev = i32::from(f);
            }
            cross == 0
        };
        let bean = |bb: &[P2]| -> bool {
            let mut host_b = Vec::new();
            for j in 0..=40 {
                if let Some((p, _)) = along(&c.q, sg, (j + 1) as f64, &si_list) {
                    host_b.push(p);
                }
            }
            let mut poly: Vec<P2> = c.p[c.p.len().saturating_sub(41)..].to_vec();
            poly.extend_from_slice(bb);
            poly.extend(host_b);
            if poly.len() < 6 {
                return false;
            }
            let (f, l) = (poly[0], poly[poly.len() - 1]);
            if hypot(f[0] - l[0], f[1] - l[1]) > 8.0 {
                return false;
            }
            let mut a2 = 0.0;
            for i in 0..poly.len() {
                let (u, v) = (poly[i], poly[(i + 1) % poly.len()]);
                a2 += u[0] * v[1] - v[0] * u[1];
            }
            let area = a2.abs() / 2.0;
            (30.0..=1200.0).contains(&area)
        };
        if !check(&b, cx.pen) || bean(&b) {
            continue;
        }
        let l = poly_len(&b);
        if used + l > cap_ink || (!c.fillet && l > 35.0) {
            continue;
        }
        let (fillet, at, q) = (c.fillet, c.at, c.q);
        let mut strokes: Vec<Vec<P2>> = Vec::new();
        for pc in cx.pen.put(&b, ch_a, &hand, &mut r_g, PutOpt { cross: true, keep_hand: true, ..Default::default() }, cx.chi) {
            strokes.push(pc.pts);
        }
        if strokes.is_empty() {
            continue;
        }
        used += l;
        for p in &b {
            cx.pen.erased.mark(p[0], p[1], 1, 0.0, 1.2);
        }
        if echo_n < 2 && r_e6.next() < 0.3 {
            let want = (2 - echo_n).min(1);
            let side = if r_e6.next() < 0.5 { 1.0 } else { -1.0 };
            let n_p = [-tp[1] * side, tp[0] * side];
            let mut lens = vec![l];
            let (mut d, mut prev_gap) = (0.0, 0.0);
            for j in 0..want {
                let mut gap;
                loop {
                    gap = 0.9 + 1.3 * r_e6.next();
                    if !(prev_gap != 0.0 && (gap - prev_gap).abs() / prev_gap < 0.35) {
                        break;
                    }
                }
                prev_gap = gap;
                d += gap;
                let sgn = if r_e6.next() < 0.5 { -1.0 } else { 1.0 };
                let mm = js::max(3.0, dist + sgn * (5.0 + 10.0 * r_e6.next()) * (j + 1) as f64 * 0.7);
                let Some((rrp, rrt)) = along(&q, sg, mm, &si_list) else { continue };
                let pj = [p0[0] + n_p[0] * d, p0[1] + n_p[1] * d];
                let qj = [rrp[0] + n_p[0] * d * 0.3, rrp[1] + n_p[1] * d * 0.3];
                let bj = hermite(pj, tp, qj, rrt, k * (0.9 + 0.2 * r_e6.next()));
                let lj = poly_len(&bj);
                if lens.iter().any(|&x| (x - lj).abs() / js::max(x, lj) < 0.15) || !check(&bj, cx.pen) || used + lj > cap_ink {
                    continue;
                }
                let pcs = cx.pen.put(&bj, ch_a, &hand, &mut r_e6, PutOpt { cross: true, keep_hand: true, ..Default::default() }, cx.chi);
                if pcs.is_empty() {
                    continue;
                }
                for pc in pcs {
                    strokes.push(pc.pts);
                }
                lens.push(lj);
                used += lj;
                echo_n += 1;
                for p in &bj {
                    cx.pen.erased.mark(p[0], p[1], 1, 0.0, 1.2);
                }
            }
        }
        made.push((fillet, at));
        // emit('bridge', strokes, { ch: chA })
        for st in &strokes {
            let ll = poly_len(st);
            let qq = st[st.len() / 2];
            *cx.ink_all += ll;
            if cx.chi.at(qq[0], qq[1]) > 0.5 {
                *cx.ink_chaos += ll;
            }
        }
        cx.out.push(Line { kind: "bridge", ch: ch_a, strokes });
        let _ = ch_b;
    }
}
