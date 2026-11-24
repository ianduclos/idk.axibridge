//! The process devices' shared readers (Synthesis slice D2): `devices_meas_read` (units, who spoke each
//! line, the score) and `devices_mdoc_read` (layers in drawing order, crossings from the log or the
//! geometry, the small drawing helpers), over a played Synthesis sheet.
//!
//! On a Synthesis sheet the played score is always there (`_synth.played_score`: version 2, its event
//! log, the written score), so the readers' v1 branches (a score derived from a ccolour / cimpro
//! arranger's own log) never run: no arranger Rust plays writes those logs (a ccolour composer is not
//! ported, and cimpro is not in the kit). What a reader needs that Rust's marks did not carry before:
//! `voice_id` (`Part.voice` stamps it: `Meta::voice_id`), the river stems a run loaded
//! (`FrozenLibrary::used_stems`, `sheet.meta["library"]`'s river stems) and the played score itself
//! ([`Played`], built here from the validated score and the log exactly as `played_score` does).
//!
//! Two readings need what Rust's sealed composers do not keep: a sealed `listen` composer's inner
//! score (its marks name their inner layer) and a sealed `arch` composer's plan (object -> hand).
//! `mdoc_provenance` answers "not ported" when it reaches either.

use std::collections::HashMap;
use std::sync::Arc;

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::devices::{DCtx, DInk, DevErr, DevSheet};
use super::kit::{Mark, Tag};
use super::kitmeasure::{text as vd_text, text_width, Anchor};
use super::kitnib::length as poly_length;
use super::library::FrozenLibrary;
use super::nprandom::{Rng, SeedItem};
use super::npmath;

pub type Poly = Vec<Pt>;
pub type M = Arc<Mark>;

/// What a process device reads besides the geometry.
pub struct Process<'a> {
    pub lib: &'a FrozenLibrary,
    /// the validated score (`written` is this less `parts`)
    pub rec: &'a Map<String, Value>,
    pub log: &'a [Map<String, Value>],
    /// (part, colour name) per sheet ink, parallel to `DevSheet::inks`
    pub ink_info: Vec<(usize, String)>,
    /// the river stems the run loaded, sorted
    pub stems: Vec<String>,
    /// score layer id -> its sealed composer's arranger id
    pub sealed: HashMap<String, String>,
}

pub fn run_process(id: &str, dctx: &DCtx, sheet: &DevSheet, pr: &Process, p: &Map<String, Value>) -> Result<Vec<DInk>, DevErr> {
    let s = Sheet::new(sheet, pr);
    match id {
        "meas_air" => super::devmeas::meas_air(dctx, &s, p),
        "meas_ledger" => super::devmeas::meas_ledger(dctx, &s, p),
        "meas_arcs" => super::devmeas::meas_arcs(dctx, &s, p),
        "meas_inventory" => super::devmeas::meas_inventory(dctx, &s, p),
        "meas_stations" => super::devmeas::meas_stations(dctx, &s, p),
        "meas_turning" => super::devmeas::meas_turning(dctx, &s, p),
        "meas_roll" => super::devmeas::meas_roll(dctx, &s, p),
        "mdoc_staff" => super::devmdoc::mdoc_staff(dctx, &s, p),
        "mdoc_unheard" => super::devmdoc::mdoc_unheard(dctx, &s, p),
        "mdoc_provenance" => super::devmdoc::mdoc_provenance(dctx, &s, p),
        "mdoc_census" => super::devmdoc::mdoc_census(dctx, &s, p),
        "mdoc_ledger" => super::devmdoc::mdoc_ledger(dctx, &s, p),
        "mdoc_sympathy" => super::devmdoc::mdoc_sympathy(dctx, &s, p),
        other => Err(DevErr::Other(format!("measuring device {other:?} is not ported"))),
    }
}

/// `dctx.rng(*tags)`: `default_rng([tag(seed), tag("device"), tag(device), *tags])`.
pub fn drng(dctx: &DCtx, tags: &[Tag]) -> Rng {
    let mut items = vec![SeedItem::Int(dctx.seed as u128), SeedItem::Int(super::kit::tag(Tag::Str("device"))),
                         SeedItem::Int(super::kit::tag(Tag::Str(&dctx.device)))];
    items.extend(tags.iter().map(|&t| SeedItem::Int(super::kit::tag(t))));
    Rng::from_items(&items)
}

// ---------------------------------------------------------------------------
// the sheet as the readers see it
// ---------------------------------------------------------------------------

/// A played sheet: its marks, inks, the played score and what the run used.
pub struct Sheet<'a> {
    pub frame: [f64; 2],
    pub marks: &'a [M],
    pub inks: Vec<&'a super::kit::Ink>,
    pub pr: &'a Process<'a>,
    pub played: Played,
}

