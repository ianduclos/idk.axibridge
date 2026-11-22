//! `Territory.prototype.meander` (engine.js): the channels' present bundles drawn in the hand,
//! accents, the second register (search), bridges, and the history (traces, oxbows, abandoned
//! reaches). The metrics engine.js computes alongside (`meanderRecipe`, the tangle metric, the
//! accent spreads) never feed back into the drawing and use no randomness, so they are left out.

use std::cell::RefCell;
use std::collections::{BTreeMap, HashMap, HashSet};
use std::rc::Rc;

use super::base::*;
use super::bundle::{bundle_geom, hook_from, Chi, Geo, Junc, Tg, Zone};
use super::channels::{activity_field, migrate, seed_channels, trim_run, trim_to_sheet, uncoil, work_map, Chan, Snap};
use super::Prm;
use crate::jsmath as js;

/// One emitted group of strokes (`out` entries: kind, channel).
pub struct Line {
    pub kind: &'static str,
    pub ch: i64,
    pub strokes: Vec<Vec<P2>>,
}

pub struct Piece {
    pub pts: Vec<P2>,
    pub end_t: bool,
}

#[derive(Default, Clone, Copy)]
pub struct PutOpt {
    pub cross: bool,
    pub erase: bool,
    pub keep_hand: bool,
}

/// The ink sheets and the stroke maker (`put`), with the lineage the sheet's `related` reads.
pub struct Pen {
    pub sheet: Sheet,
    pub erased: Sheet,
    pub lin: Rc<RefCell<HashMap<i32, i64>>>,
    pub rel: Rc<HashSet<(i64, i64)>>,
    sid: i32,
    pub calm: Hand,
}

impl Pen {
    fn new_id(&mut self, ch: i64) -> i32 {
        self.sid += 1;
        self.lin.borrow_mut().insert(self.sid, ch);
        self.sid
    }

    pub fn lin_of(&self, o: i32) -> Option<i64> {
        self.lin.borrow().get(&o).copied()
    }

    fn calmed(&self, p: &[P2], hand: &Hand, chi: &Chi) -> Hand {
        let (mut m, mut k) = (0.0, 0.0);
        let mut i = 0;
        while i < p.len() {
            m += chi.at(p[i][0], p[i][1]);
            k += 1.0;
            i += 4;
        }
        let m = if k > 0.0 { m / k } else { 0.0 };
        let c = &self.calm;
        Hand { a: c.a + (hand.a - c.a) * m, lift: c.lift + (hand.lift - c.lift) * m, tremor: c.tremor + (hand.tremor - c.tremor) * m, ..*hand }
    }

    /// `put(P, ch, hand, rng, o)`: a hand-made stroke cut where it meets unrelated ink.
    pub fn put(&mut self, p: &[P2], ch: i64, hand: &Hand, rng: &mut Rng, o: PutOpt, chi: &Chi) -> Vec<Piece> {
        let id = self.new_id(ch);
        let hand = if !o.keep_hand { self.calmed(p, hand, chi) } else { *hand };
        let mut pieces = Vec::new();
        for q in hand_line(p, &hand, rng) {
            let mut cur: Vec<P2> = Vec::new();
            let mut s = 0.0;
            for i in 0..q.len() {
                let pt = q[i];
                if i > 0 {
                    s += hypot(pt[0] - q[i - 1][0], pt[1] - q[i - 1][1]);
                }
                let mut h = if o.cross {
                    if pt[0] < MARGIN || pt[0] > W - MARGIN || pt[1] < MARGIN || pt[1] > H - MARGIN {
                        Hit::Edge
                    } else {
                        Hit::No
                    }
                } else {
                    self.sheet.hit(pt[0], pt[1], id, s, false)
                };
                if h == Hit::SelfInk {
                    h = Hit::No;
                }
                let mut erased = false;
                if h == Hit::No && o.erase && self.erased.owner[cell_of(pt[0], pt[1])] != 0 {
                    erased = true;
                }
                if h != Hit::No || erased {
                    if cur.len() > 1 {
                        pieces.push(Piece { pts: std::mem::take(&mut cur), end_t: h != Hit::Edge });
                    }
                    cur.clear();
                    continue;
                }
                cur.push(pt);
                self.sheet.mark(pt[0], pt[1], id, s, 0.4);
            }
            if cur.len() > 1 {
                pieces.push(Piece { pts: cur, end_t: false });
            }
        }
        pieces.into_iter().filter(|pc| poly_len(&pc.pts) > 3.0).collect()
    }
}

/// The meander drawing: what `T.lines` holds after `T.meander(cores)` (before the density pass).
pub struct Meander {
    pub out: Vec<Line>,
    pub chans: Vec<Chan>,
    pub snaps: Vec<Snap>,
    pub geo: BTreeMap<usize, Geo>,
    pub geo_order: Vec<usize>,
    pub chi: Chi,
    pub junc: Option<Junc>,
    pub ar: Box<dyn Fn(f64, f64) -> f64>,
    #[allow(dead_code)]
    pub pen: Pen,
}

