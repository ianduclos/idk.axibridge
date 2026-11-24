//! The round-16 process documents (`devices_mdoc_*`, Synthesis slice D2): `mdoc_staff`,
//! `mdoc_unheard`, `mdoc_provenance`, `mdoc_census`, `mdoc_ledger`, `mdoc_sympathy`, on the readers
//! in [`super::devread`]. `mdoc_unheard` and `mdoc_sympathy` replay the written score through the
//! executor (`_synth.replay`: [`super::synth::replay`]).

use std::cell::OnceCell;
use std::collections::HashMap;

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::devices::{DCtx, DInk, DevErr};
use super::devmeas::{drawn, pad_of, unit_normals};
use super::devread::{self as r, LayerInfo, Poly, Sheet, M};
use super::kitmeasure::Anchor;
use super::npmath;
use super::scipy::{gaussian_filter1d, Mode};
use super::synth::Phase;

fn pf(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn pi(p: &Map<String, Value>, k: &str) -> i64 {
    p[k].as_i64().unwrap_or_else(|| p[k].as_f64().unwrap() as i64)
}

fn ps<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap_or("")
}

fn pb(p: &Map<String, Value>, k: &str) -> bool {
    super::synth::truthy(&p[k])
}

fn layers(s: &Sheet) -> Vec<LayerInfo> {
    r::layers_of(s.marks, &s.played.layers)
}

fn colour_in(l: &[LayerInfo], lid: &str) -> Option<String> {
    r::find(l, lid).map(|x| x.colour.clone())
}

/// Python's `s[:n]` for a possibly negative n.
fn py_prefix(s: &str, n: i64) -> String {
    let c: Vec<char> = s.chars().collect();
    let k = if n >= 0 { (n as usize).min(c.len()) } else { c.len().saturating_sub((-n) as usize) };
    c[..k].iter().collect()
}

fn phase_of(kind: &str) -> Phase {
    super::synth::relation(kind).map(|r| r.phase).unwrap_or(Phase::Contact)
}

/// A written relation's src / dst as a layer id (a list of sources is a key Python cannot hash).
fn rel_id(v: &Value, what: &str) -> Result<String, DevErr> {
    v.as_str().map(str::to_string).ok_or_else(|| DevErr::Other(format!("TypeError: unhashable type: 'list' ({what})")))
}

fn written_rels<'a>(s: &'a Sheet) -> &'a [Value] {
    s.pr.rec["relations"].as_array().map(|a| a.as_slice()).unwrap_or(&[])
}

// ---------------------------------------------------------------------------
// mdoc_staff
// ---------------------------------------------------------------------------

struct SLayer {
    id: String,
    role: String,
    colour: String,
    tag: String,
    step: usize,
    sealed: bool,
}

struct Group {
    step: i64,
    relation: String,
    kind: String,
    phase: Phase,
    src: String,
    dst: String,
    n: i64,
    state: &'static str,
}

fn events_by_step(s: &Sheet) -> Result<(Vec<SLayer>, Vec<Group>), DevErr> {
    let l = layers(s);
    let lays: Vec<SLayer> = s.played.layers.iter().enumerate().map(|(k, lay)| {
        let colour = colour_in(&l, &lay.id).unwrap_or_else(|| lay.pen.as_str().filter(|p| !p.is_empty()).unwrap_or("black").to_string());
        let tag = if r::find(&l, &lay.id).is_some() { r::layer_tag(&l, &lay.id) } else { format!("{} {}", k + 1, lay.id) };
        SLayer { id: lay.id.clone(), role: lay.role.clone(), colour, tag, step: k,
                 sealed: lay.inner || (lay.technique != "hand" && lay.technique != "lines" && lay.role == "sealed") }
    }).collect();
    let pos: HashMap<&str, usize> = lays.iter().map(|x| (x.id.as_str(), x.step)).collect();
    let mut keys: Vec<(Option<i64>, String, String, String)> = Vec::new();
    let mut groups: Vec<Group> = Vec::new();
    for e in s.pr.log {
        let step = e.get("step").and_then(Value::as_i64);
        let key = (step, r::vs(&e["relation"]), r::vs(&e["src"]), r::vs(&e["dst"]));
        let gi = match keys.iter().position(|k| *k == key) {
            Some(i) => i,
            None => {
                let kind = r::vs(&e["kind"]);
                groups.push(Group { step: step.unwrap_or_else(|| pos.get(key.3.as_str()).copied().unwrap_or(0) as i64), relation: key.1.clone(),
                                    phase: phase_of(&kind), kind, src: key.2.clone(), dst: key.3.clone(), n: 0, state: "played" });
                keys.push(key);
                groups.len() - 1
            }
        };
        if e["outcome"] == "silent" {
            groups[gi].state = "silent";
        } else {
            groups[gi].n += 1;
        }
    }
    let heard: Vec<String> = groups.iter().map(|g| g.relation.clone()).collect();
    for wr in written_rels(s) {
        let rid = r::vs(&wr["id"]);
        if heard.contains(&rid) {
            continue;
        }
        let dst = match wr["dst"].as_str() {
            Some("*") => match lays.last() {
                Some(x) => x.id.clone(),
                None => continue,
            },
            _ => rel_id(&wr["dst"], "dst")?,
        };
        let src = wr["src"].clone();
        let kind = r::vs(&wr["kind"]);
        let step = if src != "*" && wr["dst"] != "*" {
            let sid = rel_id(&src, "src")?;
            pos.get(dst.as_str()).copied().unwrap_or(0).max(pos.get(sid.as_str()).copied().unwrap_or(0))
        } else {
            pos.get(dst.as_str()).copied().unwrap_or(0)
        } as i64;
        let srcs = src.as_str().map(str::to_string).unwrap_or_else(|| src.to_string());
        let key = (Some(step), rid.clone(), srcs.clone(), dst.clone());
        let g = Group { step, relation: rid, phase: phase_of(&kind), kind, src: srcs, dst, n: 0, state: "nothing" };
        match keys.iter().position(|k| *k == key) {
            Some(i) => groups[i] = g,
            None => {
                keys.push(key);
                groups.push(g);
            }
        }
    }
    groups.sort_by(|a, b| a.step.cmp(&b.step).then(a.relation.cmp(&b.relation)));
    Ok((lays, groups))
}