impl<'a> Sheet<'a> {
    pub fn new(ds: &DevSheet<'a>, pr: &'a Process<'a>) -> Sheet<'a> {
        Sheet { frame: ds.frame, marks: ds.marks, inks: ds.inks.clone(), pr, played: played_score(pr.rec, pr.log, &pr.sealed) }
    }
}

// ---------------------------------------------------------------------------
// mark meta: `{**kit meta, **score tags}`
// ---------------------------------------------------------------------------

fn syn(m: &Mark) -> Option<&Map<String, Value>> {
    m.meta.syn.as_deref()
}

/// `m.meta.get(k)` as a string (a present non-string value reads as None).
pub fn mstr(m: &Mark, k: &str) -> Option<String> {
    if let Some(v) = syn(m).and_then(|s| s.get(k)) {
        return v.as_str().map(str::to_string);
    }
    let t = &m.meta;
    match k {
        "ink" => t.ink.map(str::to_string),
        "voice_id" => t.voice_id.map(str::to_string),
        "of_role" => t.of_role.map(str::to_string),
        _ => None,
    }
}

/// `m.meta.get(k)` is truthy (a string key).
fn mtruthy_str(m: &Mark, k: &str) -> Option<String> {
    mstr(m, k).filter(|s| !s.is_empty())
}

/// `float(m.meta.get("pen", 0.0) or 0.0)`.
pub fn mpen(m: &Mark) -> f64 {
    if let Some(v) = syn(m).and_then(|s| s.get("pen")) {
        return v.as_f64().unwrap_or(0.0);
    }
    m.meta.pen.unwrap_or(0.0)
}

/// `int(m.meta.get("part", 0) or 0)`.
pub fn mpart(m: &Mark) -> i64 {
    match syn(m).and_then(|s| s.get("part")) {
        Some(v) => v.as_i64().or_else(|| v.as_f64().map(|x| x as i64)).unwrap_or(0),
        None => m.part as i64,
    }
}

/// `m.meta.get("voices")` (None when absent or empty).
pub fn mvoices(m: &Mark) -> Option<Vec<String>> {
    if let Some(v) = syn(m).and_then(|s| s.get("voices")) {
        let a = v.as_array()?;
        return (!a.is_empty()).then(|| a.iter().map(|x| x.as_str().map(str::to_string).unwrap_or_else(|| x.to_string())).collect());
    }
    m.meta.voices.as_ref().filter(|v| !v.is_empty()).map(|v| v.as_ref().clone())
}

pub fn mlen(m: &Mark) -> f64 {
    poly_length(&m.points)
}

/// `m.channels[name]`, if written.
pub fn mchan<'m>(m: &'m Mark, name: &str) -> Option<&'m Vec<f64>> {
    if name == "age" {
        return m.age.as_ref();
    }
    m.ch.get(name)
}

// ---------------------------------------------------------------------------
// the played score (`_synth.played_score`)
// ---------------------------------------------------------------------------

pub struct PLayer {
    pub id: String,
    pub role: String,
    pub technique: String,
    pub pen: Value,
    pub label: String,
    /// a sealed composer that noted its own score (`inner`)
    pub inner: bool,
}

pub struct PRel {
    pub kind: String,
    pub src: String,
    pub dst: String,
    pub relation: String,
    pub at: Option<Pt>,
    pub s: Option<Value>,
    pub note: String,
}

pub struct Played {
    pub layers: Vec<PLayer>,
    pub relations: Vec<PRel>,
}

/// `_synth._technique(L)`.
pub fn technique(l: &Value) -> String {
    if let Some(p) = l.get("part") {
        return p["voice"]["id"].as_str().unwrap_or("").to_string();
    }
    if l.get("lines").is_some() {
        return "lines".into();
    }
    match l.get("composer") {
        None => "relations".into(),
        Some(c) => match &c["arranger"] {
            Value::Object(a) => a["id"].as_str().unwrap_or("").to_string(),
            v => v.as_str().map(str::to_string).unwrap_or_else(|| v.to_string()),
        },
    }
}

fn played_score(rec: &Map<String, Value>, log: &[Map<String, Value>], sealed: &HashMap<String, String>) -> Played {
    let layers = rec["layers"].as_array().unwrap().iter().map(|l| {
        let id = l["id"].as_str().unwrap().to_string();
        // arch and listen note their score (`ctx.note("score")`) on every run
        let inner = sealed.get(&id).is_some_and(|a| a == "arch" || a == "listen");
        PLayer { role: l["role"].as_str().unwrap_or("").to_string(), technique: technique(l), pen: l["pen"].clone(),
                 label: l.get("label").and_then(Value::as_str).unwrap_or("").to_string(), inner, id }
    }).collect();
    // relations: one per (relation, src, dst), in first-event order
    let mut agg: Vec<((String, String, String), String, Vec<(String, i64)>, Vec<Pt>, Option<Value>)> = Vec::new();
    for ev in log {
        let o = ev["outcome"].as_str().unwrap_or("");
        if o == "silent" || o == "spent" {
            continue;
        }
        let key = (vs(&ev["relation"]), vs(&ev["src"]), vs(&ev["dst"]));
        let i = match agg.iter().position(|a| a.0 == key) {
            Some(i) => i,
            None => {
                agg.push((key, vs(&ev["kind"]), Vec::new(), Vec::new(), ev.get("s").cloned().filter(|v| !v.is_null())));
                agg.len() - 1
            }
        };
        let a = &mut agg[i];
        match a.2.iter_mut().find(|(k, _)| k == o) {
            Some(e) => e.1 += 1,
            None => a.2.push((o.to_string(), 1)),
        }
        if let Some(at) = ev.get("at").and_then(pt_of) {
            a.3.push(at);
        }
    }
    let relations = agg.into_iter().map(|((relation, src, dst), kind, outcomes, ats, s)| {
        let at = (!ats.is_empty()).then(|| {
            // np.mean(at, axis=0): a left fold down each column
            let (mut x, mut y) = (0.0, 0.0);
            for p in &ats {
                x += p.0;
                y += p.1;
            }
            let n = ats.len() as f64;
            (pyfloat::round_ndigits(x / n, 2), pyfloat::round_ndigits(y / n, 2))
        });
        let n: i64 = outcomes.iter().map(|o| o.1).sum();
        let mut so = outcomes.clone();
        so.sort_by(|a, b| a.0.cmp(&b.0));
        let note = format!("{n} event(s): {}", so.iter().map(|(k, v)| format!("{k} {v}")).collect::<Vec<_>>().join(", "));
        PRel { kind, src, dst, relation, at, s, note }
    }).collect();
    Played { layers, relations }
}