#[allow(clippy::cognitive_complexity, unused_assignments)]
pub fn meander(t: &Territory, prm: &Prm) -> Meander {
    let seed = t.seed;
    let a0 = activity_field(seed, prm.activity);
    let mut r_m = rng_for(seed, &[6161]);
    let mut r_b = rng_for(seed, &[6162]);
    let mut r_h = rng_for(seed, &[6163]);
    let mut r_e = rng_for(seed, &[6164]);
    let mut chans = seed_channels(t, prm, &mut r_m);
    let sim = migrate(&mut chans, &a0, prm, &mut r_m);
    let steps = sim.steps;
    let snaps = sim.snaps;
    let mut events = sim.events;
    let hetero = clamp(prm.hetero, 0.0, 1.0);
    let live: Vec<usize> = (0..chans.len()).filter(|&i| !chans[i].abandoned).collect();
    for &i in &live {
        chans[i].t_draw = steps;
    }
    if hetero > 0.0 && live.len() > 1 {
        let mut order: Vec<(usize, f64)> = live.iter().map(|&i| (i, r_e.next())).collect();
        order.sort_by(|a, b| {
            let d = a.1 - b.1;
            let d = if d == 0.0 || d.is_nan() { chans[a.0].id as f64 - chans[b.0].id as f64 } else { d };
            d.partial_cmp(&0.0).unwrap()
        });
        let m = order.len();
        for (i, &(ci, u0)) in order.iter().enumerate() {
            let u = if i == 0 { 0.0 } else if i == m - 1 { 1.0 } else { u0 };
            chans[ci].t_draw = js::round(steps as f64 * (1.0 - 0.55 * hetero * u)) as i64;
        }
    }
    let snap_at = |id: usize, t: i64| -> Option<&Snap> {
        let mut best: Option<&Snap> = None;
        for s in &snaps {
            if s.ch == id && s.t <= t && best.is_none_or(|b| s.t > b.t) {
                best = Some(s);
            }
        }
        best
    };
    let m_trim = 10.0;
    for ci in 0..chans.len() {
        if chans[ci].abandoned {
            let par = chans[ci].parent as usize;
            chans[ci].drawn = chans[par].t_draw >= chans[ci].born;
            chans[ci].present = Some(chans[ci].pts.clone());
            chans[ci].present_speed = Vec::new();
            continue;
        }
        let s = snap_at(chans[ci].id, chans[ci].t_draw);
        chans[ci].drawn = s.is_some();
        if let Some(s) = s {
            let (i0, i1) = trim_run(&s.pts, m_trim);
            let slice = if i1 < i0 { Vec::new() } else { s.pts[i0 as usize..=i1 as usize].to_vec() };
            let present = uncoil(&slice, 60.0 + 90.0 * r_e.next());
            let i0 = i0.max(0) as usize;
            let end = (i0 + present.len()).min(s.speed.len());
            chans[ci].present_speed = s.speed[i0.min(end)..end].to_vec();
            if present.len() < 10 {
                chans[ci].drawn = false;
            }
            chans[ci].present = Some(present);
        }
    }
    let wk = work_map(&snaps);
    let mu = clamp(prm.work, 0.0, 1.0);
    let a0 = Rc::new(a0);
    let wk = Rc::new(wk);
    let ar: Rc<dyn Fn(f64, f64) -> f64> = {
        let (a0, wk) = (a0.clone(), wk.clone());
        Rc::new(move |x, y| {
            let w = wk.at(x, y);
            (1.0 - mu) * a0.at(x, y) + mu * w * w
        })
    };
    let (loose, firm) = make_hands(seed, 1.0, 1.0, 1.0, 1.0);
    let strand_hand = Hand { a: loose.a * 0.3, lift: 0.0, over: 0.0, ..loose };
    let edge_hand = Hand { lift: 0.0, ..firm };

    // ---- the ink sheet with lineage
    let lin: Rc<RefCell<HashMap<i32, i64>>> = Rc::new(RefCell::new(HashMap::new()));
    let mut rel: HashSet<(i64, i64)> = HashSet::new();
    for &(a, b) in &sim.pairs {
        rel.insert((a, b));
        rel.insert((b, a));
    }
    for c in &chans {
        if c.parent >= 0 {
            rel.insert((c.id as i64, c.parent));
            rel.insert((c.parent, c.id as i64));
        }
    }
    let rel = Rc::new(rel);
    let mut sheet = Sheet::new();
    {
        let (lin, rel) = (lin.clone(), rel.clone());
        sheet.related = Some(Rc::new(move |a, b| {
            let l = lin.borrow();
            match (l.get(&a), l.get(&b)) {
                (Some(&x), Some(&y)) => x == y || rel.contains(&(x, y)),
                _ => false,
            }
        }));
    }
    let calm = Hand { a: firm.a * 0.4, over: 0.5, lift: 0.05, tremor: 0.01, ..firm };
    let mut pen = Pen { sheet, erased: Sheet::new(), lin: lin.clone(), rel: rel.clone(), sid: 10, calm };
    let mut out: Vec<Line> = Vec::new();
    let mut hooks_at: Vec<P2> = Vec::new();
    let (mut ink_all, mut ink_chaos) = (0.0f64, 0.0f64);

    // ---- M2: present bundles
    {
        let mut ms: Vec<(usize, f64)> = chans
            .iter()
            .filter(|c| !c.trunk && !c.abandoned && c.drawn && c.present.as_ref().is_some_and(|p| p.len() > 10))
            .map(|c| {
                let p = c.present.as_ref().unwrap();
                let mut s = 0.0;
                for q in p {
                    s += ar(q[0], q[1]);
                }
                (c.id, s / p.len() as f64)
            })
            .collect();
        ms.sort_by(|x, y| {
            let d = y.1 - x.1;
            let d = if d == 0.0 || d.is_nan() { x.0 as f64 - y.0 as f64 } else { d };
            d.partial_cmp(&0.0).unwrap()
        });
        for (i, &(id, _)) in ms.iter().enumerate() {
            chans[id].s0 = Some(if i < 2 { 4.0 } else { 1.4 });
        }
        if let Some(tp0) = chans[0].present.clone() {
            let h = point_hash(&tp0, 6.0, |q| (q[0], q[1]));
            for &(id, _) in &ms {
                if chans[id].s0 != Some(4.0) {
                    continue;
                }
                let meets = chans[id].present.as_ref().unwrap().iter().any(|p| {
                    let gx = (p[0] / 6.0).floor();
                    let gy = (p[1] / 6.0).floor();
                    for u in -1..=1 {
                        for v in -1..=1 {
                            if let Some(b) = h.get(&hkey(gx + u as f64, gy + v as f64)) {
                                for q in b {
                                    if hypot(q[0] - p[0], q[1] - p[1]) < 6.0 {
                                        return true;
                                    }
                                }
                            }
                        }
                    }
                    false
                });
                if !meets {
                    chans[id].s0 = Some(1.4);
                }
            }
        }
    }
    let refuse: Vec<_> = events.iter().filter(|e| e.kind == "refuse").cloned().collect();
    let bundles = |presents: &dyn Fn(&Chan) -> Vec<P2>, chi_f: Option<&Chi>, junc: Option<&Junc>, r_b: &mut Rng, chans: &Vec<Chan>| -> (BTreeMap<usize, Geo>, Vec<usize>, Vec<Zone>) {
        let mut r_t = rng_for(seed, &[6165]);
        let on = r_t.next() >= 0.2;
        let mut tg = Tg { junc, rng: r_t, on, left: 1, refuse: refuse.clone() };
        let mut geo = BTreeMap::new();
        let mut order = Vec::new();
        let mut zones = Vec::new();
        for c in chans {
            if !c.drawn || c.abandoned || c.present.as_ref().is_none_or(|p| p.len() < 10) {
                continue;
            }
            let pres = presents(c);
            if let Some(g) = bundle_geom(c, &pres, &c.present_speed, &*ar, prm, r_b, &loose, &mut tg, chi_f) {
                zones.extend(g.zones.iter().cloned());
                order.push(c.id);
                geo.insert(c.id, g);
            }
        }
        (geo, order, zones)
    };
    let (geo1, _order1, zones1) = bundles(&|c: &Chan| c.present.clone().unwrap(), None, None, &mut r_b, &chans);
    // ---- the chaos field χ (round 3): on the tangle zones, else the busiest ground
    let chaos_d = clamp(prm.chaos, 0.0, 1.0);
    let mut chi = Chi::default();
    {
        let mut r_x = rng_for(seed, &[6168]);
        if chaos_d > 0.0 {
            let n_c: usize = if chaos_d > 0.6 { 2 } else { 1 };
            if let Some(xp) = chans[0].cross_at {
                chi.c.push((xp[0], xp[1], 20.0 + 15.0 * r_x.next()));
            }
            let mut zs = zones1.clone();
            zs.sort_by(|p, q| q.depth.partial_cmp(&p.depth).unwrap());
            let take = n_c.saturating_sub(chi.c.len());
            for z in zs.iter().take(take) {
                let g = &geo1[&z.ch];
                let q = g.c[js::round((z.i0 + z.i1) as f64 / 2.0) as usize];
                chi.c.push((q[0], q[1], 20.0 + 15.0 * r_x.next()));
            }
            if chi.c.is_empty() {
                let mut best: Option<(f64, f64, f64)> = None;
                let mut y = 25.0;
                while y < H - 25.0 {
                    let mut x = 25.0;
                    while x < W - 25.0 {
                        let a = ar(x, y);
                        if best.is_none_or(|b| a > b.2) {
                            best = Some((x, y, a));
                        }
                        x += 5.0;
                    }
                    y += 5.0;
                }
                if let Some(b) = best {
                    chi.c.push((b.0, b.1, 20.0 + 15.0 * r_x.next()));
                }
            }
        }
    }
    drop(geo1);
    let mut r_b = rng_for(seed, &[6162]);
    let mut jp: Vec<[f64; 3]> = Vec::new();
    for c in &chans {
        if c.drawn && !c.abandoned {
            if let Some(p) = &c.present {
                let mut i = 0;
                while i < p.len() {
                    jp.push([p[i][0], p[i][1], c.id as f64]);
                    i += 2;
                }
            }
        }
    }
    let junc = Junc::new(&jp);
    let smoothed = |c: &Chan| -> Vec<P2> {
        let p = resample(c.present.as_ref().unwrap(), 2.0);
        let ps = smooth_pts(&p, 6);
        p.iter()
            .enumerate()
            .map(|(i, q)| {
                let w = if junc.at(q[0], q[1], c.id, 12.0) { 1.0 } else { chi.at(q[0], q[1]) };
                [ps[i][0] + (q[0] - ps[i][0]) * w, ps[i][1] + (q[1] - ps[i][1]) * w]
            })
            .collect()
    };
    let (geo, geo_order, tangle_zones) = bundles(&smoothed, Some(&chi), Some(&junc), &mut r_b, &chans);
    // (the white channel needs prm.white > 0: the bench never sets it)
    let mut by_trunk_first: Vec<usize> = geo.keys().copied().collect();
    by_trunk_first.sort_unstable();
    macro_rules! emit {
        ($kind:expr, $strokes:expr, $ch:expr) => {{
            let strokes: Vec<Vec<P2>> = $strokes;
            if !strokes.is_empty() {
                for st in &strokes {
                    let l = poly_len(st);
                    let q = st[st.len() / 2];
                    ink_all += l;
                    if chi.at(q[0], q[1]) > 0.5 {
                        ink_chaos += l;
                    }
                }
                out.push(Line { kind: $kind, ch: $ch, strokes });
            }
        }};
    }
    // addHook(pc, toward, rng, ch)
    let add_hook = |pc: &[P2], toward: P2, rng: &mut Rng, ch: i64, hooks_at: &mut Vec<P2>| -> Option<Vec<P2>> {
        let e = pc[pc.len() - 1];
        let at_j = junc.at(e[0], e[1], ch as usize, 8.0);
        let lim = if !at_j { 45.0 } else { 25.0 };
        if hooks_at.iter().any(|h| hypot(h[0] - e[0], h[1] - e[1]) < lim) {
            return None;
        }
        let curl = if at_j { 0.35 } else { 0.2 + 0.25 * rng.next() };
        let hk = hook_from(pc, toward, rng, curl);
        if hk.is_some() {
            hooks_at.push(e);
        }
        hk
    };
    for &id in &by_trunk_first {
        let g = &geo[&id];
        for (i, p) in g.c.iter().enumerate() {
            if i % 2 == 0 {
                pen.erased.mark(p[0], p[1], 1, 0.0, g.s[i] / 2.0 + 1.0);
            }
        }
        let mut strokes = Vec::new();
        for st in &g.strands {
            let mid = st.pts[st.pts.len() / 2];
            let cross = st.zoned || ar(mid[0], mid[1]) > 0.72;
            let hand = if st.k == 0 {
                if r_b.next() < 0.5 {
                    Hand { over: 0.0, ..edge_hand }
                } else {
                    edge_hand
                }
            } else {
                strand_hand
            };
            let pieces = pen.put(&st.pts, id as i64, &hand, &mut r_b, PutOpt { cross, ..Default::default() }, &chi);
            for pc in &pieces {
                strokes.push(pc.pts.clone());
                if pc.end_t && st.k == 0 && poly_len(&pc.pts) > 15.0 {
                    let last = pc.pts[pc.pts.len() - 1];
                    if r_b.next() < 0.75 || junc.at(last[0], last[1], id, 8.0) {
                        let q = st.i1.min(st.i0 + pc.pts.len());
                        if let Some(hk) = add_hook(&pc.pts, [-g.nx[q] * st.side, -g.ny[q] * st.side], &mut r_b, id as i64, &mut hooks_at) {
                            strokes.push(hk);
                        }
                    }
                }
            }
            if st.k == 0 && st.i1 + 40 >= g.c.len() && !pieces.is_empty() && r_b.next() < 0.3 {
                let last = &pieces[pieces.len() - 1];
                let q = g.c.len() - 1;
                let sg = if r_b.next() < 0.5 { 1.0 } else { -1.0 };
                if let Some(hk) = add_hook(&last.pts, [g.nx[q] * sg, g.ny[q] * sg], &mut r_b, id as i64, &mut hooks_at) {
                    strokes.push(hk);
                }
            }
        }
        emit!("strand", strokes, id as i64);
    }

    // ---- accents (round 3): stated arcs beside a sharp bend near the chaos
    if prm.accents > 0.0 && !chi.c.is_empty() {
        let mut r_a = rng_for(seed, &[6169]);
        let n_a = 2.min(js::round(3.0 * clamp(prm.accents, 0.0, 1.0)) as usize);
        struct Site {
            id: usize,
            i: usize,
            i0: usize,
            i1: usize,
            a: f64,
            far: bool,
            sg: f64,
            c: i64,
        }
        let mut sites: Vec<Site> = Vec::new();
        for &id in &geo_order {
            let g = &geo[&id];
            let n = g.c.len();
            let mut kp = vec![0.0; n];
            for i in 6..n.saturating_sub(6) {
                kp[i] = wrap(g.th[i + 6] - g.th[i - 6]) / 6.0;
            }
            for i in 20..n.saturating_sub(20) {
                let a = kp[i].abs();
                if a < 1.0 / 14.0 || a < kp[i - 1].abs() || a < kp[i + 1].abs() {
                    continue;
                }
                let (mut i0, mut i1) = (i, i);
                while i0 > 1 && kp[i0 - 1].abs() > a * 0.4 {
                    i0 -= 1;
                }
                while i1 < n - 2 && kp[i1 + 1].abs() > a * 0.4 {
                    i1 += 1;
                }
                let turn = wrap(g.th[i1] - g.th[i0]).abs() * 180.0 / PI;
                if turn < 55.0
                    || turn > 150.0
                    || junc.at(g.c[i][0], g.c[i][1], id, 5.0)
                    || g.s[i0.saturating_sub(20)..(i1 + 21).min(n)].iter().any(|&v| v >= 1.6)
                    || tangle_zones.iter().any(|z| z.ch == id && i as i64 >= z.i0 as i64 - 10 && i <= z.i1 + 10)
                {
                    continue;
                }
                let p = g.c[i];
                let ds: Vec<f64> = chi.c.iter().map(|c| hypot(p[0] - c.0, p[1] - c.1)).collect();
                let mut dc = f64::INFINITY;
                for &d in &ds {
                    dc = js::min(dc, d);
                }
                let c = ds.iter().position(|&d| d == dc).map_or(-1, |x| x as i64);
                sites.push(Site { id, i, i0, i1, a, far: dc > 60.0, sg: js::sign(kp[i]), c });
            }
        }
        sites.sort_by(|x, y| {
            let mut d = y.a - x.a;
            if d == 0.0 || d.is_nan() {
                d = x.id as f64 - y.id as f64;
            }
            if d == 0.0 {
                d = x.i as f64 - y.i as f64;
            }
            d.partial_cmp(&0.0).unwrap()
        });
        let mut by_c: HashSet<i64> = HashSet::new();
        let mut accents_at: Vec<P2> = Vec::new();
        for pass in [0, 1] {
            for st in &sites {
                if accents_at.len() >= n_a {
                    break;
                }
                if st.far {
                    continue;
                }
                if pass == 0 && by_c.contains(&st.c) {
                    continue;
                }
                let g = &geo[&st.id];
                let p = g.c[st.i];
                if accents_at.iter().any(|q| hypot(q[0] - p[0], q[1] - p[1]) < 30.0) {
                    continue;
                }
                let cnt = 3 + (2.0 * r_a.next()).floor() as usize;
                let set = [0.6, 0.9, 1.5];
                let mut gaps: Vec<f64> = Vec::new();
                for t in 0..20 {
                    let mut pool = set.to_vec();
                    v8_sort(&mut pool, |_, _| r_a.next() - 0.5);
                    gaps = Vec::new();
                    for j in 0..cnt - 1 {
                        gaps.push(if j < 3 { pool[j] } else { set[(r_a.next() * 3.0).floor() as usize] });
                    }
                    let m = gaps.iter().sum::<f64>() / gaps.len() as f64;
                    let cv = (gaps.iter().fold(0.0, |x, y| x + (y - m) * (y - m)) / gaps.len() as f64).sqrt() / m;
                    let up = gaps.iter().enumerate().all(|(j, &x)| j == 0 || x >= gaps[j - 1]);
                    let down = gaps.iter().enumerate().all(|(j, &x)| j == 0 || x <= gaps[j - 1]);
                    let mono = up || down;
                    if cv >= 0.3 && (!mono || gaps.len() < 3) {
                        break;
                    }
                    if t == 19 {
                        gaps = gaps.iter().enumerate().map(|(j, _)| if j % 2 == 1 { 1.5 } else { 0.6 }).collect();
                    }
                }
                let lean = 0.1 + 0.1 * r_a.next();
                let half = js::min(14.0, (st.i1 - st.i0) as f64 / 2.0);
                let mid = (st.i0 + st.i1) as f64 / 2.0;
                let dir = if st.id == 0 || r_a.next() < 0.5 { 1.0 } else { -1.0 };
                let nxf = |i: usize| -st.sg * g.nx[i];
                let nyf = |i: usize| -st.sg * g.ny[i];
                let mut arcs: Vec<Vec<P2>> = Vec::new();
                let mut d = g.s[st.i] / 2.0 + 0.8;
                let (mut cover, mut samp) = (0.0, 0.0);
                for j in 0..cnt {
                    if j > 0 {
                        d += gaps[j - 1];
                    }
                    let h = half * (0.9 + 0.25 * j as f64) + 4.0;
                    let c0 = mid + dir * j as f64 * js::max(3.0, lean * h * 2.0);
                    let a0 = js::max(1.0, js::round(c0 - h));
                    let a1 = js::min(g.c.len() as f64 - 2.0, js::round(c0 + h));
                    let mut pp = Vec::new();
                    let mut i = a0;
                    while i <= a1 {
                        let iu = i as usize;
                        let taper = js::min(js::min(1.0, (i - a0) / 8.0), (a1 - i) / 8.0);
                        pp.push([g.c[iu][0] + nxf(iu) * d * (0.7 + 0.3 * taper), g.c[iu][1] + nyf(iu) * d * (0.7 + 0.3 * taper)]);
                        i += 1.0;
                    }
                    if j == cnt - 1 {
                        let mut q = 0;
                        while q < pp.len() {
                            samp += 1.0;
                            let o = pen.sheet.owner[cell_of(pp[q][0], pp[q][1])];
                            if o != 0 && pen.lin_of(o) != Some(st.id as i64) {
                                cover += 1.0;
                            }
                            q += 3;
                        }
                    }
                    arcs.push(pp);
                }
                if samp > 0.0 && cover / samp > 0.3 {
                    continue;
                }
                let last = arcs.pop().unwrap();
                let cut = (last.len() as f64 * (0.3 + 0.4 * r_a.next())).floor() as usize;
                let gap_n = js::round((1.0 + r_a.next()) * 2.0) as usize;
                arcs.push(last[..cut.min(last.len())].to_vec());
                arcs.push(last[(cut + gap_n).min(last.len())..].to_vec());
                let hand = Hand { a: firm.a * 0.3, tremor: 0.0, over: 0.0, lift: 0.0, ..firm };
                let mut strokes = Vec::new();
                for pp in &arcs {
                    if pp.len() > 4 {
                        for pc in pen.put(pp, st.id as i64, &hand, &mut r_a, PutOpt { cross: true, keep_hand: true, ..Default::default() }, &chi) {
                            strokes.push(pc.pts);
                        }
                    }
                }
                accents_at.push(p);
                by_c.insert(st.c);
                emit!("accent", strokes, st.id as i64);
            }
        }
    }

    // ---- the second register: busy single-line reaches restated
    let mut search_spots: Vec<P2> = Vec::new();
    if prm.search > 0.0 {
        struct Cand {
            id: usize,
            i: usize,
            band: bool,
            a: f64,
        }
        let mut cand: Vec<Cand> = Vec::new();
        let in_zone = |id: usize, i: usize| tangle_zones.iter().any(|z| z.ch == id && i as i64 >= z.i0 as i64 - 20 && i <= z.i1 + 20);
        for &id in &geo_order {
            let g = &geo[&id];
            let mut i = 30;
            while i + 30 < g.c.len() {
                let p = g.c[i];
                if g.s[i] < 3.0 && ar(p[0], p[1]) > 0.5 && !in_zone(id, i) && chi.at(p[0], p[1]) > 0.3 {
                    let a = ar(p[0], p[1]) + 0.3 * r_e.next();
                    cand.push(Cand { id, i, band: g.s[i] >= 1.6, a });
                }
                i += 20;
            }
        }
        cand.sort_by(|x, y| {
            let mut d = y.a - x.a;
            if d == 0.0 || d.is_nan() {
                d = x.id as f64 - y.id as f64;
            }
            if d == 0.0 {
                d = x.i as f64 - y.i as f64;
            }
            d.partial_cmp(&0.0).unwrap()
        });
        let want = js::round((1.0 + if r_e.next() < 0.5 { 1.0 } else { 0.0 }) * js::min(1.0, prm.search)) as usize;
        let mut on_band = 0;
        for c in &cand {
            if search_spots.len() >= want {
                break;
            }
            if ink_chaos > (0.10 + 0.15 * chaos_d) * ink_all {
                break;
            }
            if c.band && on_band >= 1 {
                continue;
            }
            let g = &geo[&c.id];
            let p = g.c[c.i];
            if search_spots.iter().any(|q| hypot(q[0] - p[0], q[1] - p[1]) < 35.0) {
                continue;
            }
            search_spots.push(p);
            if c.band {
                on_band += 1;
            }
            let l1 = js::log(1.0 - r_e.next());
            let gauss = (-2.0 * l1).sqrt() * js::cos(2.0 * PI * r_e.next());
            let half_mm = clamp(8.0 * js::exp(0.6 * gauss), 6.0, 25.0);
            let half = js::round(half_mm * 2.0);
            let passes = js::min(4.0, 2.0 + (5.0 * r_e.next() * half_mm / 40.0).floor()) as usize;
            let mut strokes = Vec::new();
            for _ in 0..passes {
                let nz = Noise1::new(&mut r_e);
                let ph = r_e.next() * 100.0;
                let amp = 0.6 + 1.4 * r_e.next();
                let bias = (r_e.next() - 0.5) * 1.6;
                let last = g.c.len() as f64 - 1.0;
                let i0 = clamp(c.i as f64 - half + js::round((r_e.next() - 0.5) * 20.0), 0.0, last) as usize;
                let i1 = clamp(c.i as f64 + half + js::round((r_e.next() - 0.5) * 20.0), 0.0, last) as usize;
                let mut pp = Vec::new();
                for q in i0..=i1 {
                    let d = bias + amp * nz.at(ph + q as f64 * 0.5 / 15.0);
                    pp.push([g.c[q][0] + g.nx[q] * d, g.c[q][1] + g.ny[q] * d]);
                }
                let hand = Hand { lift: 0.4, ..loose };
                for pc in pen.put(&pp, c.id as i64, &hand, &mut r_e, PutOpt { cross: true, ..Default::default() }, &chi) {
                    strokes.push(pc.pts);
                }
            }
            emit!("search", strokes, c.id as i64);
        }
    }

    // ---- bridges (round 3)
    if prm.bridges > 0.0 {
        super::bridges::bridges(
            &mut super::bridges::BridgeCx {
                seed,
                prm,
                pen: &mut pen,
                out: &mut out,
                chi: &chi,
                ar: &*ar,
                firm: &firm,
                hooks_at: &hooks_at,
                search_spots: &search_spots,
                ink_all: &mut ink_all,
                ink_chaos: &mut ink_chaos,
            },
        );
    }

    // ---- M3: history (event-dated, concave side)
    struct Kept {
        ch: usize,
        t: i64,
        runs: Vec<Vec<P2>>,
    }
    let mut kept: Vec<Kept> = Vec::new();
    for &id in &geo_order {
        let g = &geo[&id];
        let c = &chans[id];
        let ev_t: Vec<i64> = events.iter().filter(|e| e.ch == id as i64 || e.other == Some(id as i64)).map(|e| e.t).collect();
        let mut prev_infl = -1i64;
        let mut cands: Vec<&Snap> = Vec::new();
        for s in &snaps {
            if s.ch != id {
                continue;
            }
            let flip = prev_infl >= 0 && s.infl != prev_infl;
            prev_infl = s.infl;
            if s.t < c.t_draw - 8 && (flip || ev_t.iter().any(|&t| (t - s.t).abs() <= 16)) {
                cands.push(s);
            }
        }
        cands.sort_by(|a, b| b.t.cmp(&a.t));
        let mut c_hash: HashMap<i64, Vec<usize>> = HashMap::new();
        for (i, p) in g.c.iter().enumerate() {
            if i % 2 == 1 {
                continue;
            }
            c_hash.entry(hkey((p[0] / 8.0).floor(), (p[1] / 8.0).floor())).or_default().push(i);
        }
        let mut kept_pts: Vec<P2> = Vec::new();
        for s in cands {
            let mid = s.pts[s.pts.len() / 2];
            let am = ar(mid[0], mid[1]);
            if r_h.next() > prm.history * 1.4 * (am * am) {
                continue;
            }
            let thr = 0.6 + 3.4 * r_h.next();
            let pp = resample(&s.pts, 1.0);
            let kh = point_hash(&kept_pts, 4.0, |q| (q[0], q[1]));
            let keep: Vec<bool> = pp
                .iter()
                .map(|p| {
                    let gx = (p[0] / 8.0).floor();
                    let gy = (p[1] / 8.0).floor();
                    let (mut bi, mut bd) = (-1i64, 24.0);
                    for u in -3..=3 {
                        for v in -3..=3 {
                            if let Some(b) = c_hash.get(&hkey(gx + u as f64, gy + v as f64)) {
                                for &i in b {
                                    let d = hypot(g.c[i][0] - p[0], g.c[i][1] - p[1]);
                                    if d < bd {
                                        bd = d;
                                        bi = i as i64;
                                    }
                                }
                            }
                        }
                    }
                    if bi < 0 {
                        return false;
                    }
                    let bi = bi as usize;
                    if g.b[bi].abs() < 0.2 || g.s[bi] < 1.6 || bd < thr {
                        return false;
                    }
                    if ((p[0] - g.c[bi][0]) * g.nx[bi] + (p[1] - g.c[bi][1]) * g.ny[bi]) * g.b[bi] <= 0.0 {
                        return false;
                    }
                    let hx = (p[0] / 4.0).floor();
                    let hy = (p[1] / 4.0).floor();
                    for u in -1..=1 {
                        for v in -1..=1 {
                            if let Some(b) = kh.get(&hkey(hx + u as f64, hy + v as f64)) {
                                for q in b {
                                    if hypot(q[0] - p[0], q[1] - p[1]) < thr {
                                        return false;
                                    }
                                }
                            }
                        }
                    }
                    true
                })
                .collect();
            let mut runs: Vec<Vec<P2>> = Vec::new();
            let mut i = 0;
            while i < pp.len() {
                if !keep[i] {
                    i += 1;
                    continue;
                }
                let mut j = i;
                while j + 1 < pp.len() && keep[j + 1] {
                    j += 1;
                }
                let mut a0 = i;
                while j as i64 - a0 as i64 >= 15 {
                    let l = (j - a0).min(15 + (45.0 * r_h.next()).floor() as usize);
                    runs.push(pp[a0..(a0 + l + 1).min(pp.len())].to_vec());
                    a0 += l + 2 + (6.0 * r_h.next()).floor() as usize;
                }
                i = j + 1;
            }
            if !runs.is_empty() {
                for r in &runs {
                    kept_pts.extend_from_slice(r);
                }
                kept.push(Kept { ch: id, t: s.t, runs });
                if kept.iter().filter(|k| k.ch == id).count() >= 4 {
                    break;
                }
            }
        }
    }
    // tree-ring guard: >= 4 evenly spaced traces along a concave normal: drop the middle one
    let ring_test = |kept: &Vec<Kept>| -> Option<usize> {
        let mut tp: Vec<[f64; 3]> = Vec::new();
        for (ki, k) in kept.iter().enumerate() {
            for r in &k.runs {
                for p in r {
                    tp.push([p[0], p[1], ki as f64]);
                }
            }
        }
        let h = point_hash(&tp, 2.0, |q| (q[0], q[1]));
        for &id in &geo_order {
            let g = &geo[&id];
            let mut i = 30;
            while i + 30 < g.c.len() {
                if g.b[i].abs() < 0.5 {
                    i += 10;
                    continue;
                }
                let sg = js::sign(g.b[i]);
                let mut hits: Vec<(f64, usize)> = Vec::new();
                let mut d = 0.5;
                while d <= 20.0 {
                    let x = g.c[i][0] + g.nx[i] * sg * d;
                    let y = g.c[i][1] + g.ny[i] * sg * d;
                    let gx = (x / 2.0).floor();
                    let gy = (y / 2.0).floor();
                    let mut ki: i64 = -1;
                    'look: for u in -1..=1 {
                        for v in -1..=1 {
                            if let Some(b) = h.get(&hkey(gx + u as f64, gy + v as f64)) {
                                for q in b {
                                    if hypot(q[0] - x, q[1] - y) < 0.6 {
                                        ki = q[2] as i64;
                                        break 'look;
                                    }
                                }
                            }
                        }
                    }
                    if ki >= 0 && (hits.is_empty() || d - hits[hits.len() - 1].0 > 0.8) {
                        hits.push((d, ki as usize));
                    }
                    d += 0.5;
                }
                if hits.len() >= 4 {
                    let gaps: Vec<f64> = (1..hits.len()).map(|q| hits[q].0 - hits[q - 1].0).collect();
                    let m = gaps.iter().sum::<f64>() / gaps.len() as f64;
                    let sd = (gaps.iter().fold(0.0, |x, y| x + (y - m) * (y - m)) / gaps.len() as f64).sqrt();
                    let cv = sd / if m == 0.0 { 1.0 } else { m };
                    if cv < 0.35 {
                        return Some(hits[hits.len() / 2].1);
                    }
                }
                i += 10;
            }
        }
        None
    };
    for _ in 0..3 {
        match ring_test(&kept) {
            Some(f) => {
                kept.remove(f);
            }
            None => break,
        }
    }
    // history items newest-first: traces, oxbows, abandoned reaches
    enum Item {
        Trace(usize),
        Oxbow(usize),
        Abandoned(usize),
    }
    let mut items: Vec<(i64, &'static str, Item)> = Vec::new();
    for (ki, k) in kept.iter().enumerate() {
        items.push((k.t, "trace", Item::Trace(ki)));
    }
    for (ei, e) in events.iter().enumerate() {
        if e.kind == "cutoff" && chans[e.ch as usize].t_draw >= e.t && chans[e.ch as usize].drawn {
            items.push((e.t, "oxbow", Item::Oxbow(ei)));
        }
    }
    for c in &chans {
        if c.abandoned && c.drawn {
            items.push((c.born, "abandoned", Item::Abandoned(c.id)));
        }
    }
    v8_sort(&mut items, |a, b| {
        let d = (b.0 - a.0) as f64;
        if d != 0.0 {
            d
        } else if a.1 < b.1 {
            -1.0
        } else {
            1.0
        }
    });
    let mut ox_dirs: Vec<f64> = Vec::new();
    for (it_t, _, it) in &items {
        match it {
            Item::Trace(ki) => {
                let k = &kept[*ki];
                let mut strokes = Vec::new();
                for r in &k.runs {
                    for pc in pen.put(r, k.ch as i64, &loose, &mut r_h, PutOpt { erase: true, ..Default::default() }, &chi) {
                        strokes.push(pc.pts);
                    }
                }
                for r in &k.runs {
                    for p in r {
                        pen.erased.mark(p[0], p[1], 1, 0.0, 1.2);
                    }
                }
                emit!("trace", strokes, k.ch as i64);
            }
            Item::Oxbow(ei) => {
                let e = &events[*ei];
                let mut l = resample(&e.lp, 0.5);
                if l.len() < 30 {
                    continue;
                }
                let c = centroid(&l);
                let at = e.at.unwrap();
                let dir = js::atan2(at[1] - c[1], at[0] - c[0]);
                if ox_dirs.iter().any(|d| wrap(d - dir).abs() < rad(60.0)) {
                    continue;
                }
                ox_dirs.push(dir);
                let a0 = js::round((2.0 + 3.0 * r_h.next()) * 2.0) as usize;
                let a1 = js::round((2.0 + 3.0 * r_h.next()) * 2.0) as usize;
                l = if a0 < l.len().saturating_sub(a1) { l[a0..l.len() - a1].to_vec() } else { Vec::new() };
                if l.len() < 20 {
                    continue;
                }
                {
                    let keep = (l.len() as f64 * (0.55 + 0.25 * r_h.next())).floor() as usize;
                    let k0 = if r_h.next() < 0.5 { 0 } else { l.len() - keep };
                    l = l[k0..(k0 + keep).min(l.len())].to_vec();
                }
                let mut strokes: Vec<Vec<P2>> = Vec::new();
                for pc in pen.put(&l, e.ch, &loose, &mut r_h, PutOpt { erase: true, ..Default::default() }, &chi) {
                    strokes.push(pc.pts);
                }
                let to_c = |p: P2| [c[0] - p[0], c[1] - p[1]];
                if !strokes.is_empty() {
                    let f = strokes[0].clone();
                    let la = strokes[strokes.len() - 1].clone();
                    let mut fr = f.clone();
                    fr.reverse();
                    let h1 = hook_from(&fr, to_c(f[0]), &mut r_h, 0.35);
                    let h2 = hook_from(&la, to_c(la[la.len() - 1]), &mut r_h, 0.35);
                    if let Some(h) = h1 {
                        strokes.push(h);
                    }
                    if let Some(h) = h2 {
                        strokes.push(h);
                    }
                }
                if r_h.next() < 0.3 {
                    let n = l.len();
                    let s0 = (n as f64 * 0.15 * r_h.next()).floor() as usize;
                    let s1 = (n - 1).min(s0 + (n as f64 * (0.4 + 0.3 * r_h.next())).floor() as usize);
                    let off = 1.5 + 1.5 * r_h.next();
                    let q = &l[s0..=s1];
                    let seg: Vec<P2> = (0..q.len())
                        .map(|i| {
                            let a = q[i.saturating_sub(2)];
                            let b = q[(i + 2).min(q.len() - 1)];
                            let ll = hypot(b[0] - a[0], b[1] - a[1]);
                            let ll = if ll == 0.0 || ll.is_nan() { 1.0 } else { ll };
                            let v = to_c(q[i]);
                            let sg = js::sign(-(b[1] - a[1]) * v[0] + (b[0] - a[0]) * v[1]);
                            let sg = if sg == 0.0 || sg.is_nan() { 1.0 } else { sg };
                            [q[i][0] - (b[1] - a[1]) / ll * off * sg, q[i][1] + (b[0] - a[0]) / ll * off * sg]
                        })
                        .collect();
                    for pc in pen.put(&seg, e.ch, &loose, &mut r_h, PutOpt { erase: true, ..Default::default() }, &chi) {
                        strokes.push(pc.pts);
                    }
                }
                for p in &l {
                    pen.erased.mark(p[0], p[1], 1, 0.0, 1.2);
                }
                emit!("oxbow", strokes, e.ch);
            }
            Item::Abandoned(cid) => {
                let c = &chans[*cid];
                let pp = trim_to_sheet(&c.pts, m_trim);
                if poly_len(&pp) < 20.0 {
                    continue;
                }
                let mut strokes: Vec<Vec<P2>> = Vec::new();
                for pc in pen.put(&pp, c.id as i64, &loose, &mut r_h, PutOpt { erase: true, keep_hand: true, ..Default::default() }, &chi) {
                    let tot = poly_len(&pc.pts);
                    let cut = tot * 0.65;
                    let (mut s, mut mode, mut left) = (0.0, 0, 0.0);
                    let mut cur: Vec<P2> = Vec::new();
                    for i in 0..pc.pts.len() {
                        let p = pc.pts[i];
                        if i > 0 {
                            s += hypot(p[0] - pc.pts[i - 1][0], p[1] - pc.pts[i - 1][1]);
                        }
                        if s < cut {
                            cur.push(p);
                            continue;
                        }
                        if left <= 0.0 {
                            if mode == 0 && cur.len() > 1 {
                                strokes.push(std::mem::take(&mut cur));
                            }
                            cur.clear();
                            mode ^= 1;
                            left = if mode == 1 { 2.0 + 3.0 * r_h.next() } else { js::max(1.5, (4.0 + 6.0 * r_h.next()) * (1.0 - (s - cut) / (tot - cut + 1e-9))) };
                        }
                        left -= if i > 0 { hypot(p[0] - pc.pts[i - 1][0], p[1] - pc.pts[i - 1][1]) } else { 0.0 };
                        if mode == 0 {
                            cur.push(p);
                        }
                    }
                    if cur.len() > 1 && mode == 0 {
                        strokes.push(cur);
                    }
                }
                for p in &pp {
                    pen.erased.mark(p[0], p[1], 1, 0.0, 1.2);
                }
                emit!("abandoned", strokes, *cid as i64);
            }
        }
        let _ = it_t;
    }
    events.clear();
    let ar_box: Box<dyn Fn(f64, f64) -> f64> = {
        let ar = ar.clone();
        Box::new(move |x, y| ar(x, y))
    };
    Meander { out, chans, snaps, geo, geo_order, chi, junc: Some(junc), ar: ar_box, pen }
}