pub fn mdoc_staff(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (label_h, pen, ink, kinds) = (pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"), pb(p, "kinds"));
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let (x0, y0, w, h) = (x0 + pad, y0 + pad, w - 2.0 * pad, h - 2.0 * pad);
    let (lays, groups) = events_by_step(s)?;
    let th = label_h;
    let mut black = r::tl("THE SCORE AS PLAYED", x0, y0, th);
    if lays.is_empty() {
        return Ok(r::inks(black, pen, ink));
    }
    let nl = lays.len();
    let mut names_w = f64::NEG_INFINITY;
    for x in &lays {
        names_w = pyfloat::max(names_w, r::text_w(&x.tag, 0.8 * th));
    }
    let names_w = names_w + 2.5;
    let top = y0 + 4.4 * th;
    let bot = y0 + h - if kinds { 2.8 * th } else { 0.8 * th };
    let rowh = (bot - top) / nl as f64;
    let ys: HashMap<&str, f64> = lays.iter().enumerate().map(|(i, x)| (x.id.as_str(), top + (i as f64 + 0.5) * rowh)).collect();
    let nsteps = nl;
    let mut per = vec![0usize; nsteps];
    let clamp = |st: i64| st.max(0).min(nsteps as i64 - 1) as usize;
    for g in &groups {
        per[clamp(g.step)] += 1;
    }
    let unit: Vec<f64> = per.iter().map(|&c| 1.0 + c as f64).collect();
    let span = w - names_w;
    let tot: f64 = per.iter().map(|&c| 1 + c).sum::<usize>() as f64;
    let mut xs: Vec<(f64, f64)> = Vec::new();
    let mut acc = x0 + names_w;
    for &u in &unit {
        xs.push((acc, acc + span * u / tot));
        acc += span * u / tot;
    }
    let xr = x0 + w;
    let mut coloured: Vec<(Vec<Poly>, String)> = Vec::new();
    for x in &lays {
        let y = ys[x.id.as_str()];
        let st = x.step;
        let a = xs[st].0 + 0.4 * (xs[st].1 - xs[st].0) / unit[st];
        coloured.push((r::tl(&x.tag, x0, y - 0.4 * th, 0.8 * th), x.colour.clone()));
        if x.role == "unseen" {
            coloured.push((r::dashes((a, y), (xr, y), 0.8, 0.8), x.colour.clone()));
        } else if x.sealed {
            coloured.push((vec![vec![(a, y - 0.35), (xr, y - 0.35)], vec![(a, y + 0.35), (xr, y + 0.35)]], x.colour.clone()));
        } else {
            coloured.push((vec![vec![(a, y), (xr, y)]], x.colour.clone()));
        }
        black.push(vec![(a, y - 0.9), (a, y + 0.9)]);
    }
    for k in 0..nsteps {
        black.extend(r::text(&(k + 1).to_string(), xs[k].0 + 0.4 * (xs[k].1 - xs[k].0) / unit[k], top - 1.8 * th, 0.7 * th, Anchor::Centre));
    }
    let mut slot = vec![0usize; nsteps];
    let col_of: HashMap<&str, &str> = lays.iter().map(|x| (x.id.as_str(), x.colour.as_str())).collect();
    for g in &groups {
        let k = clamp(g.step);
        slot[k] += 1;
        let cx = xs[k].0 + (slot[k] as f64 + 0.4) * (xs[k].1 - xs[k].0) / unit[k];
        let Some(&yd) = ys.get(g.dst.as_str()) else { continue };
        let ys_src = if g.src == "*" {
            let mut m: Option<f64> = None;
            for x in &lays {
                if (x.step as i64) < k as i64 && x.role != "unseen" {
                    let v = ys[x.id.as_str()];
                    m = Some(match m { None => v, Some(b) => pyfloat::min(b, v) });
                }
            }
            m.unwrap_or(yd)
        } else {
            ys.get(g.src.as_str()).copied().unwrap_or(yd)
        };
        let cd = col_of.get(g.dst.as_str()).copied().unwrap_or("black").to_string();
        if g.state == "silent" {
            black.push(vec![(cx - 0.6, yd - 1.4), (cx + 0.5, yd - 0.6), (cx - 0.5, yd + 0.2), (cx + 0.6, yd + 1.0)]);
        } else if g.state == "nothing" {
            black.push(vec![(cx - 0.5, yd - 0.5), (cx + 0.5, yd - 0.5), (cx + 0.5, yd + 0.5), (cx - 0.5, yd + 0.5), (cx - 0.5, yd - 0.5)]);
        } else {
            let sgn = if ys_src < yd { 1.0 } else { -1.0 };
            let rr = 0.55;
            if (ys_src - yd).abs() > 1e-6 {
                black.push(vec![(cx, ys_src), (cx, yd - sgn * rr)]);
                black.push(vec![(cx - 0.35, ys_src), (cx + 0.35, ys_src)]);
            }
            if g.phase == Phase::Grow {
                coloured.push((vec![vec![(cx - 0.6, yd - sgn * 1.1), (cx, yd), (cx + 0.6, yd - sgn * 1.1)]], cd));
            } else {
                coloured.push((vec![r::circle((cx, yd), rr, 10)], cd));
            }
            if g.n > 1 {
                black.extend(r::tl(&g.n.to_string(), cx + 0.9, yd + if sgn > 0.0 { 0.3 } else { -1.0 } * th, 0.6 * th));
            }
        }
        if kinds {
            let kd = r::up(&g.kind.replace("mdoc_", ""), 8);
            black.extend(r::text(&kd, cx, bot + 0.5 * th + (slot[k] % 2) as f64 * 1.1 * th, 0.6 * th, Anchor::Centre));
        }
    }
    black.push(r::rule(x0 + names_w, top - 0.6 * th, xr, top - 0.6 * th));
    let mut out = r::inks(black, pen, ink);
    for (q, c) in coloured {
        out.extend(r::inks(q, pen, &c));
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// nearest points (cKDTree.query, k = 1)
// ---------------------------------------------------------------------------

/// cKDTree over points for `query(q)`: the exact distance (scipy's `sqrt(fma(dy, dy, dx * dx))`)
/// and the index, an exact tie to the lower position in `tree.indices` (synrel trap 7). Points in a
/// grid, searched ring by ring.
struct Nn<'a> {
    pts: &'a [Pt],
    cell: f64,
    lo: Pt,
    cells: HashMap<(i64, i64), Vec<usize>>,
    kmin: (i64, i64),
    kmax: (i64, i64),
    rank: OnceCell<Vec<usize>>,
}

impl<'a> Nn<'a> {
    fn new(pts: &'a [Pt], cell: f64) -> Nn<'a> {
        let mut lo = (f64::INFINITY, f64::INFINITY);
        for p in pts {
            lo = (lo.0.min(p.0), lo.1.min(p.1));
        }
        let mut cells: HashMap<(i64, i64), Vec<usize>> = HashMap::new();
        for (i, p) in pts.iter().enumerate() {
            cells.entry((((p.0 - lo.0) / cell).floor() as i64, ((p.1 - lo.1) / cell).floor() as i64)).or_default().push(i);
        }
        let (mut kmin, mut kmax) = ((i64::MAX, i64::MAX), (i64::MIN, i64::MIN));
        for k in cells.keys() {
            kmin = (kmin.0.min(k.0), kmin.1.min(k.1));
            kmax = (kmax.0.max(k.0), kmax.1.max(k.1));
        }
        Nn { pts, cell, lo, cells, kmin, kmax, rank: OnceCell::new() }
    }

    fn d(&self, q: Pt, i: usize) -> f64 {
        let p = self.pts[i];
        let (dx, dy) = (q.0 - p.0, q.1 - p.1);
        dy.mul_add(dy, dx * dx).sqrt()
    }

    fn query(&self, q: Pt) -> (f64, usize) {
        let (cx, cy) = (((q.0 - self.lo.0) / self.cell).floor() as i64, ((q.1 - self.lo.1) / self.cell).floor() as i64);
        let mut best = (f64::INFINITY, usize::MAX);
        let mut ties: Vec<usize> = Vec::new();
        let mut ring: i64 = 0;
        let span = (cx - self.kmin.0).abs().max((self.kmax.0 - cx).abs()).max((cy - self.kmin.1).abs()).max((self.kmax.1 - cy).abs());
        loop {
            let mut visit = |ix: i64, iy: i64| {
                if let Some(v) = self.cells.get(&(ix, iy)) {
                    for &i in v {
                        let d = self.d(q, i);
                        if d < best.0 {
                            best = (d, i);
                            ties.clear();
                        } else if d == best.0 {
                            ties.push(i);
                        }
                    }
                }
            };
            if ring == 0 {
                visit(cx, cy);
            } else {
                for ix in cx - ring..=cx + ring {
                    visit(ix, cy - ring);
                    visit(ix, cy + ring);
                }
                for iy in cy - ring + 1..cy + ring {
                    visit(cx - ring, iy);
                    visit(cx + ring, iy);
                }
            }
            // every point not yet visited is at least (ring) cells away
            if best.0 < (ring as f64 - 1.0) * self.cell || ring > span {
                break;
            }
            ring += 1;
        }
        if !ties.is_empty() {
            let rank = self.rank.get_or_init(|| {
                let mut rk = vec![0usize; self.pts.len()];
                for (k, &i) in super::kdtree::KdOrder::new(self.pts.to_vec()).idx.iter().enumerate() {
                    rk[i] = k;
                }
                rk
            });
            for i in ties {
                if self.d(q, i) == best.0 && rank[i] < rank[best.1] {
                    best.1 = i;
                }
            }
        }
        best
    }
}

/// `_dense(p, step)` / `_resample(p, step)`: p evenly every `step` mm of arc (p itself when shorter).
fn dense(p: &[Pt], step: f64) -> Vec<Pt> {
    let s = r::arcl(p);
    let end = s[s.len() - 1];
    if end <= step {
        return p.to_vec();
    }
    let t = npmath::linspace(0.0, end, (end / step) as usize + 1);
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    npmath::interp(&t, &s, &xs).into_iter().zip(npmath::interp(&t, &s, &ys)).collect()
}

fn nn_cell(pts: &[Pt]) -> f64 {
    let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
    for p in pts {
        lo = (lo.0.min(p.0), lo.1.min(p.1));
        hi = (hi.0.max(p.0), hi.1.max(p.1));
    }
    let area = ((hi.0 - lo.0) * (hi.1 - lo.1)).max(1e-6);
    (area / pts.len().max(1) as f64).sqrt().max(0.05) * 2.0
}

// ---------------------------------------------------------------------------
// mdoc_unheard
// ---------------------------------------------------------------------------

fn runs(mask: &[bool]) -> Vec<(usize, usize)> {
    let (mut i, n) = (0, mask.len());
    let mut out = Vec::new();
    while i < n {
        if mask[i] {
            let mut j = i;
            while j < n && mask[j] {
                j += 1;
            }
            out.push((i.saturating_sub(1), (j + 1).min(n)));
            i = j;
        } else {
            i += 1;
        }
    }
    out
}

pub fn mdoc_unheard(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (drop, tol, ring, label_h, pen, ink, changed_ink) =
        (ps(p, "drop"), pf(p, "tol"), pf(p, "ring"), pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"), ps(p, "changed_ink"));
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let (x0, y0, w, h) = (x0 + pad, y0 + pad, w - 2.0 * pad, h - 2.0 * pad);
    let mut kinds: Vec<String> = drop.split(',').map(str::trim).filter(|k| !k.is_empty()).map(str::to_string).collect();
    kinds.sort();
    kinds.dedup();
    // changed(sheet, drop_kinds, tol)
    let keep: Vec<String> = if kinds.is_empty() {
        Vec::new()
    } else {
        written_rels(s).iter().map(|x| r::vs(&x["kind"])).filter(|k| !kinds.contains(k)).collect()
    };
    let (un_marks, un_frame) = super::synth::replay(s.pr.rec, s.pr.lib, &|rel: &Value| keep.contains(&r::vs(&rel["kind"])))?;
    let lp = layers(s);
    let lu = r::layers_of(&un_marks, &s.played.layers);
    let (mut lines, mut ch_mm, mut tot): (Vec<(String, Vec<Pt>, Vec<bool>)>, f64, f64) = (Vec::new(), 0.0, 0.0);
    for v in &lu {
        if !v.visible {
            continue;
        }
        let played: Vec<Pt> = r::find(&lp, &v.id).map(|x| x.marks.iter().flat_map(|m| dense(&m.points, 0.08)).collect()).unwrap_or_default();
        let tree = (!played.is_empty()).then(|| Nn::new(&played, nn_cell(&played)));
        for m in &v.marks {
            let q = dense(&m.points, 0.25);
            let d: Vec<f64> = match &tree {
                Some(t) => q.iter().map(|z| t.query(*z).0).collect(),
                None => vec![f64::INFINITY; q.len()],
            };
            let mask: Vec<bool> = d.iter().map(|&x| x > tol).collect();
            let mut seg = super::devices::seg_norms(&q);
            seg.push(0.0);
            let sel: Vec<f64> = seg.iter().zip(&mask).filter(|(_, &k)| k).map(|(&x, _)| x).collect();
            ch_mm += npmath::sum(&sel);
            tot += npmath::sum(&seg);
            lines.push((v.id.clone(), q, mask));
        }
    }
    let mut head = r::tl("UNHEARD", x0, y0, label_h);
    let cink = if changed_ink != "source" { r::free_ink(s, changed_ink) } else { changed_ink.to_string() };
    let what = if kinds.is_empty() { "WITH NO RELATIONS".to_string() } else { format!("WITHOUT {}", kinds.join(" ").to_uppercase()) };
    head.extend(r::tl(&format!("THE SCORE REPLAYED {what}"), x0, y0 + 1.7 * label_h, 0.7 * label_h));
    head.extend(r::tl(&format!("LISTENING CHANGED {ch_mm:.0} OF {tot:.0} MM ({:.1}%)", 100.0 * ch_mm / pyfloat::max(tot, 1e-9)), x0,
                      y0 + 2.9 * label_h, 0.7 * label_h));
    let bx = [x0, y0 + 4.6 * label_h, w, h - 4.6 * label_h];
    let (fw, fh) = (un_frame[0], un_frame[1]);
    let k = pyfloat::min(bx[2] / fw, bx[3] / fh);
    let off = (bx[0] + (bx[2] - fw * k) / 2.0, bx[1]);
    let (mut plain, mut hot): (Vec<Poly>, Vec<(Poly, String)>) = (Vec::new(), Vec::new());
    for (lid, q, mask) in &lines {
        let q = r::place(q, k, off);
        let col = if cink == "source" { colour_in(&lp, lid).unwrap_or_else(|| "black".into()) } else { cink.clone() };
        for (a, b) in runs(mask) {
            if b - a >= 2 {
                hot.push((q[a..b].to_vec(), col.clone()));
                let (mut sx, mut sy) = (0.0, 0.0);
                for z in &q[a..b] {
                    sx += z.0;
                    sy += z.1;
                }
                let n = (b - a) as f64;
                if ring > 0.0 {
                    hot.push((r::circle((sx / n, sy / n), ring, 12), col.clone()));
                }
            }
        }
        plain.push(q);
    }
    let mut out = r::inks(head, pen, "black");
    out.extend(r::inks(plain, pen, ink));
    for (q, c) in hot {
        out.extend(r::inks(vec![q], pyfloat::max(pen, 0.3), &c));
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// mdoc_provenance
// ---------------------------------------------------------------------------

const DERIVED: [&str; 13] = ["echo", "calm", "nest", "bind", "imitate", "exaggerate", "translate", "refuse", "mask", "answer", "ride", "carry",
                             "catch"];

fn derived_from(s: &Sheet, lid: &str) -> Option<(String, String)> {
    s.played.relations.iter().find(|x| x.dst == lid && DERIVED.contains(&x.kind.as_str()) && x.src != lid)
        .map(|x| (x.src.clone(), x.kind.clone()))
}

struct Source {
    family: String,
    source: String,
    sheets: usize,
}

/// `source_of(hid)`: the corpus family, the dataset the library entry names, how many sheets trained it.
fn source_of(s: &Sheet, hid: &str) -> Source {
    let fam = r::family(s.pr.lib, Some(hid));
    for kind in ["hand", "river_stems", "dance_trail", "tempo"] {
        let Ok(e) = s.pr.lib.entry(kind, hid) else { continue };
        let p = e.get("provenance").cloned().unwrap_or(Value::Null);
        let pick = |k: &str| p.get(k).filter(|v| super::synth::truthy(v)).map(r::vs);
        let rights = pick("rights").or_else(|| pick("description")).unwrap_or_default();
        let mut head = rights;
        for sep in [':', ',', '('] {
            head = head.split(sep).next().unwrap().to_string();
        }
        let mut head = head.replace(".csv", "").replace("-harvest", "").replace("comparison-", "").trim().to_string();
        if head.to_lowercase().starts_with("ian's own") {
            head = "mosca-draw".into();
        }
        let words: Vec<&str> = head.split_whitespace().collect();
        let mut st = String::new();
        if words.first().is_some_and(|w| w.chars().count() > 16) {
            st = words[0].chars().take(16).collect();
        }
        for wd in &words {
            let nx = format!("{st} {wd}").trim().to_string();
            if nx.chars().count() > 16 {
                break;
            }
            st = nx;
        }
        let n = p.get("training_sheets").and_then(Value::as_array).map(|a| a.len()).unwrap_or(0);
        let family = if kind == "hand" { fam.clone() } else if kind == "river_stems" { "river".into() } else { fam.clone() };
        return Source { family, source: (if st.is_empty() { kind.to_string() } else { st }).to_uppercase(), sheets: n };
    }
    Source { family: fam, source: "UNKNOWN".into(), sheets: 0 }
}

struct DLayer {
    id: String,
    hands: Vec<(String, f64)>,
    colour: String,
    tag: String,
    from: Option<(String, String)>,
}

fn descent(s: &Sheet) -> Result<(Vec<DLayer>, Vec<(String, f64, Source)>), DevErr> {
    let l = layers(s);
    let river = &s.pr.stems;
    let has_arch = s.pr.sealed.values().any(|a| a == "arch");
    let mut out: Vec<DLayer> = Vec::new();
    for info in &l {
        if !info.visible {
            continue;
        }
        let lay = info.score.map(|j| &s.played.layers[j]);
        let mut hands: Vec<(String, f64)> = Vec::new();
        for m in &info.marks {
            let lm = r::mlen(m);
            let mut w = r::voice_weights(m);
            if w.is_empty() {
                if let Some(vs) = r::mvoices(m) {
                    let n = vs.len() as f64;
                    for v in &vs {
                        match w.iter_mut().find(|e| &e.0 == v) {
                            Some(e) => e.1 = lm / n,
                            None => w.push((v.clone(), lm / n)),
                        }
                    }
                }
            }
            // a sealed listen / arch composer's lines name their inner score's layer or the arch plan's
            // object (`inner_layer`, `obj`), which Rust's sealed composers do not keep
            if w.is_empty() && (lay.is_some_and(|x| x.inner) || (has_arch && m.meta.obj.is_some())) {
                return Err(DevErr::Other(format!("{}mdoc_provenance on a sealed composer's inner score or plan", super::synth::NOT_PORTED)));
            }
            if w.is_empty() {
                if let Some(x) = lay {
                    if x.technique == "river_zoom" && !river.is_empty() {
                        w.push((river[0].clone(), lm));
                    }
                }
            }
            for (hd, x) in w {
                r::add_w(&mut hands, &hd, x);
            }
        }
        let from = if hands.is_empty() { derived_from(s, &info.id) } else { None };
        out.push(DLayer { id: info.id.clone(), hands, colour: info.colour.clone(), tag: r::layer_tag(&l, &info.id), from });
    }
    let mut all: Vec<(String, f64, Source)> = Vec::new();
    for v in &out {
        let mut hs = v.hands.clone();
        hs.sort_by(|a, b| (-a.1).total_cmp(&(-b.1)));
        for (hd, mm) in hs {
            match all.iter_mut().find(|e| e.0 == hd) {
                Some(e) => e.1 += mm,
                None => {
                    let so = source_of(s, &hd);
                    all.push((hd, 0.0 + mm, so));
                }
            }
        }
    }
    Ok((out, all))
}

fn elbow(a: Pt, b: Pt, xm: f64) -> Poly {
    vec![a, (xm, a.1), (xm, b.1), b]
}

pub fn mdoc_provenance(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (label_h, pen, ink, mm) = (pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"), pb(p, "mm"));
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let (x0, y0, w, h) = (x0 + pad, y0 + pad, w - 2.0 * pad, h - 2.0 * pad);
    let (lays, hands) = descent(s)?;
    let th = label_h;
    let mut head = r::tl("PROVENANCE", x0, y0, th);
    if lays.is_empty() {
        head.extend(r::tl("NO LINES TO TRACE", x0, y0 + 2.0 * th, 0.7 * th));
        return Ok(r::inks(head, pen, ink));
    }
    head.extend(r::tl("SOURCE", x0, y0 + 2.2 * th, 0.7 * th));
    let (cx_src, cx_hand, cx_layer, cx_sheet) = (x0, x0 + 0.40 * w, x0 + 0.70 * w, x0 + w);
    head.extend(r::tl("HAND", cx_hand, y0 + 2.2 * th, 0.7 * th));
    head.extend(r::tl("LAYER", cx_layer, y0 + 2.2 * th, 0.7 * th));
    let (top, bot) = (y0 + 4.5 * th, y0 + h - 2.0 * th);
    // sources grouped by family, in the order their hands first appear
    let mut fam_order: Vec<String> = Vec::new();
    for (_, _, e) in &hands {
        if !fam_order.contains(&e.family) {
            fam_order.push(e.family.clone());
        }
    }
    let mut srcs: Vec<((String, String, usize), Vec<String>)> = Vec::new();
    for f in &fam_order {
        for (hd, _, e) in &hands {
            if &e.family == f {
                let key = (f.clone(), e.source.clone(), e.sheets);
                match srcs.iter_mut().find(|x| x.0 == key) {
                    Some(x) => x.1.push(hd.clone()),
                    None => srcs.push((key, vec![hd.clone()])),
                }
            }
        }
    }
    let hand_order: Vec<String> = srcs.iter().flat_map(|x| x.1.iter().cloned()).collect();
    let (nl, nh) = (lays.len() as f64, hand_order.len().max(1) as f64);
    let ys = |n: f64, k: f64| top + (k + 0.5) * (bot - top) / n;
    let y_lay: HashMap<&str, f64> = lays.iter().enumerate().map(|(i, v)| (v.id.as_str(), ys(nl, i as f64))).collect();
    let y_hand: HashMap<&str, f64> = hand_order.iter().enumerate().map(|(i, hd)| (hd.as_str(), ys(nh, i as f64))).collect();
    let mut slots: Vec<(usize, f64)> = Vec::new();
    let mut fam_y: HashMap<&str, f64> = HashMap::new();
    let mut k = 0.0;
    for f in &fam_order {
        fam_y.insert(f.as_str(), k);
        k += 0.6;
        for (j, (key, _)) in srcs.iter().enumerate() {
            if &key.0 == f {
                slots.push((j, k));
                k += 1.0;
            }
        }
    }
    let kmax = if 1.0 > k { 1.0 } else { k };
    let mut y_src: HashMap<usize, f64> = HashMap::new();
    for (j, kk) in &slots {
        y_src.insert(*j, top + (kk + 0.5) * (bot - top) / kmax);
    }
    let (mut letters, mut branches): (Vec<Poly>, Vec<Poly>) = (Vec::new(), Vec::new());
    let tw = 0.75 * th;
    let seed = s.pr.rec.get("seed").map(r::vs).unwrap_or_default();
    let ymid = (top + bot) / 2.0;
    letters.extend(r::text("SHEET", cx_sheet, ymid - th * 1.2, 0.8 * th, Anchor::Right));
    letters.extend(r::text(&seed, cx_sheet, ymid + 0.3 * th, 0.8 * th, Anchor::Right));
    let sheet_x = cx_sheet - r::text_w("SHEET", 0.8 * th) - 1.5;
    let mut lay_w = f64::NEG_INFINITY;
    for v in &lays {
        lay_w = pyfloat::max(lay_w, r::text_w(&v.tag, tw));
    }
    let xm_sheet = (cx_layer + lay_w + sheet_x) / 2.0;
    for v in &lays {
        let y = y_lay[v.id.as_str()];
        letters.extend(r::tl(&v.tag, cx_layer, y - tw / 2.0, tw));
        branches.push(elbow((cx_layer + lay_w + 1.0, y), (sheet_x, ymid), xm_sheet));
    }
    let mm_of = |hd: &str| hands.iter().find(|e| e.0 == hd).map(|e| e.1).unwrap_or(0.0);
    let hand_lab = |hd: &str| format!("{}{}", r::short(hd, 7), if mm { format!(" {:.0}", mm_of(hd)) } else { String::new() });
    // max([text_w(...) for hd in hand_order] + [1])
    let mut hand_w = f64::NEG_INFINITY;
    for hd in &hand_order {
        hand_w = pyfloat::max(hand_w, r::text_w(&hand_lab(hd), tw));
    }
    let hand_w = pyfloat::max(hand_w, 1.0);
    let mut coloured: Vec<(Poly, String)> = Vec::new();
    let mut hook_x = cx_layer - 1.2;
    for v in &lays {
        for (hd, _) in &v.hands {
            let (gap_a, gap_b) = (cx_hand + hand_w + 2.0, cx_layer - 7.0);
            let idx = hand_order.iter().position(|x| x == hd).unwrap() as f64;
            let xm = gap_a + (idx + 0.5) / hand_order.len() as f64 * pyfloat::max(gap_b - gap_a, 1.0);
            coloured.push((elbow((cx_hand + hand_w + 1.0, y_hand[hd.as_str()]), (cx_layer - 1.0, y_lay[v.id.as_str()]), xm), v.colour.clone()));
        }
        if v.hands.is_empty() && v.from.as_ref().is_some_and(|f| y_lay.contains_key(f.0.as_str())) {
            let f = v.from.as_ref().unwrap();
            let (a, b) = (y_lay[f.0.as_str()], y_lay[v.id.as_str()]);
            coloured.push((vec![(cx_layer - 0.6, a), (hook_x - 1.6, a), (hook_x - 1.6, b), (cx_layer - 0.6, b)], v.colour.clone()));
            letters.extend(r::text(&f.1.to_uppercase(), hook_x - 2.2, (a + b) / 2.0 - 0.35 * tw, 0.7 * tw, Anchor::Right));
            hook_x -= 1.0;
        } else if v.hands.is_empty() {
            letters.extend(r::text("BY THE COMPOSER", cx_layer - 1.5, y_lay[v.id.as_str()] - 0.3 * tw, 0.6 * tw, Anchor::Right));
        }
    }
    for hd in &hand_order {
        letters.extend(r::tl(&hand_lab(hd), cx_hand, y_hand[hd.as_str()] - tw / 2.0, tw));
    }
    let src_lab = |key: &(String, String, usize)| if key.2 != 0 { format!("{} {}", key.1, key.2) } else { key.1.clone() };
    let src_w = if srcs.is_empty() {
        1.0
    } else {
        let mut m = f64::NEG_INFINITY;
        for (key, _) in &srcs {
            m = pyfloat::max(m, r::text_w(&src_lab(key), tw));
        }
        m
    };
    let xm_sh = (cx_src + src_w + cx_hand) / 2.0;
    for (j, (key, hs)) in srcs.iter().enumerate() {
        let y = y_src[&j];
        letters.extend(r::tl(&src_lab(key), cx_src, y - 0.5 * tw, tw));
        for hd in hs {
            branches.push(elbow((cx_src + src_w + 1.0, y), (cx_hand - 1.0, y_hand[hd.as_str()]), xm_sh));
        }
    }
    for f in &fam_order {
        let yf = top + (fam_y[f.as_str()] + 0.3) * (bot - top) / kmax;
        let fu = f.to_uppercase();
        letters.extend(r::tl(&fu, cx_src, yf - 0.4 * tw, 0.8 * tw));
        letters.push(r::rule(cx_src + r::text_w(&fu, 0.8 * tw) + 0.8, yf, cx_src + src_w, yf));
    }
    letters.extend(r::tl("N = SHEETS OR TAKES THAT TRAINED THE HAND / MM = INK IT LAID HERE", x0, y0 + h - 0.6 * th, 0.65 * th));
    head.extend(letters);
    head.extend(branches);
    let mut out = r::inks(head, pen, ink);
    for (q, c) in coloured {
        out.extend(r::inks(vec![q], pen, &c));
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// crossings: from the log, or from the geometry
// ---------------------------------------------------------------------------

#[derive(Clone)]
struct Rec {
    outcome: String,
    at: Pt,
    src: String,
    dst: String,
    step: i64,
    under: Option<String>,
    stopper: Option<String>,
    ends: Option<[Pt; 2]>,
}

fn dot(a: Pt, b: Pt) -> f64 {
    super::accel::dot(&[a.0, a.1], &[b.0, b.1])
}

/// (distance, unit direction) of the polylines' segment nearest to `at` (`_seg_dir` / `_dist_to`).
fn nearest_seg(polys: &[&[Pt]], at: Pt) -> (f64, Option<Pt>) {
    let mut best = f64::INFINITY;
    let mut out = None;
    for q in polys {
        if q.len() < 2 {
            continue;
        }
        let mut dmin = f64::INFINITY;
        let mut ab_j = (0.0, 0.0);
        let mut l2_j = 1.0;
        for j in 0..q.len() - 1 {
            let (a, b) = (q[j], q[j + 1]);
            let ab = (b.0 - a.0, b.1 - a.1);
            let l2 = super::regime::maximum(ab.0 * ab.0 + ab.1 * ab.1, 1e-12);
            let t = (((at.0 - a.0) * ab.0 + (at.1 - a.1) * ab.1) / l2).clamp(0.0, 1.0);
            let (dx, dy) = ((a.0 + t * ab.0) - at.0, (a.1 + t * ab.1) - at.1);
            let d = (dx * dx + dy * dy).sqrt();
            if j == 0 || d < dmin {
                dmin = d;
                ab_j = ab;
                l2_j = l2;
            }
        }
        if dmin < best {
            best = dmin;
            let n = l2_j.sqrt();
            out = Some((ab_j.0 / n, ab_j.1 / n));
        }
    }
    (best, out)
}

fn crossing_records(s: &Sheet, read: &str, l: &[LayerInfo]) -> (Vec<Rec>, &'static str) {
    let gap_max = 6.0;
    let stop_tol = 0.9;
    let mut recs = Vec::new();
    if read == "auto" || read == "log" {
        for e in s.pr.log {
            let o = e["outcome"].as_str().unwrap_or("");
            let Some(at) = e.get("at").filter(|v| super::synth::truthy(v)).and_then(r::pt_of) else { continue };
            if r::CROSS_OUTCOMES.contains(&o) {
                recs.push(Rec { outcome: o.into(), at, src: r::vs(&e["src"]), dst: r::vs(&e["dst"]), step: e.get("step").and_then(Value::as_i64).unwrap_or(0),
                                under: None, stopper: None, ends: None });
            }
        }
        if !recs.is_empty() || read == "log" {
            return (recs, "log");
        }
    }
    (geometry_census(l, gap_max, stop_tol), "geometry")
}

fn geometry_census(l: &[LayerInfo], gap_max: f64, stop_tol: f64) -> Vec<Rec> {
    let ids: Vec<&str> = l.iter().filter(|v| v.visible).map(|v| v.id.as_str()).collect();
    let pos: HashMap<&str, usize> = ids.iter().enumerate().map(|(i, k)| (*k, i)).collect();
    let marks_of = |id: &str| -> &Vec<M> { &r::find(l, id).unwrap().marks };
    let mut recs: Vec<Rec> = Vec::new();
    let mut used_ends: Vec<(usize, usize, usize)> = Vec::new();
    for (xi, x) in ids.iter().enumerate() {
        let ms = marks_of(x);
        let mut ends: Vec<(usize, usize, Pt, Pt)> = Vec::new();
        for (i, m) in ms.iter().enumerate() {
            let p = &m.points;
            let n = p.len();
            if n < 2 {
                continue;
            }
            let t0 = (p[0].0 - p[3.min(n - 1)].0, p[0].1 - p[3.min(n - 1)].1);
            let t1 = (p[n - 1].0 - p[n.saturating_sub(4)].0, p[n - 1].1 - p[n.saturating_sub(4)].1);
            let (n0, n1) = (r::norm(t0) + 1e-12, r::norm(t1) + 1e-12);
            ends.push((i, 0, p[0], (t0.0 / n0, t0.1 / n0)));
            ends.push((i, 1, p[n - 1], (t1.0 / n1, t1.1 / n1)));
        }
        let mut cand: Vec<(f64, usize, usize)> = Vec::new();
        for a in 0..ends.len() {
            for b in a + 1..ends.len() {
                let (ia, _, pa, ta) = ends[a];
                let (ib, _, pb, tb) = ends[b];
                if ia == ib {
                    continue;
                }
                let d = r::norm((pb.0 - pa.0, pb.1 - pa.1));
                if !(0.05 < d && d <= gap_max) {
                    continue;
                }
                let u = ((pb.0 - pa.0) / d, (pb.1 - pa.1) / d);
                if dot(ta, u) < 0.0 || dot(tb, (-u.0, -u.1)) < 0.0 {
                    continue;
                }
                cand.push((d, a, b));
            }
        }
        cand.sort_by(|p, q| p.0.total_cmp(&q.0).then(p.1.cmp(&q.1)).then(p.2.cmp(&q.2)));
        let mut taken: Vec<usize> = Vec::new();
        for (_, a, b) in cand {
            if taken.contains(&a) || taken.contains(&b) {
                continue;
            }
            let (pa, pb) = (ends[a].2, ends[b].2);
            let chord = [pa, pb];
            let mut hit: Option<(&str, Pt)> = None;
            'outer: for y in &ids {
                if y == x {
                    continue;
                }
                for q in marks_of(y) {
                    let hs = super::synrel::seg_hits(&chord, &q.points);
                    if let Some(&(_, tp, _, _)) = hs.first() {
                        hit = Some((y, (pa.0 + tp * (pb.0 - pa.0), pa.1 + tp * (pb.1 - pa.1))));
                        break 'outer;
                    }
                }
            }
            let Some((y, at)) = hit else { continue };
            taken.push(a);
            taken.push(b);
            used_ends.push((xi, ends[a].0, ends[a].1));
            used_ends.push((xi, ends[b].0, ends[b].1));
            let (src, dst) = if pos[y] < pos[x] { (y, *x) } else { (*x, y) };
            recs.push(Rec { outcome: if *x == dst { "gap_under".into() } else { "gap_over".into() }, at, src: src.into(), dst: dst.into(),
                            step: pos[dst] as i64, under: Some(x.to_string()), stopper: None, ends: Some([pa, pb]) });
        }
    }
    for (j, d) in ids.iter().enumerate() {
        for sid in &ids[..j] {
            for c in super::synrel::crossings(marks_of(sid), marks_of(d), 0.0) {
                recs.push(Rec { outcome: "cross".into(), at: c.at, src: sid.to_string(), dst: d.to_string(), step: j as i64, under: None,
                                stopper: None, ends: None });
            }
        }
    }
    for (xi, x) in ids.iter().enumerate() {
        for (i, m) in marks_of(x).iter().enumerate() {
            let p = &m.points;
            if p.len() < 4 {
                continue;
            }
            for (f, e) in [(0, p[0]), (1, p[p.len() - 1])] {
                if used_ends.contains(&(xi, i, f)) {
                    continue;
                }
                for y in &ids {
                    if y == x {
                        continue;
                    }
                    let polys: Vec<&[Pt]> = marks_of(y).iter().map(|q| q.points.as_slice()).collect();
                    if nearest_seg(&polys, e).0 <= stop_tol {
                        let (src, dst) = if pos[y] < pos[x] { (*y, *x) } else { (*x, *y) };
                        recs.push(Rec { outcome: "stop".into(), at: e, src: src.into(), dst: dst.into(), step: pos[dst] as i64, under: None,
                                        stopper: Some(x.to_string()), ends: None });
                        break;
                    }
                }
            }
        }
    }
    let rank = |s: &str| ids.iter().position(|x| *x == s).unwrap_or(0);
    recs.sort_by(|a, b| a.step.cmp(&b.step).then(rank(&a.src).cmp(&rank(&b.src))).then(a.at.0.total_cmp(&b.at.0)).then(a.at.1.total_cmp(&b.at.1)));
    recs
}

/// `under_ends(sheet, rec, L)`: the two ends of the under line around a gap.
fn under_ends(rec: &Rec, l: &[LayerInfo]) -> Option<[Pt; 2]> {
    if let Some(e) = rec.ends {
        return Some(e);
    }
    let reach = 4.5;
    let under = if rec.outcome == "gap_under" { &rec.dst } else { &rec.src };
    let info = r::find(l, under)?;
    let at = rec.at;
    let mut es: Vec<(f64, Pt)> = Vec::new();
    for m in &info.marks {
        let p = &m.points;
        for e in [p[0], p[p.len() - 1]] {
            let d = r::norm((e.0 - at.0, e.1 - at.1));
            if d <= reach {
                es.push((d, e));
            }
        }
    }
    let mut best: Option<(f64, Pt, Pt)> = None;
    for i in 0..es.len() {
        for j in i + 1..es.len() {
            let (a, b) = (es[i].1, es[j].1);
            if dot((a.0 - at.0, a.1 - at.1), (b.0 - at.0, b.1 - at.1)) < 0.0 {
                let sc = es[i].0 + es[j].0;
                if best.is_none_or(|bb| sc < bb.0) {
                    best = Some((sc, a, b));
                }
            }
        }
    }
    best.map(|b| [b.1, b.2])
}

fn perp(u: Pt) -> Pt {
    (-u.1, u.0)
}

fn tilde(c: Pt, u: Pt, size: f64) -> Poly {
    let n = perp(u);
    npmath::linspace(-1.0, 1.0, 13).into_iter().map(|x| {
        let sn = pyfloat::sin(std::f64::consts::PI * x);
        (c.0 + u.0 * size * x + n.0 * 0.28 * size * sn, c.1 + u.1 * size * x + n.1 * 0.28 * size * sn)
    }).collect()
}

/// `pictogram(outcome, x, y, c)`: (the later line's strokes, the earlier line's).
fn pictogram(outcome: &str, x: f64, y: f64, c: f64) -> (Vec<Poly>, Vec<Poly>) {
    let cy = y + c / 2.0;
    let (xa, xb) = (x, x + c);
    let (sa, sb) = ((x + 0.32 * c, y + c), (x + 0.68 * c, y));
    let mid = (x + c / 2.0, cy);
    let g = 0.2 * c;
    let mut hh = vec![vec![(xa, cy), (xb, cy)]];
    let mut ss = vec![vec![sa, sb]];
    let d = (sb.0 - sa.0, sb.1 - sa.1);
    let nd = r::norm(d);
    let u = (d.0 / nd, d.1 / nd);
    match outcome {
        "gap_under" => hh = vec![vec![(xa, cy), (mid.0 - g, cy)], vec![(mid.0 + g, cy), (xb, cy)]],
        "gap_over" => {
            let (gx, gy) = (u.0 * g * 1.1, u.1 * g * 1.1);
            ss = vec![vec![sa, (mid.0 - gx, mid.1 - gy)], vec![(mid.0 + gx, mid.1 + gy), sb]];
        }
        "stop" => hh = vec![vec![(xa, cy), (mid.0 - 0.03 * c, cy)]],
        "sympathy" => {
            hh = vec![npmath::linspace(0.0, 1.0, 15).into_iter().map(|t| {
                let xs = xa + t * c;
                let z = (xs - mid.0) / (0.16 * c);
                let bump = (-(z * z)).exp();
                let sg = if xs - mid.0 > 0.0 { 1.0 } else if xs - mid.0 < 0.0 { -1.0 } else { 0.0 };
                (xs, cy - 0.2 * c * bump * sg)
            }).collect()];
        }
        "cross" => {}
        _ => {
            hh = vec![vec![(xa, cy), (xb, cy)]];
            ss = vec![r::circle(mid, 0.12 * c, 8)];
        }
    }
    (hh, ss)
}

fn src_word(source: &str, n: usize) -> String {
    if source == "log" {
        return format!("{n} CROSSINGS FROM THE PLAYED LOG");
    }
    format!("{n} CROSSINGS READ FROM THE GEOMETRY (NO LOG - SYMPATHY UNSEEN)")
}

fn count_of(recs: &[&Rec], o: &str) -> usize {
    recs.iter().filter(|x| x.outcome == o).count()
}

fn counts(recs: &[&Rec]) -> String {
    r::CROSS_OUTCOMES.iter().filter(|o| count_of(recs, o) > 0).map(|o| format!("{} {}", count_of(recs, o), r::out_short(o).unwrap()))
        .collect::<Vec<_>>().join("  ")
}

pub fn mdoc_census(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (style, read, outcomes, ring, cell, max_rows, tally, label_h, pen, ink) =
        (ps(p, "style"), ps(p, "read"), ps(p, "outcomes"), pf(p, "ring"), pf(p, "cell"), pi(p, "max_rows") as usize, pb(p, "tally"),
         pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"));
    let l = layers(s);
    let (mut recs, source) = crossing_records(s, read, &l);
    if !outcomes.is_empty() {
        let keep: Vec<&str> = outcomes.split(',').map(str::trim).filter(|o| !o.is_empty()).collect();
        recs.retain(|x| keep.contains(&x.outcome.as_str()));
    }
    let style = if style == "auto" { if dctx.place == "over" || dctx.place == "under" { "map" } else { "table" } } else { style };
    let ink = if ink != "source" { r::free_ink(s, ink) } else { ink.to_string() };
    let recs_r: Vec<&Rec> = recs.iter().collect();
    if style == "map" {
        return Ok(census_map(dctx, s, &recs_r, source, &l, ring, tally, label_h, pen, &ink));
    }
    Ok(census_table(dctx, &recs_r, source, &l, cell, max_rows, label_h, pen))
}

#[allow(clippy::too_many_arguments)]
fn census_map(dctx: &DCtx, s: &Sheet, recs: &[&Rec], source: &str, l: &[LayerInfo], ring: f64, tally: bool, label_h: f64, pen: f64, ink: &str)
              -> Vec<DInk> {
    let mut by: Vec<(String, Vec<Poly>)> = Vec::new();
    let mut add = |c: String, ps: Vec<Poly>| match by.iter_mut().find(|e| e.0 == c) {
        Some(e) => e.1.extend(ps),
        None => by.push((c, ps)),
    };
    let src_col = |lid: &str| -> String {
        if ink == "source" { colour_in(l, lid).unwrap_or_else(|| ink.to_string()) } else { ink.to_string() }
    };
    let polys_of = |lid: &str| -> Vec<&[Pt]> { r::find(l, lid).map(|x| x.marks.iter().map(|m| m.points.as_slice()).collect()).unwrap_or_default() };
    for x in recs {
        let at = x.at;
        match x.outcome.as_str() {
            "gap_under" | "gap_over" => {
                let under = x.under.clone().unwrap_or_else(|| if x.outcome == "gap_under" { x.dst.clone() } else { x.src.clone() });
                let col = src_col(&under);
                match under_ends(x, l) {
                    Some(e) => add(col, r::dashes(e[0], e[1], 0.45, 0.4)),
                    None => add(col, vec![r::circle(at, ring * 0.7, 10)]),
                }
            }
            "cross" => add(src_col(&x.dst), vec![r::circle(at, ring, 14)]),
            "stop" => {
                let stopper = x.stopper.clone().unwrap_or_else(|| x.dst.clone());
                let wall = if stopper == x.dst { x.src.clone() } else { x.dst.clone() };
                let col = src_col(&stopper);
                let (_, u) = nearest_seg(&polys_of(&wall), at);
                let Some(u) = u else {
                    add(col, vec![r::circle(at, ring * 0.7, 10)]);
                    continue;
                };
                let n = perp(u);
                let mut sgn = 1.0;
                let mut best: Option<f64> = None;
                if let Some(info) = r::find(l, &stopper) {
                    for m in &info.marks {
                        let p = &m.points;
                        let k = p.len();
                        for (e, inner) in [(p[0], p[4.min(k - 1)]), (p[k - 1], p[k.saturating_sub(5)])] {
                            let d = r::norm((e.0 - at.0, e.1 - at.1));
                            if d < 3.0 && best.is_none_or(|b| d < b) {
                                best = Some(d);
                                sgn = if dot((inner.0 - e.0, inner.1 - e.1), n) >= 0.0 { 1.0 } else { -1.0 };
                            }
                        }
                    }
                }
                let c = (at.0 + sgn * n.0 * 0.9, at.1 + sgn * n.1 * 0.9);
                add(col, vec![vec![(c.0 - u.0 * 1.1, c.1 - u.1 * 1.1), (c.0 + u.0 * 1.1, c.1 + u.1 * 1.1)]]);
            }
            "sympathy" => {
                let (_, u) = nearest_seg(&polys_of(&x.dst), at);
                let col = src_col(&x.dst);
                let u = u.unwrap_or((1.0, 0.0));
                let pn = perp(u);
                add(col, vec![tilde((at.0 + pn.0 * 1.7, at.1 + pn.1 * 1.7), u, 1.3)]);
            }
            _ => {}
        }
    }
    let mut out = Vec::new();
    for (c, ps) in by {
        out.extend(r::inks(ps, pen, &c));
    }
    let words = if recs.is_empty() {
        r::free_corner(s, dctx.region, "NO CROSSINGS BETWEEN LAYERS", label_h * 0.8)
    } else if tally || source != "log" {
        let msg = src_word(source, recs.len()) + &(if tally { format!(":  {}", counts(recs)) } else { String::new() });
        r::free_corner(s, dctx.region, &msg, label_h * 0.8)
    } else {
        Vec::new()
    };
    out.extend(r::inks(words, pen, if ink == "source" { "black" } else { ink }));
    out
}

#[allow(clippy::too_many_arguments)]
fn census_table(dctx: &DCtx, recs: &[&Rec], source: &str, l: &[LayerInfo], cell: f64, max_rows: usize, label_h: f64, pen: f64) -> Vec<DInk> {
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let (x0, y0, w, h) = (x0 + pad, y0 + pad, w - 2.0 * pad, h - 2.0 * pad);
    let mut out = Vec::new();
    let mut head = r::tl("CROSSINGS", x0, y0, label_h);
    head.extend(r::note([x0, y0 + 1.5 * label_h, w, 2.4 * label_h], &src_word(source, recs.len()), 0.75 * label_h, "tl", 0.0));
    if recs.is_empty() {
        head.extend(r::tl("NONE BETWEEN LAYERS", x0, y0 + 4.0 * label_h, 0.8 * label_h));
        return r::inks(head, pen, "black");
    }
    let mut pairs: Vec<((String, String), Vec<&Rec>)> = Vec::new();
    for x in recs {
        let key = (x.src.clone(), x.dst.clone());
        match pairs.iter_mut().find(|e| e.0 == key) {
            Some(e) => e.1.push(x),
            None => pairs.push((key, vec![x])),
        }
    }
    let mut folded: Vec<((String, String), Vec<&Rec>)> = pairs.split_off(max_rows.min(pairs.len()));
    let rows = pairs;
    let mut name_w = f64::NEG_INFINITY;
    for ((sv, dv), _) in &rows {
        name_w = pyfloat::max(name_w, r::text_w(&format!("{}>{}", r::layer_tag(l, sv), r::layer_tag(l, dv)), 0.85 * label_h));
    }
    let name_w = name_w + 2.0;
    let count_w = r::text_w("99 99 99 99 99", 0.75 * label_h) + 1.5;
    let gx0 = x0 + name_w;
    let gw = pyfloat::max(w - name_w - count_w, cell * 3.0);
    let per = (pyfloat::floordiv(gw, cell * 1.25) as i64).max(1) as usize;
    let mut y = y0 + 4.4 * label_h;
    let mut rules = vec![r::rule(x0, y - 0.9 * label_h, x0 + w, y - 0.9 * label_h)];
    let mut fold_front: Vec<((String, String), Vec<&Rec>)> = Vec::new();
    for ((sv, dv), rs) in rows {
        let nlines = rs.len().div_ceil(per);
        let rh = nlines as f64 * cell * 1.35;
        if y + rh > y0 + h - 7.0 * label_h {
            fold_front.push(((sv, dv), rs));
            continue;
        }
        let (sn, dn) = (r::layer_tag(l, &sv), r::layer_tag(l, &dv));
        head.extend(r::tl(&format!("{sn}>{dn}"), x0, y + cell / 2.0 - 0.42 * label_h, 0.85 * label_h));
        let cs = colour_in(l, &sv).unwrap_or_else(|| "black".into());
        let cd = colour_in(l, &dv).unwrap_or_else(|| "black".into());
        let (mut hs, mut ss): (Vec<Poly>, Vec<Poly>) = (Vec::new(), Vec::new());
        for (i, x) in rs.iter().enumerate() {
            let cx = gx0 + (i % per) as f64 * cell * 1.25;
            let cy = y + (i / per) as f64 * cell * 1.35;
            let (h1, s1) = pictogram(&x.outcome, cx, cy, cell);
            hs.extend(h1);
            ss.extend(s1);
        }
        out.extend(r::inks(ss, pen, &cs));
        out.extend(r::inks(hs, pen, &cd));
        let cnt: Vec<String> = r::CROSS_OUTCOMES.iter().map(|o| {
            let c = count_of(&rs, o);
            if c > 0 { c.to_string() } else { "-".into() }
        }).collect();
        head.extend(r::text(&cnt.join(" "), x0 + w, y + cell / 2.0 - 0.38 * label_h, 0.75 * label_h, Anchor::Right));
        y += rh + 0.5 * cell;
    }
    // `folded = [row] + folded` for each skipped row: the last skipped comes first
    fold_front.reverse();
    fold_front.extend(folded.drain(..));
    let folded = fold_front;
    if !folded.is_empty() {
        let n: usize = folded.iter().map(|e| e.1.len()).sum();
        head.extend(r::tl(&format!("+{} PAIRS / {n} CROSSINGS NOT LISTED", folded.len()), x0, y, 0.75 * label_h));
    }
    let ky = y0 + h - 4.2 * label_h;
    rules.push(r::rule(x0, ky - 1.2 * label_h, x0 + w, ky - 1.2 * label_h));
    let mut kx = x0;
    let kc = cell * 0.9;
    let mut key_lines: Vec<Poly> = Vec::new();
    for o in r::CROSS_OUTCOMES {
        let (h1, s1) = pictogram(o, kx, ky, kc);
        key_lines.extend(h1);
        key_lines.extend(s1);
        let lab = format!("{} {}", r::out_short(o).unwrap(), count_of(recs, o));
        head.extend(r::tl(&lab, kx + kc + 1.0, ky + kc / 2.0 - 0.35 * label_h, 0.7 * label_h));
        kx += kc + 2.5 + r::text_w(&lab, 0.7 * label_h);
    }
    head.extend(r::tl("COUNTS IN ORDER: UNDER OVER THROUGH STOP SYMPATHY - THE LATER LINE ACROSS", x0, ky + kc + 1.2, 0.6 * label_h));
    rules.extend(head);
    rules.extend(key_lines);
    out.extend(r::inks(rules, pen, "black"));
    out
}

// ---------------------------------------------------------------------------
// mdoc_ledger
// ---------------------------------------------------------------------------

const MHEAD: [&str; 8] = ["NO", "REL", "KIND", "WHO HEARD WHOM", "HOW", "N", "STEP", "WHERE"];
const MCOLX: [f64; 8] = [0.0, 0.045, 0.11, 0.24, 0.50, 0.70, 0.76, 0.82];

struct LRow {
    relation: String,
    kind: String,
    src: Value,
    dst: String,
    step: Option<i64>,
    outcomes: Vec<(String, i64)>,
    at: Vec<Pt>,
}

fn rows_of(s: &Sheet) -> Vec<LRow> {
    let mut rows: Vec<LRow> = Vec::new();
    for e in s.pr.log {
        let (rel, src, dst) = (r::vs(&e["relation"]), r::vs(&e["src"]), r::vs(&e["dst"]));
        let i = match rows.iter().position(|x| x.relation == rel && x.src == src.as_str() && x.dst == dst) {
            Some(i) => i,
            None => {
                rows.push(LRow { relation: rel, kind: r::vs(&e["kind"]), src: Value::from(src), dst, step: e.get("step").and_then(Value::as_i64),
                                 outcomes: Vec::new(), at: Vec::new() });
                rows.len() - 1
            }
        };
        let o = r::vs(&e["outcome"]);
        match rows[i].outcomes.iter_mut().find(|x| x.0 == o) {
            Some(x) => x.1 += 1,
            None => rows[i].outcomes.push((o, 1)),
        }
        if let Some(at) = e.get("at").filter(|v| super::synth::truthy(v)).and_then(r::pt_of) {
            rows[i].at.push(at);
        }
    }
    let heard: Vec<String> = rows.iter().map(|x| x.relation.clone()).collect();
    for wr in written_rels(s) {
        let rid = r::vs(&wr["id"]);
        if !heard.contains(&rid) {
            rows.push(LRow { relation: rid, kind: r::vs(&wr["kind"]), src: wr["src"].clone(), dst: r::vs(&wr["dst"]), step: None,
                             outcomes: vec![("nothing".into(), 1)], at: Vec::new() });
        }
    }
    rows
}

fn how(outcomes: &[(String, i64)], nchar: i64) -> String {
    if outcomes.iter().all(|o| o.0 == "silent") {
        return "SILENT".into();
    }
    if outcomes.iter().all(|o| o.0 == "nothing") {
        return "NOTHING MET".into();
    }
    let mut so = outcomes.to_vec();
    so.sort_by(|a, b| b.1.cmp(&a.1).then(a.0.cmp(&b.0)));
    let parts: Vec<String> = so.iter().map(|(k, v)| format!("{v} {}", r::out_short(k).map(str::to_string).unwrap_or_else(|| k.clone()).to_uppercase()))
        .collect();
    let mut st = String::new();
    for (i, p) in parts.iter().enumerate() {
        let nx = format!("{st} {p}").trim().to_string();
        let room = nchar - if i + 1 < parts.len() { 2 } else { 0 };
        if nx.chars().count() as i64 > room {
            return if !st.is_empty() { format!("{st} +").trim().to_string() } else { py_prefix(p, nchar) };
        }
        st = nx;
    }
    st
}

pub fn mdoc_ledger(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (max_rows, drawn_by, straight, amount, label_h, pen, ink, dots) =
        (pi(p, "max_rows") as usize, ps(p, "drawn_by"), ps(p, "straight"), pf(p, "amount"), pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"),
         ps(p, "dots"));
    let mut rows = rows_of(s);
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let (x0, y0, w, h) = (x0 + pad, y0 + pad, w - 2.0 * pad, h - 2.0 * pad);
    if rows.is_empty() {
        let mut q = r::tl("RELATIONS", x0, y0, label_h);
        q.extend(r::tl("NO SCORE ON THIS SHEET - NOTHING TO LEDGER", x0, y0 + 2.0 * label_h, 0.7 * label_h));
        return Ok(r::inks(q, pen, ink));
    }
    let l = layers(s);
    let more: Option<Vec<LRow>> = (rows.len() > max_rows).then(|| rows.split_off(max_rows - 1));
    let nrow = rows.len() + more.is_some() as usize;
    let rh = pyfloat::min(h / (nrow as f64 + 3.2), 4.2 * label_h);
    let th = pyfloat::min(label_h, 0.42 * rh);
    let (mut letters, mut rules, mut dot_polys, mut maps): (Vec<Poly>, Vec<Poly>, Vec<(Poly, String)>, Vec<Poly>) =
        (Vec::new(), Vec::new(), Vec::new(), Vec::new());
    letters.extend(r::tl("RELATIONS AS PLAYED", x0, y0, th));
    let yh0 = y0 + 1.7 * th;
    for (j, t) in MHEAD.iter().enumerate() {
        letters.extend(r::tl(t, x0 + MCOLX[j] * w, yh0, 0.8 * th));
    }
    let yh = yh0 + 1.6 * th;
    rules.push(r::rule(x0, yh, x0 + w, yh));
    let fr = s.pr.rec["frame"].as_array().unwrap();
    let (fw, fh) = (fr[0].as_f64().unwrap(), fr[1].as_f64().unwrap());
    let how_chars = (((MCOLX[5] - MCOLX[4]) * w - 2.5) / (0.75 * th)) as i64;
    let who_chars = (((MCOLX[4] - MCOLX[3]) * w - 1.0) / (0.75 * th)) as i64;
    let tag = |v: &Value| -> Result<String, DevErr> { Ok(r::layer_tag(&l, &rel_id(v, "src")?)) };
    for i in 0..nrow {
        let yt = yh + 0.5 * th + i as f64 * rh;
        let Some(x) = rows.get(i) else {
            let mv = more.as_ref().unwrap();
            let n: i64 = mv.iter().map(|x| x.outcomes.iter().map(|o| o.1).sum::<i64>()).sum();
            letters.extend(r::tl(&format!("{:02}", i + 1), x0, yt, th));
            letters.extend(r::tl(&format!("+{} MORE ROWS / {n} EVENTS", mv.len()), x0 + MCOLX[1] * w, yt, th));
            continue;
        };
        let n: i64 = x.outcomes.iter().filter(|o| o.0 != "silent" && o.0 != "nothing").map(|o| o.1).sum();
        let who = if x.src != "*" {
            format!("{}>{}", tag(&x.src)?, r::layer_tag(&l, &x.dst))
        } else {
            format!("ALL>{}", r::layer_tag(&l, &x.dst))
        };
        let cells = [format!("{:02}", i + 1), x.relation.chars().take(4).collect(), x.kind.chars().take(9).collect(), py_prefix(&who, who_chars),
                     how(&x.outcomes, how_chars), if n != 0 { n.to_string() } else { "-".into() },
                     x.step.map(|st| (st + 1).to_string()).unwrap_or_else(|| "-".into())];
        for (j, c) in cells.iter().enumerate() {
            letters.extend(r::tl(&c.to_uppercase(), x0 + MCOLX[j] * w, yt, th));
        }
        let mh = pyfloat::min(rh * 0.82, 0.18 * w * fh / fw);
        let mw = mh * fw / fh;
        let (mx, my) = (x0 + MCOLX[7] * w, yt - 0.15 * rh + 0.1 * th);
        maps.push(vec![(mx, my), (mx + mw, my), (mx + mw, my + mh), (mx, my + mh), (mx, my)]);
        let col = if dots == "source" { colour_in(&l, &x.dst).unwrap_or_else(|| "black".into()) } else { dots.to_string() };
        for a in &x.at {
            let (px, py) = (mx + a.0 / fw * mw, my + a.1 / fh * mh);
            dot_polys.push((r::circle((px, py), pyfloat::max(0.2, 0.015 * mw), 6), col.clone()));
        }
        if i + 1 < nrow {
            let yr = yt + rh - 0.45 * th;
            rules.push(r::rule(x0 + MCOLX[1] * w, yr, x0 + (MCOLX[7] - 0.015) * w, yr));
        }
    }
    let yb = yh + 0.5 * th + nrow as f64 * rh - 0.2 * th;
    rules.push(r::rule(x0, yb, x0 + w, yb));
    rules.extend(letters);
    let mut polys = drawn(dctx, s, rules, th, drawn_by, straight, amount)?;
    polys.extend(maps);
    let mut out = r::inks(polys, pen, ink);
    for (q, c) in dot_polys {
        out.extend(r::inks(vec![q], pen, &c));
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// mdoc_sympathy
// ---------------------------------------------------------------------------

struct Stretch {
    src: String,
    dst: String,
    points: Vec<Pt>,
    ghost: Vec<Pt>,
    d: Vec<f64>,
    core: Vec<bool>,
    max: f64,
}

/// `_bridged(marks)`: the layer's lines with breaks of 8 mm or less between consecutive pieces closed.
fn bridged(marks: &[M]) -> Vec<Vec<Pt>> {
    let mut out: Vec<Vec<Pt>> = Vec::new();
    for m in marks {
        let p = &m.points;
        if let Some(last) = out.last_mut() {
            let e = last[last.len() - 1];
            if r::norm((e.0 - p[0].0, e.1 - p[0].1)) <= 8.0 {
                last.extend(p.iter().copied());
                continue;
            }
        }
        out.push(p.clone());
    }
    out
}

fn stretches(s: &Sheet) -> Result<(Vec<Stretch>, &'static str), DevErr> {
    let evs: Vec<&Map<String, Value>> = s.pr.log.iter().filter(|e| e["outcome"] == "sympathy" && e.get("at").is_some_and(super::synth::truthy)).collect();
    if evs.is_empty() {
        return Ok((Vec::new(), "NO SYMPATHY IN THIS SCORE"));
    }
    let eps = 0.03;
    let mut out = Vec::new();
    let played_l = layers(s);
    let mut rids: Vec<String> = evs.iter().map(|e| r::vs(&e["relation"])).collect();
    rids.sort();
    rids.dedup();
    for rid in rids {
        let mine: Vec<&&Map<String, Value>> = evs.iter().filter(|e| r::vs(&e["relation"]) == rid).collect();
        let (cf_marks, _) = super::synth::replay(s.pr.rec, s.pr.lib, &|rel: &Value| r::vs(&rel["id"]) != rid)?;
        let cf_l = r::layers_of(&cf_marks, &s.played.layers);
        let mut dsts: Vec<String> = mine.iter().map(|e| r::vs(&e["dst"])).collect();
        dsts.sort();
        dsts.dedup();
        for dst in dsts {
            let (Some(pl), Some(cl)) = (r::find(&played_l, &dst), r::find(&cf_l, &dst)) else { continue };
            let ghost_polys = bridged(&cl.marks);
            let of_dst: Vec<&&&Map<String, Value>> = mine.iter().filter(|e| r::vs(&e["dst"]) == dst).collect();
            let ats: Vec<Pt> = of_dst.iter().map(|e| r::pt_of(&e["at"]).unwrap()).collect();
            let mut reach = f64::NEG_INFINITY;
            let mut first = true;
            for e in &of_dst {
                if let Some(sv) = e.get("s").and_then(Value::as_array).filter(|a| !a.is_empty()) {
                    let v = (sv[1].as_f64().unwrap() - sv[0].as_f64().unwrap()).abs() / 2.0;
                    reach = if first { v } else { pyfloat::max(reach, v) };
                    first = false;
                }
            }
            reach = if first { 3.0 } else { pyfloat::max(reach, 3.0) };
            // _near: the unheard lines every 0.04 mm, searched with a k-d tree
            let dense_q: Vec<Pt> = ghost_polys.iter().filter(|q| q.len() >= 2).flat_map(|q| dense(q, 0.04)).collect();
            let tree = (!dense_q.is_empty()).then(|| Nn::new(&dense_q, nn_cell(&dense_q)));
            for m in &pl.marks {
                let p = dense(&m.points, 0.3);
                if p.len() < 3 {
                    continue;
                }
                let (d, nearp): (Vec<f64>, Vec<Pt>) = match &tree {
                    Some(t) => p.iter().map(|z| {
                        let (dd, j) = t.query(*z);
                        (dd, dense_q[j])
                    }).unzip(),
                    None => (vec![f64::INFINITY; p.len()], p.clone()),
                };
                let mut on: Vec<bool> = d.iter().map(|&x| x > eps).collect();
                let hole = (2.0f64 / 0.3) as usize;
                let n = on.len();
                let mut i = 0;
                while i < n {
                    if !on[i] {
                        let mut j = i;
                        while j < n && !on[j] {
                            j += 1;
                        }
                        if 0 < i && j < n && j - i < hole {
                            for x in &mut on[i..j] {
                                *x = true;
                            }
                        }
                        i = j;
                    } else {
                        i += 1;
                    }
                }
                let mut i = 0;
                while i < p.len() {
                    if !on[i] {
                        i += 1;
                        continue;
                    }
                    let mut j = i;
                    while j < p.len() && on[j] {
                        j += 1;
                    }
                    let seg = &p[i..j];
                    let mut dist_at = f64::INFINITY;
                    for z in seg {
                        for a in &ats {
                            let (dx, dy) = (z.0 - a.0, z.1 - a.1);
                            dist_at = super::regime::minimum(dist_at, (dx * dx + dy * dy).sqrt());
                        }
                    }
                    let dmax_ij = d[i..j].iter().fold(f64::NEG_INFINITY, |a, &v| super::regime::maximum(a, v));
                    if j - i >= 3 && dist_at <= reach + 2.0 && dmax_ij >= 2.0 * eps {
                        let mut am = 0;
                        for (q, &v) in d[i..j].iter().enumerate() {
                            if v > d[i + am] {
                                am = q;
                            }
                        }
                        let zz = seg[am];
                        let mut k = 0;
                        let mut kd = f64::INFINITY;
                        for (q, a) in ats.iter().enumerate() {
                            let (dx, dy) = (a.0 - zz.0, a.1 - zz.1);
                            let v = (dx * dx + dy * dy).sqrt();
                            if v < kd {
                                kd = v;
                                k = q;
                            }
                        }
                        let e = of_dst[k];
                        let n_pad = (3.0f64 / 0.3) as usize;
                        let (a, b) = (i.saturating_sub(n_pad), (j + n_pad).min(p.len()));
                        let mut core = vec![false; b - a];
                        for x in &mut core[i - a..j - a] {
                            *x = true;
                        }
                        out.push(Stretch { src: r::vs(&e["src"]), dst: dst.clone(), points: p[a..b].to_vec(), ghost: nearp[a..b].to_vec(),
                                           d: d[a..b].to_vec(), core, max: dmax_ij });
                    }
                    i = j;
                }
            }
        }
    }
    if out.is_empty() {
        return Ok((out, "SYMPATHY LOGGED BUT NO LINE MOVED"));
    }
    Ok((out, ""))
}

pub fn mdoc_sympathy(dctx: &DCtx, s: &Sheet, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let (style, hug, gain, ghost, max_items, label_h, pen, ink) =
        (ps(p, "style"), pf(p, "hug"), pf(p, "gain"), pb(p, "ghost"), pi(p, "max_items") as usize, pf(p, "label_h"), pf(p, "pen"), ps(p, "ink"));
    let (items, why) = stretches(s)?;
    let style = if style == "auto" { if dctx.place == "over" || dctx.place == "under" { "trace" } else { "specimens" } } else { style };
    let l = layers(s);
    let ink = if ink != "source" { r::free_ink(s, ink) } else { ink.to_string() };
    let note_ink = if ink == "source" { "black".to_string() } else { ink.clone() };
    if items.is_empty() {
        if style == "trace" {
            return Ok(r::inks(r::free_corner(s, dctx.region, why, 0.8 * label_h), pen, &note_ink));
        }
        let [x0, y0, _, _] = dctx.region;
        let mut q = r::tl("SYMPATHY", x0 + 5.0, y0 + 5.0, label_h);
        q.extend(r::tl(why, x0 + 5.0, y0 + 5.0 + 2.0 * label_h, 0.7 * label_h));
        return Ok(r::inks(q, pen, "black"));
    }
    if style == "trace" {
        let mut out = Vec::new();
        for it in &items {
            let q: Vec<Pt> = it.points.iter().zip(&it.core).filter(|(_, &c)| c).map(|(z, _)| *z).collect();
            let dc: Vec<f64> = it.d.iter().zip(&it.core).filter(|(_, &c)| c).map(|(v, _)| *v).collect();
            let gc: Vec<Pt> = it.ghost.iter().zip(&it.core).filter(|(_, &c)| c).map(|(z, _)| *z).collect();
            let dd = gaussian_filter1d(&dc, 5.0, Mode::Nearest);
            let n = unit_normals(&q);
            let dots: Vec<f64> = gc.iter().zip(&q).zip(&n).map(|((g, z), nn)| (g.0 - z.0) * nn.0 + (g.1 - z.1) * nn.1).collect();
            let side = if npmath::sum(&dots) > 0.0 { -1.0 } else { 1.0 };
            let tr: Poly = q.iter().zip(&n).zip(&dd).map(|((z, nn), &v)| {
                let k = hug + gain * v;
                (z.0 + side * nn.0 * k, z.1 + side * nn.1 * k)
            }).collect();
            let (q0, qn, n0, nn) = (q[0], q[q.len() - 1], n[0], n[n.len() - 1]);
            let ends = [vec![(q0.0 + side * n0.0 * 0.4 * hug, q0.1 + side * n0.1 * 0.4 * hug), tr[0]],
                        vec![(qn.0 + side * nn.0 * 0.4 * hug, qn.1 + side * nn.1 * 0.4 * hug), tr[tr.len() - 1]]];
            let col = if ink == "source" { colour_in(&l, &it.dst).unwrap_or_else(|| ink.clone()) } else { ink.clone() };
            let mut polys = vec![tr];
            polys.extend(ends);
            if ghost {
                polys.extend(r::dashed_poly(&gc, 0.5, 0.5));
            }
            out.extend(r::inks(polys, pen, &col));
        }
        let mut most = f64::NEG_INFINITY;
        for it in &items {
            most = pyfloat::max(most, it.max);
        }
        let msg = format!("SYMPATHY: {} STRETCHES / MOST {most:.2} MM / TRACE X{}", items.len(), r::g(gain));
        out.extend(r::inks(r::free_corner(s, dctx.region, &msg, 0.8 * label_h), pen, &note_ink));
        return Ok(out);
    }
    // specimens
    let [x0, y0, w, h] = dctx.region;
    let pad = pad_of(w, h, 3.0, 0.04, 8.0);
    let (x0, y0, w, h) = (x0 + pad, y0 + pad, w - 2.0 * pad, h - 2.0 * pad);
    let mut sorted: Vec<&Stretch> = items.iter().collect();
    sorted.sort_by(|a, b| (-a.max).total_cmp(&(-b.max)));
    let shown = &sorted[..max_items.min(sorted.len())];
    let mut head = r::tl("SYMPATHY", x0, y0, label_h);
    head.extend(r::tl(&format!("{} STRETCHES MOVED / AGAINST A REPLAY WITHOUT THE RELATION", items.len()), x0, y0 + 1.6 * label_h, 0.7 * label_h));
    let top = y0 + 3.6 * label_h;
    let rows = shown.len();
    let rh = (h - (top - y0)) / rows.max(1) as f64;
    let mut dmax = f64::NEG_INFINITY;
    for it in shown {
        dmax = pyfloat::max(dmax, it.max);
    }
    let mut out = Vec::new();
    let mut blk: Vec<Poly> = Vec::new();
    for (k, it) in shown.iter().enumerate() {
        let yr = top + k as f64 * rh;
        let col = colour_in(&l, &it.dst).unwrap_or_else(|| "black".into());
        blk.extend(r::tl(&format!("{} HEARS {}", r::layer_tag(&l, &it.dst), r::layer_tag(&l, &it.src)), x0, yr, 0.75 * label_h));
        blk.extend(r::text(&format!("{:.2} MM", it.max), x0 + w, yr, 0.75 * label_h, Anchor::Right));
        let (pp, gg) = (&it.points, &it.ghost);
        let a = pp[0];
        let v = (pp[pp.len() - 1].0 - pp[0].0, pp[pp.len() - 1].1 - pp[0].1);
        let ang = if npmath::hypot(v.0, v.1) > 1e-9 { v.1.atan2(v.0) } else { 0.0 };
        let rel = |q: &[Pt]| -> Vec<Pt> { q.iter().map(|z| (z.0 - a.0, z.1 - a.1)).collect() };
        let p_ = super::kitmods::rot(&rel(pp), -ang);
        let g_ = super::kitmods::rot(&rel(gg), -ang);
        let bx = [x0, yr + 1.4 * label_h, 0.58 * w, rh - 2.4 * label_h];
        let (k_, off) = r::fit_into(&[&p_, &g_], bx, 0.5);
        out.extend(r::inks(vec![r::place(&p_, k_, off)], pyfloat::max(pen, 0.2), &col));
        blk.extend(r::dashed_poly(&r::place(&g_, k_, off), 0.5, 0.45));
        let sx = r::arcl(pp);
        let (gx0, gw) = (x0 + 0.64 * w, 0.36 * w);
        let gy1 = yr + rh - 1.2 * label_h;
        let gh = rh - 3.0 * label_h;
        let last = pyfloat::max(sx[sx.len() - 1], 1e-9);
        let dm = pyfloat::max(dmax, 1e-9);
        let line: Poly = sx.iter().zip(&it.d).map(|(&x, &dv)| (gx0 + x / last * gw, gy1 - dv / dm * gh)).collect();
        blk.push(r::rule(gx0, gy1, gx0 + gw, gy1));
        out.extend(r::inks(vec![line], pen, &col));
    }
    if items.len() > shown.len() {
        blk.extend(r::tl(&format!("+{} SMALLER", items.len() - shown.len()), x0, y0 + h - label_h, 0.7 * label_h));
    }
    blk.extend(head);
    out.extend(r::inks(blk, pen, "black"));
    Ok(out)
}