pub fn vs(v: &Value) -> String {
    v.as_str().map(str::to_string).unwrap_or_else(|| if v.is_null() { "None".into() } else { v.to_string() })
}

pub fn pt_of(v: &Value) -> Option<Pt> {
    let a = v.as_array()?;
    (a.len() >= 2).then(|| (a[0].as_f64().unwrap_or(f64::NAN), a[1].as_f64().unwrap_or(f64::NAN)))
}

// ---------------------------------------------------------------------------
// small drawing helpers (devices_meas_read)
// ---------------------------------------------------------------------------

pub fn text(s: &str, x: f64, y: f64, h: f64, anchor: Anchor) -> Vec<Poly> {
    vd_text(s, x, y, h, anchor)
}

pub fn tl(s: &str, x: f64, y: f64, h: f64) -> Vec<Poly> {
    vd_text(s, x, y, h, Anchor::Left)
}

pub fn text_w(s: &str, h: f64) -> f64 {
    text_width(s, h)
}

pub fn rule(x0: f64, y0: f64, x1: f64, y1: f64) -> Poly {
    vec![(x0, y0), (x1, y1)]
}

/// `circle(c, r, n=16)`.
pub fn circle(c: Pt, r: f64, n: usize) -> Poly {
    npmath::linspace(0.0, 2.0 * std::f64::consts::PI, n + 1).into_iter()
        .map(|t| (c.0 + r * pyfloat::cos(t), c.1 + r * pyfloat::sin(t))).collect()
}

/// `str[:n].upper()`.
pub fn up(s: &str, n: usize) -> String {
    s.chars().take(n).collect::<String>().to_uppercase()
}

/// `short(hid, n)`: a hand id as a short label (trail_miner -> MINER).
pub fn short(hid: &str, n: usize) -> String {
    let mut h: String = hid.to_string();
    if h.contains(':') {
        let bits: Vec<&str> = h.split(':').filter(|b| !b.is_empty()).collect();
        h = if bits.len() > 1 { bits[1].to_string() } else { bits.first().map(|s| s.to_string()).unwrap_or_default() };
    }
    for pre in ["dancer_", "dance_", "mime_", "trail_", "river_", "fly_"] {
        if h.starts_with(pre) && h.chars().count() > pre.len() {
            h = h[pre.len()..].to_string();
            break;
        }
    }
    h = h.replace("grwl_far_", "").replace('_', "");
    up(&h, n)
}

fn allclose(a: Pt, b: Pt) -> bool {
    let c = |x: f64, y: f64| (x - y).abs() <= 1e-8 + 1e-5 * y.abs();
    c(a.0, b.0) && c(a.1, b.1)
}

/// `inks(polys, pen=, colour=)`: every finite polyline of 2 or more points.
pub fn inks(polys: Vec<Poly>, pen: f64, colour: &str) -> Vec<DInk> {
    polys.into_iter().filter(|p| p.len() >= 2 && p.iter().all(|q| q.0.is_finite() && q.1.is_finite())).map(|p| {
        let closed = p.len() >= 4 && allclose(p[0], p[p.len() - 1]);
        DInk { points: p, closed, pen, colour: colour.to_string() }
    }).collect()
}

/// `fit_into(polys, box, pad=, align="centre")`: (k, offset).
pub fn fit_into(polys: &[&[Pt]], bx: [f64; 4], pad: f64) -> (f64, Pt) {
    let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
    for p in polys {
        for &(x, y) in p.iter() {
            lo = (super::regime::minimum(lo.0, x), super::regime::minimum(lo.1, y));
            hi = (super::regime::maximum(hi.0, x), super::regime::maximum(hi.1, y));
        }
    }
    let ext = (super::regime::maximum(hi.0 - lo.0, 1e-9), super::regime::maximum(hi.1 - lo.1, 1e-9));
    let [x0, y0, w, h] = bx;
    let k = pyfloat::min((w - 2.0 * pad) / ext.0, (h - 2.0 * pad) / ext.1);
    let off = ((x0 + w / 2.0) - (lo.0 + hi.0) / 2.0 * k, (y0 + h / 2.0) - (lo.1 + hi.1) / 2.0 * k);
    (k, off)
}

/// `p * k + off`.
pub fn place(p: &[Pt], k: f64, off: Pt) -> Poly {
    p.iter().map(|q| (q.0 * k + off.0, q.1 * k + off.1)).collect()
}

/// `chord_frame(p)`: p from its first point, turned so its chord lies along +x.
pub fn chord_frame(p: &[Pt]) -> Poly {
    let q: Vec<Pt> = p.iter().map(|z| (z.0 - p[0].0, z.1 - p[0].1)).collect();
    let last = q[q.len() - 1];
    let a = if npmath::hypot(last.0, last.1) > 1e-9 { last.1.atan2(last.0) } else { 0.0 };
    // q @ [[c, -s], [s, c]].T through Accelerate's matmul
    super::kitmods::rot(&q, -a)
}

/// `nice(x)`: 1, 2, 5 or 10 times a power of ten, the first at least x.
pub fn nice(x: f64) -> f64 {
    let k = pyfloat::max(x, 1e-12).log10().floor() as i32;
    let e = if k >= 0 { 10f64.powi(k) } else { pyfloat::pow(10.0, k as f64) };
    for m in [1.0, 2.0, 5.0, 10.0] {
        if m * e >= x {
            return m * e;
        }
    }
    10.0 * e
}

/// `side_label(p, nrm, lab, h, others, gap)`: the label on whichever side of the normal is emptier.
pub fn side_label(p: Pt, nrm: Pt, lab: &str, h: f64, others: &[Pt], gap: f64) -> Vec<Poly> {
    let at = |sg: f64| {
        let r = gap + 0.9 * h;
        (p.0 + sg * nrm.0 * r, p.1 + sg * nrm.1 * r)
    };
    let mut best: Option<(f64, f64)> = None;
    for sg in [1.0, -1.0] {
        let c = at(sg);
        let d = if others.is_empty() {
            1e9
        } else {
            let mut m = f64::INFINITY;
            for o in others {
                let (dx, dy) = (o.0 - c.0, o.1 - c.1);
                let v = (dx * dx + dy * dy).sqrt();
                m = super::regime::minimum(m, v);
            }
            m
        };
        if best.is_none() || d > best.unwrap().0 + 1e-9 {
            best = Some((d, sg));
        }
    }
    let c = at(best.unwrap().1);
    text(lab, c.0, c.1 - h / 2.0, h, Anchor::Centre)
}

/// `normal_at(p, i)`.
pub fn normal_at(p: &[Pt], i: usize) -> Pt {
    let a = p[i.saturating_sub(2)];
    let b = p[(i + 2).min(p.len() - 1)];
    let d = (b.0 - a.0, b.1 - a.1);
    let n = npmath::hypot(d.0, d.1);
    if n < 1e-12 {
        return (0.0, -1.0);
    }
    (-d.1 / n, d.0 / n)
}

/// `np.r_[0, cumsum(norm(diff(p)))]`.
pub fn arcl(p: &[Pt]) -> Vec<f64> {
    super::kitnib::arclength(p)
}

/// `np.linalg.norm(v)` of a 2-vector.
pub fn norm(v: Pt) -> f64 {
    super::accel::norm(&[v.0, v.1])
}

pub fn ink_for(ink: &str, u: Option<&Unit>) -> String {
    if ink == "source" {
        return u.map(|u| u.colour.clone()).unwrap_or_else(|| "black".into());
    }
    ink.to_string()
}

// ---------------------------------------------------------------------------
// provenance: units
// ---------------------------------------------------------------------------

const FAMILY_PREFIX: &[(&str, &str)] = &[("river", "river"), ("dancer", "dance"), ("dance", "dance"), ("mime", "mime"),
                                         ("trail", "trail"), ("fly", "fly"), ("grwl", "river")];

/// `family(hid)`: the corpus family a library id belongs to.
pub fn family(lib: &FrozenLibrary, hid: Option<&str>) -> String {
    let Some(hid) = hid.filter(|h| !h.is_empty()) else { return "machine".into() };
    for (pre, fam) in FAMILY_PREFIX {
        if hid.starts_with(pre) {
            return fam.to_string();
        }
    }
    for kind in ["hand", "dance_trail", "tempo", "river_stems"] {
        let Ok(e) = lib.entry(kind, hid) else { continue };
        if kind == "dance_trail" {
            return "dance".into();
        }
        if let Some(c) = e.get("provenance").and_then(|p| p.get("corpus")).filter(|c| super::synth::truthy(c)) {
            let c = vs(c);
            return match c.as_str() {
                "artists" | "hokusai" | "matisse" | "ingres" => "artist".into(),
                _ => c,
            };
        }
    }
    "hand".into()
}

#[derive(Clone, Debug, PartialEq)]
pub enum UKey {
    Layer(String),
    Part(i64),
    Mark(usize),
}

pub struct Unit {
    pub index: usize,
    pub key: UKey,
    pub marks: Vec<M>,
    pub hands: Vec<String>,
    pub family: String,
    pub role: String,
    pub verb: String,
    pub colour: String,
    pub pen: f64,
    pub step: usize,
    pub weights: Vec<(String, f64)>,
}

impl Unit {
    /// `float(sum(m.length() for m in marks))`: Python's compensated `sum`.
    pub fn length(&self) -> f64 {
        pyfloat::sum(self.marks.iter().map(|m| mlen(m)))
    }

    pub fn start(&self) -> Pt {
        self.marks[0].points[0]
    }

    pub fn label(&self, n: usize) -> String {
        match self.hands.first() {
            Some(h) => short(h, n),
            None => up(&self.role, n),
        }
    }
}

/// `drawing_marks(sheet)`: the drawing's marks in the pen's order (parts, then the arranger's order).
pub fn drawing_marks(s: &Sheet) -> Vec<M> {
    let mut live: Vec<(i64, usize, &M)> = s.marks.iter().enumerate()
        .filter(|(_, m)| m.points.len() >= 2 && mstr(m, "layer").as_deref() != Some("device"))
        .map(|(i, m)| (mpart(m), i, m)).collect();
    live.sort_by(|a, b| a.0.cmp(&b.0).then(a.1.cmp(&b.1)));
    live.into_iter().map(|t| t.2.clone()).collect()
}

/// `_part_colours(sheet)`: each part's most-inked colour.
fn part_colours(s: &Sheet) -> HashMap<i64, String> {
    let mut acc: Vec<(i64, Vec<(String, f64)>)> = Vec::new();
    for (k, (part, colour)) in s.inks.iter().zip(&s.pr.ink_info) {
        if k.points.len() < 2 {
            continue;
        }
        let l = npmath::sum(&super::devices::seg_norms(&k.points));
        let p = *part as i64;
        let i = match acc.iter().position(|a| a.0 == p) {
            Some(i) => i,
            None => {
                acc.push((p, Vec::new()));
                acc.len() - 1
            }
        };
        let c = if colour.is_empty() { "black".to_string() } else { colour.clone() };
        match acc[i].1.iter_mut().find(|e| e.0 == c) {
            Some(e) => e.1 += l,
            None => acc[i].1.push((c, l)),
        }
    }
    acc.into_iter().map(|(p, c)| (p, most_common(&c).unwrap())).collect()
}

/// `Counter.most_common(1)[0][0]`: the largest count, the first inserted among equals.
pub fn most_common(c: &[(String, f64)]) -> Option<String> {
    let mut best: Option<&(String, f64)> = None;
    for e in c {
        if best.is_none_or(|b| e.1 > b.1) {
            best = Some(e);
        }
    }
    best.map(|b| b.0.clone())
}

pub fn add_w(w: &mut Vec<(String, f64)>, k: &str, x: f64) {
    match w.iter_mut().find(|e| e.0 == k) {
        Some(e) => e.1 += x,
        None => w.push((k.to_string(), x)),
    }
}

/// `_voice_weights(m)`: ink per hand along the `voice` channel.
pub fn voice_weights(m: &Mark) -> Vec<(String, f64)> {
    let mut out = Vec::new();
    let Some(voices) = mvoices(m) else { return out };
    let Some(v) = mchan(m, "voice") else { return out };
    let mut seg = super::devices::seg_norms(&m.points);
    seg.push(0.0);
    for (&vi, &l) in v.iter().zip(&seg) {
        let vi = vi as i64;
        if 0 <= vi && (vi as usize) < voices.len() {
            add_w(&mut out, &voices[vi as usize], l);
        }
    }
    out
}

/// `_recipe_hands(sheet, part)`: the hands a derived recipe part's voice names.
pub fn recipe_hands(s: &Sheet, part: i64) -> Vec<String> {
    let layers = s.pr.rec["layers"].as_array().unwrap();
    if part < 0 || part as usize >= layers.len() {
        return Vec::new();
    }
    let Some(v) = layers[part as usize].get("part").map(|p| &p["voice"]) else { return Vec::new() };
    for k in ["hand", "hands", "trail", "stems", "hand_a"] {
        if let Some(x) = v.get(k).filter(|x| super::synth::truthy(x)) {
            let mut got: Vec<String> = match x.as_array() {
                Some(a) => a.iter().map(vs).collect(),
                None => vec![vs(x)],
            };
            if k == "hand_a" {
                if let Some(b) = v.get("hand_b").filter(|x| super::synth::truthy(x)) {
                    got.push(vs(b));
                }
            }
            return got;
        }
    }
    Vec::new()
}

/// `_who(sheet, m)` with no ccolour / cimpro log: (hand weights, role, step key).
fn who(s: &Sheet, m: &Mark) -> (Vec<(String, f64)>, String, UKey) {
    let part = mpart(m);
    let l = pyfloat::max(mlen(m), 1e-9);
    let mut w = voice_weights(m);
    if w.is_empty() {
        if let Some(vs) = mvoices(m) {
            let n = vs.len() as f64;
            for v in &vs {
                match w.iter_mut().find(|e| &e.0 == v) {
                    Some(e) => e.1 = l / n,
                    None => w.push((v.clone(), l / n)),
                }
            }
        }
    }
    if w.is_empty() && (mstr(m, "voice_id").as_deref() == Some("river_zoom") || mstr(m, "found").is_some_and(|f| f.starts_with("grwl"))) {
        for i in &s.pr.stems {
            w.push((i.clone(), l));
        }
    }
    if w.is_empty() {
        for h in recipe_hands(s, part) {
            match w.iter_mut().find(|e| e.0 == h) {
                Some(e) => e.1 = l,
                None => w.push((h, l)),
            }
        }
    }
    let role = mtruthy_str(m, "of_role").or_else(|| mtruthy_str(m, "voice_id")).unwrap_or_else(|| {
        let layers = s.pr.rec["layers"].as_array().unwrap();
        layers.get(part as usize).map(technique).unwrap_or_else(|| "line".into())
    });
    let lay = mstr(m, "layer").filter(|x| x != "device" && !x.is_empty());
    (w, role, match lay {
        Some(l) => UKey::Layer(l),
        None => UKey::Part(part),
    })
}

/// `units(sheet, by)`: the drawing's units in the pen's order. by: line | step.
pub fn units(s: &Sheet, by: &str) -> Vec<Unit> {
    let ms = drawing_marks(s);
    let pcol = part_colours(s);
    let mut groups: Vec<Unit> = Vec::new();
    for (i, m) in ms.iter().enumerate() {
        let (w, role, step) = who(s, m);
        let key = if by == "step" { step } else { UKey::Mark(i) };
        let gi = match groups.iter().position(|u| u.key == key) {
            Some(g) => g,
            None => {
                groups.push(Unit { index: groups.len(), key, marks: Vec::new(), hands: Vec::new(), family: String::new(), role: role.clone(),
                                   verb: role.clone(), colour: "black".into(), pen: 0.0, step: 0, weights: Vec::new() });
                groups.len() - 1
            }
        };
        let u = &mut groups[gi];
        u.marks.push(m.clone());
        for (h, x) in &w {
            add_w(&mut u.weights, h, *x);
        }
        if u.marks.len() <= 1 {
            u.colour = mtruthy_str(m, "ink").unwrap_or_else(|| pcol.get(&mpart(m)).cloned().unwrap_or_else(|| "black".into()));
        }
        u.pen = pyfloat::max(u.pen, mpen(m));
    }
    let mut steps: Vec<UKey> = Vec::new();
    for u in &mut groups {
        let mut ws = u.weights.clone();
        ws.sort_by(|a, b| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0)));
        u.hands = ws.into_iter().map(|t| t.0).collect();
        u.family = if let Some(h) = u.hands.first() {
            family(s.pr.lib, Some(h))
        } else if !u.role.is_empty() {
            u.role.clone()
        } else {
            "machine".into()
        };
        let chart_key = matches!(&u.key, UKey::Layer(l) if l == "chart");
        if chart_key || ((u.role == "chart" || u.role == "found") && u.verb == "found" && u.hands.is_empty()) {
            u.family = "chart".into();
        }
        let (_, _, sk) = who(s, &u.marks[0]);
        u.step = match steps.iter().position(|k| *k == sk) {
            Some(j) => j,
            None => {
                steps.push(sk);
                steps.len() - 1
            }
        };
        let mut lens: Vec<(String, f64)> = Vec::new();
        for m in &u.marks {
            let c = mtruthy_str(m, "ink").unwrap_or_else(|| u.colour.clone());
            add_w(&mut lens, &c, mlen(m));
        }
        if let Some(c) = most_common(&lens) {
            u.colour = c;
        }
    }
    groups
}

/// `families_in_order(us)`.
pub fn families_in_order(us: &[Unit]) -> Vec<String> {
    let mut seen: Vec<String> = Vec::new();
    for u in us {
        if !seen.contains(&u.family) {
            seen.push(u.family.clone());
        }
    }
    seen
}

/// `layer_marks(sheet, sc)` on the played score: layer id -> its marks (by meta, else by part).
pub fn layer_marks(s: &Sheet) -> Vec<(String, Vec<M>)> {
    let mut out: Vec<(String, Vec<M>)> = s.played.layers.iter().map(|l| (l.id.clone(), Vec::new())).collect();
    let mut byp: HashMap<i64, Vec<String>> = HashMap::new();
    for (k, l) in s.played.layers.iter().enumerate() {
        byp.entry(k as i64).or_default().push(l.id.clone());
    }
    for m in drawing_marks(s) {
        let lid = mtruthy_str(&m, "score_layer").or_else(|| mtruthy_str(&m, "layer"));
        if let Some(lid) = lid {
            if let Some(e) = out.iter_mut().find(|e| e.0 == lid) {
                e.1.push(m.clone());
                continue;
            }
        }
        if let Some(c) = byp.get(&mpart(&m)).filter(|c| c.len() == 1) {
            let lid = c[0].clone();
            out.iter_mut().find(|e| e.0 == lid).unwrap().1.push(m.clone());
        }
    }
    out
}

// ---------------------------------------------------------------------------
// devices_mdoc_read: layers in drawing order
// ---------------------------------------------------------------------------

pub const CROSS_OUTCOMES: [&str; 5] = ["gap_under", "gap_over", "cross", "stop", "sympathy"];

pub fn out_short(o: &str) -> Option<&'static str> {
    Some(match o {
        "gap_under" => "UNDER",
        "gap_over" => "OVER",
        "cross" => "THROUGH",
        "stop" => "STOP",
        "sympathy" => "SYMPATHY",
        _ => return None,
    })
}

/// `mark_layer(m)`.
pub fn mark_layer(m: &Mark) -> String {
    for k in ["score_layer", "layer"] {
        if let Some(v) = mtruthy_str(m, k).filter(|v| v != "device") {
            return v;
        }
    }
    format!("P{}", mpart(m))
}

/// `mark_colour(m)`: its ink or colour name (never a hex), else black.
pub fn mark_colour(m: &Mark) -> String {
    for k in ["ink", "colour"] {
        if let Some(v) = mtruthy_str(m, k).filter(|v| !v.starts_with('#')) {
            return v;
        }
    }
    "black".into()
}

pub struct LayerInfo {
    pub id: String,
    pub marks: Vec<M>,
    pub colour: String,
    pub index: usize,
    pub role: String,
    pub technique: String,
    pub label: String,
    pub visible: bool,
    /// the played score's layer (None: a group no score layer names)
    pub score: Option<usize>,
}

/// `layers(sheet)` over marks and the played score's layers.
pub fn layers_of(marks: &[M], played: &[PLayer]) -> Vec<LayerInfo> {
    let mut order: Vec<String> = played.iter().map(|l| l.id.clone()).collect();
    let mut info: HashMap<String, usize> = played.iter().enumerate().map(|(i, l)| (l.id.clone(), i)).collect();
    let mut groups: Vec<(String, Vec<M>)> = Vec::new();
    // visible_marks: drawing_marks less the unseen
    let mut live: Vec<(i64, usize, &M)> = marks.iter().enumerate()
        .filter(|(_, m)| m.points.len() >= 2 && mstr(m, "layer").as_deref() != Some("device"))
        .map(|(i, m)| (mpart(m), i, m)).collect();
    live.sort_by(|a, b| a.0.cmp(&b.0).then(a.1.cmp(&b.1)));
    for (_, _, m) in live {
        if mstr(m, "of_role").as_deref() == Some("unseen") {
            continue;
        }
        let lid = mark_layer(m);
        match groups.iter_mut().find(|g| g.0 == lid) {
            Some(g) => g.1.push(m.clone()),
            None => groups.push((lid, vec![m.clone()])),
        }
    }
    if !order.is_empty() && !order.iter().any(|l| groups.iter().any(|g| &g.0 == l)) {
        order.clear();
        info.clear();
    }
    for g in &groups {
        if !order.contains(&g.0) {
            order.push(g.0.clone());
        }
    }
    order.iter().enumerate().map(|(i, lid)| {
        let ms = groups.iter().find(|g| &g.0 == lid).map(|g| g.1.clone()).unwrap_or_default();
        let lay = info.get(lid).map(|&j| &played[j]);
        let mut cols: Vec<(String, f64)> = Vec::new();
        for m in &ms {
            add_w(&mut cols, &mark_colour(m), mlen(m));
        }
        let colour = most_common(&cols).unwrap_or_else(|| match lay.map(|l| &l.pen) {
            Some(Value::String(p)) if !p.is_empty() => p.clone(),
            Some(Value::Object(o)) => o.get("ink").and_then(Value::as_str).filter(|s| !s.is_empty()).unwrap_or("black").to_string(),
            _ => "black".into(),
        });
        let role = lay.map(|l| l.role.clone()).unwrap_or_default();
        LayerInfo { id: lid.clone(), colour, index: i, technique: lay.map(|l| l.technique.clone()).unwrap_or_default(),
                    label: layer_name(lid, lay, &ms), visible: !ms.is_empty() && role != "unseen", role, marks: ms,
                    score: info.get(lid).copied() }
    }).collect()
}

/// `layer_name(lid, lay, marks)`.
pub fn layer_name(lid: &str, lay: Option<&PLayer>, marks: &[M]) -> String {
    for m in marks {
        if let Some(vs) = mvoices(m) {
            return short(&vs[0], 7);
        }
    }
    if lid.contains(':') && lay.is_none() {
        let (a, b) = lid.split_once(':').unwrap();
        let s = if a == "found" { b.to_string() } else { format!("{a}{}", if b == "0" { "" } else { b }) };
        return up(&s.replace('_', ""), 8);
    }
    let t = lay.map(|l| l.technique.as_str()).unwrap_or("");
    if !t.is_empty() && t != "hand" && t != "none" {
        return up(t.rsplit('.').next().unwrap(), 7);
    }
    if let Some(r) = lay.map(|l| l.role.as_str()).filter(|r| !r.is_empty()) {
        return up(r, 7);
    }
    up(lid, 7)
}

pub fn find<'b>(l: &'b [LayerInfo], lid: &str) -> Option<&'b LayerInfo> {
    l.iter().find(|x| x.id == lid)
}

/// `layer_tag(L, lid)`: "3 MADELIN".
pub fn layer_tag(l: &[LayerInfo], lid: &str) -> String {
    match find(l, lid) {
        Some(x) => format!("{} {}", x.index + 1, x.label),
        None => lid.to_string(),
    }
}

// ---------------------------------------------------------------------------
// devices_mdoc_read: small drawing helpers
// ---------------------------------------------------------------------------

/// `dashes(a, b, dash, gap)`.
pub fn dashes(a: Pt, b: Pt, dash: f64, gap: f64) -> Vec<Poly> {
    let l = norm((b.0 - a.0, b.1 - a.1));
    if l < 1e-6 {
        return Vec::new();
    }
    let u = ((b.0 - a.0) / l, (b.1 - a.1) / l);
    let mut out = Vec::new();
    let mut s = 0.0;
    while s < l - 1e-6 {
        let e = pyfloat::min(s + dash, l);
        out.push(vec![(a.0 + s * u.0, a.1 + s * u.1), (a.0 + e * u.0, a.1 + e * u.1)]);
        s = e + gap;
    }
    out
}

/// `dashed_poly(p, dash, gap)`: a polyline cut into dashes along its arc length.
pub fn dashed_poly(p: &[Pt], dash: f64, gap: f64) -> Vec<Poly> {
    if p.len() < 2 {
        return Vec::new();
    }
    let s = arcl(p);
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    let end = s[s.len() - 1];
    let mut out = Vec::new();
    let mut a = 0.0;
    while a < end - 1e-6 {
        let b = pyfloat::min(a + dash, end);
        let mut ss = vec![a];
        ss.extend(s.iter().copied().filter(|&v| v > a && v < b));
        ss.push(b);
        let x = npmath::interp(&ss, &s, &xs);
        let y = npmath::interp(&ss, &s, &ys);
        out.push(x.into_iter().zip(y).collect());
        a = b + gap;
    }
    out
}

/// `note(region, msg, h=, corner=, pad=)`: a small line of stroke text in a corner of the region.
pub fn note(region: [f64; 4], msg: &str, h: f64, corner: &str, pad: f64) -> Vec<Poly> {
    let [x0, y0, w, h0] = region;
    let msg = msg.to_uppercase();
    let mut h = h;
    while text_w(&msg, h) > w - 2.0 * pad && h > 0.7 {
        h *= 0.9;
    }
    match corner {
        "tl" => tl(&msg, x0 + pad, y0 + pad, h),
        "br" => text(&msg, x0 + w - pad, y0 + h0 - pad - h, h, Anchor::Right),
        _ => tl(&msg, x0 + pad, y0 + h0 - pad - h, h),
    }
}

/// `free_corner(sheet, region, msg, h=, pad=)`: the note in whichever corner holds the least ink.
pub fn free_corner(s: &Sheet, region: [f64; 4], msg: &str, h: f64) -> Vec<Poly> {
    let pad = 2.0;
    let allp: Vec<Pt> = drawing_marks(s).iter().flat_map(|m| m.points.iter().copied()).collect();
    let mut best: Option<(usize, Vec<Poly>)> = None;
    for c in ["bl", "br", "tl"] {
        let polys = note(region, msg, h, c, pad);
        if polys.is_empty() {
            return Vec::new();
        }
        let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
        for q in polys.iter().flatten() {
            lo = (super::regime::minimum(lo.0, q.0), super::regime::minimum(lo.1, q.1));
            hi = (super::regime::maximum(hi.0, q.0), super::regime::maximum(hi.1, q.1));
        }
        let (lo, hi) = ((lo.0 - 1.5, lo.1 - 1.5), (hi.0 + 1.5, hi.1 + 1.5));
        let n = allp.iter().filter(|p| p.0 >= lo.0 && p.1 >= lo.1 && p.0 <= hi.0 && p.1 <= hi.1).count();
        if best.as_ref().is_none_or(|b| n < b.0) {
            best = Some((n, polys));
        }
    }
    best.unwrap().1
}

/// `free_ink(sheet, ink)`: 'auto' -> the first Flexoki accent the drawing does not use.
pub fn free_ink(s: &Sheet, ink: &str) -> String {
    if ink != "auto" {
        return ink.to_string();
    }
    let prefer = ["red", "magenta", "orange", "purple", "green", "cyan", "blue"];
    let mut used: Vec<String> = Vec::new();
    for (_, c) in &s.pr.ink_info {
        let c = if c.is_empty() { "black" } else { c.as_str() };
        used.push(c.split('-').next().unwrap().to_string());
    }
    for m in s.marks.iter() {
        used.push(mark_colour(m).split('-').next().unwrap().to_string());
    }
    for c in prefer {
        if !used.iter().any(|u| u == c) {
            return c.to_string();
        }
    }
    prefer[0].to_string()
}

/// `np.vstack` of every drawing mark's points.
pub fn all_points(ms: &[M]) -> Vec<Pt> {
    ms.iter().flat_map(|m| m.points.iter().copied()).collect()
}

/// Python's `f"{x:+g}"`.
pub fn plus_g(x: f64) -> String {
    let s = pyfloat::format_g(x);
    if s.starts_with('-') { s } else { format!("+{s}") }
}

/// Python's `f"{x:g}"`.
pub fn g(x: f64) -> String {
    pyfloat::format_g(x)
}
