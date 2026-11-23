//! One limb's line writing, where it holds still, what the other limbs did meanwhile
//! (`kit/voices_revisit.py`, research commit c712045: `holds`, `excursion`, `_dedupe`, `host_line`,
//! the `revisit_glyph` voice) and `kit/renderers_revisit.py`'s `revisit_nib` (the nib renderer, one
//! Flexoki pen per mark). `pick: "turning"` (a complex `exp` sort key) answers NotPorted.

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::kit::{self, Ctx, Ink, Mark};
use super::kitcorpus::{self, Trail};
use super::npmath;

const EFFECTORS: [&str; 5] = ["lhand", "rhand", "lfoot", "rfoot", "head"];

/// `renderers_revisit.FLEXOKI` (the 600 accents and black).
pub const FLEXOKI: [(&str, &str); 9] = [("black", "#100F0F"), ("red", "#AF3029"), ("orange", "#BC5215"), ("yellow", "#AD8301"),
                                        ("green", "#66800B"), ("cyan", "#24837B"), ("blue", "#205EA6"), ("purple", "#5E409D"),
                                        ("magenta", "#A02F6F")];

fn smoothstep(x: f64) -> f64 {
    let x = if x >= 0.0 || x.is_nan() { x } else { 0.0 };
    let x = if x <= 1.0 || x.is_nan() { x } else { 1.0 };
    x * x * (3.0 - 2.0 * x)
}

fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    let x = if x >= lo || x.is_nan() { x } else { lo };
    if x <= hi || x.is_nan() { x } else { hi }
}

/// `_arc(p)`: `concatenate([[0], cumsum(hypot(*diff(p).T))])`.
fn arc(p: &[Pt]) -> Vec<f64> {
    let mut out = vec![0.0];
    out.extend(npmath::cumsum(&p.windows(2).map(|w| (w[1].0 - w[0].0).hypot(w[1].1 - w[0].1)).collect::<Vec<_>>()));
    out
}

fn ext_of(p: &[Pt]) -> f64 {
    let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
    for q in p {
        lo = (lo.0.min(q.0), lo.1.min(q.1));
        hi = (hi.0.max(q.0), hi.1.max(q.1));
    }
    (hi.0 - lo.0).hypot(hi.1 - lo.1)
}

/// `holds(v, t, still=, min_s=, merge_s=)`: (i0, i1, slowest) runs.
fn holds(v: &[f64], t: &[f64], still: f64, min_s: f64, merge_s: f64) -> Vec<(usize, usize, usize)> {
    let idx: Vec<usize> = (0..v.len()).filter(|&i| v[i] < still).collect();
    if idx.is_empty() {
        return Vec::new();
    }
    let mut runs: Vec<Vec<usize>> = vec![vec![idx[0]]];
    for w in idx.windows(2) {
        if w[1] - w[0] > 1 {
            runs.push(vec![w[1]]);
        } else {
            runs.last_mut().unwrap().push(w[1]);
        }
    }
    let mut merged: Vec<Vec<usize>> = vec![runs[0].clone()];
    for r in &runs[1..] {
        let last = merged.last().unwrap();
        if t[r[0]] - t[*last.last().unwrap()] < merge_s {
            let a = last[0];
            *merged.last_mut().unwrap() = (a..=*r.last().unwrap()).collect();
        } else {
            merged.push(r.clone());
        }
    }
    merged.into_iter().filter(|r| t[*r.last().unwrap()] - t[r[0]] >= min_s).map(|r| {
        let mut j = 0;
        for k in 1..r.len() {
            if v[r[k]] < v[r[j]] {
                j = k;
            }
        }
        (r[0], *r.last().unwrap(), r[j])
    }).collect()
}

/// `excursion(path)`.
fn excursion(p: &[Pt]) -> Vec<Pt> {
    let p0 = p[0];
    let q: Vec<Pt> = p.iter().map(|a| (a.0 - p0.0, a.1 - p0.1)).collect();
    let s = arc(&q);
    let sl = s[s.len() - 1];
    let u: Vec<f64> = if sl > 0.0 { s.iter().map(|x| x / sl).collect() } else { npmath::linspace(0.0, 1.0, q.len()) };
    let last = q[q.len() - 1];
    q.iter().zip(&u).map(|(a, &ui)| (a.0 - ui * last.0, a.1 - ui * last.1)).collect()
}

fn dedupe_idx(p: &[Pt], eps: f64) -> Vec<usize> {
    let mut k = vec![0];
    for i in 1..p.len() {
        let l = p[*k.last().unwrap()];
        if (p[i].0 - l.0).hypot(p[i].1 - l.1) >= eps {
            k.push(i);
        }
    }
    k
}

struct Arrs<'a> {
    xy: Vec<Pt>,
    v: &'a [f64],
    a: &'a [f64],
}

fn arrs<'a>(tr: &'a Trail, e: &str) -> Result<Arrs<'a>, String> {
    let get = |k: &str| tr.arrays.get(&format!("{e}_{k}")).ok_or_else(|| format!("dance_trail lacks {e}_{k}"));
    let xy = get("xy")?.data.chunks(2).map(|c| (c[0], c[1])).collect();
    Ok(Arrs { xy, v: &get("v")?.data, a: &get("a")?.data })
}

type Line = (Vec<Pt>, [Vec<f64>; 5]);

/// `host_line(tr, host, a0, a1, ...)`: the points and (dance_t, dance_speed, dance_acc, glyph, r).
fn host_line(tr: &Trail, host: &str, a0: usize, a1: usize, sp: &Map<String, Value>, diag: f64) -> Result<Line, String> {
    let f = |k: &str| sp[k].as_f64().unwrap();
    let st = |k: &str| sp[k].as_str().unwrap();
    let fps = tr.fps;
    let t: Vec<f64> = (a0..a1).map(|i| i as f64 / fps).collect();
    let h = arrs(tr, host)?;
    let hp = &h.xy[a0..a1];
    let (hv, ha) = (&h.v[a0..a1], &h.a[a0..a1]);
    let mut vref = npmath::percentile(hv, 90.0);
    if vref == 0.0 {
        vref = 1.0;
    }
    let vn: Vec<f64> = hv.iter().map(|x| x / vref).collect();
    let mut hs = holds(&vn, &t, f("still"), f("min_hold_s"), f("merge_s"));
    hs.sort_by(|a, b| (b.1 - b.0).cmp(&(a.1 - a.0)).then(a.0.cmp(&b.0)));
    hs.truncate(sp["max_glyphs"].as_i64().unwrap().max(0) as usize);
    hs.sort_by_key(|h| h.0);
    let others: Vec<&str> = EFFECTORS.iter().copied().filter(|e| *e != host).collect();
    let pad = pyfloat::round(f("pad_s") * fps);
    let half = pyfloat::round(0.5 * f("max_fig_s") * fps);
    let n = (a1 - a0) as i64;
    let window = |i0: usize, i1: usize, j: usize| -> (usize, usize) {
        let w0 = (i0 as i64 - pad).max(0).max(j as i64 - half);
        let w1 = (i1 as i64 + pad + 1).min(n).min(j as i64 + half + 1);
        (w0 as usize, w1 as usize)
    };
    let oarr: Vec<Arrs> = others.iter().map(|o| arrs(tr, o)).collect::<Result<_, _>>()?;
    let rel_of = |k: usize, w0: usize, w1: usize| -> Vec<Pt> {
        (w0..w1).map(|i| {
            let (a, b) = (oarr[k].xy[a0 + i], hp[i]);
            (a.0 - b.0, a.1 - b.1)
        }).collect()
    };
    let mut acts = Vec::new();
    for &(i0, i1, j) in &hs {
        let (w0, w1) = window(i0, i1, j);
        for k in 0..others.len() {
            acts.push(*arc(&rel_of(k, w0, w1)).last().unwrap());
        }
    }
    let med_act = if acts.is_empty() { 0.0 } else { npmath::median(&acts) };
    let vref_o: Vec<f64> = oarr.iter().map(|o| {
        // `np.percentile` of the RAW (float32) trail: float32 arithmetic throughout
        let v = npmath::percentile_f32(&o.v[a0..a1], 90.0);
        if v == 0.0 { 1.0 } else { v }
    }).collect();
    let (pick, draw, close, size) = (st("pick"), st("draw"), st("close"), st("size"));
    if pick != "path" {
        return Err("revisit_glyph pick \"turning\" is not ported".into());
    }
    let mut pts: Vec<Pt> = Vec::new();
    let mut ch: [Vec<f64>; 5] = Default::default();
    let mut cur = 0usize;
    let mut off = (0.0, 0.0);
    let push_host = |pts: &mut Vec<Pt>, ch: &mut [Vec<f64>; 5], lo: usize, hi: usize, off: Pt| {
        for i in lo..hi {
            pts.push((hp[i].0 + off.0, hp[i].1 + off.1));
            ch[0].push(t[i]);
            ch[1].push(hv[i]);
            ch[2].push(ha[i]);
            ch[3].push(0.0);
            ch[4].push(0.0);
        }
    };
    for (g, &(i0, i1, j)) in hs.iter().enumerate() {
        push_host(&mut pts, &mut ch, cur, j + 1, off);
        let (w0, w1) = window(i0, i1, j);
        let mut petals: Vec<(f64, &str, usize, Vec<Pt>)> = (0..others.len()).map(|k| {
            let rel = rel_of(k, w0, w1);
            (*arc(&rel).last().unwrap(), others[k], k, rel)
        }).collect();
        petals.sort_by(|a, b| b.0.partial_cmp(&a.0).unwrap().then(a.1.cmp(b.1)));
        if st("limbs") == "loudest" {
            petals.truncate(1);
        }
        for (act, _o, k, rel) in petals {
            if draw == "stops" {
                continue;
            }
            if act <= 1e-9 || rel.len() < 3 {
                continue;
            }
            let mut ex = if close == "excursion" { excursion(&rel) } else {
                let r0 = rel[0];
                rel.iter().map(|a| (a.0 - r0.0, a.1 - r0.1)).collect()
            };
            if size == "true" {
                let sc = f("scale");
                ex = ex.iter().map(|a| (a.0 * sc, a.1 * sc)).collect();
            } else {
                let ext = ext_of(&ex);
                let k_act = if med_act > 0.0 { clip(pyfloat::pow(act / med_act, f("spread")), 0.3, 3.0) } else { 1.0 };
                let m = f("fig") * diag * k_act / pyfloat::max(ext, 1e-12);
                ex = ex.iter().map(|a| (a.0 * m, a.1 * m)).collect();
            }
            let base = (hp[j].0 + off.0, hp[j].1 + off.1);
            let q: Vec<Pt> = ex[1..].iter().map(|a| (base.0 + a.0, base.1 + a.1)).collect();
            let ov: Vec<f64> = (w0 + 1..w1).map(|i| oarr[k].v[a0 + i] / vref_o[k]).collect();
            let ae = arc(&ex);
            let ad = pyfloat::max(ae[ae.len() - 1], 1e-12);
            let u: Vec<f64> = ae[1..].iter().map(|x| x / ad).collect();
            let ramp = f("ramp");
            let (slow_at, rg, sm) = (f("slow_at"), f("r_glyph"), f("slow_mass"));
            for (i, p) in q.iter().enumerate() {
                let env = if ramp > 0.0 {
                    let rr = pyfloat::max(ramp, 1e-6);
                    smoothstep(u[i] / rr) * smoothstep((1.0 - u[i]) / rr)
                } else {
                    1.0
                };
                let slow = smoothstep((slow_at - ov[i]) / pyfloat::max(0.85 * slow_at, 1e-6));
                pts.push(*p);
                ch[0].push(t[w0 + 1 + i]);
                ch[1].push(ov[i] * vref_o[k]);
                ch[2].push(oarr[k].a[a0 + w0 + 1 + i]);
                ch[3].push(g as f64 + 1.0);
                ch[4].push(clip(env * (rg + sm * slow), 0.0, 2.0));
            }
            let l = ex[ex.len() - 1];
            off = (off.0 + l.0, off.1 + l.1);
        }
        cur = j + 1;
    }
    push_host(&mut pts, &mut ch, cur, hp.len(), off);
    let k = dedupe_idx(&pts, 4e-4);
    let pick_v = |v: &Vec<f64>| -> Vec<f64> { k.iter().map(|&i| v[i]).collect() };
    let chs = [pick_v(&ch[0]), pick_v(&ch[1]), pick_v(&ch[2]), pick_v(&ch[3]), pick_v(&ch[4])];
    Ok((k.iter().map(|&i| pts[i]).collect(), chs))
}

/// The `revisit_glyph` voice.
pub fn revisit_glyph(ctx: &Ctx, sp: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let f = |k: &str| sp[k].as_f64().unwrap();
    let trail = sp["trail"].as_str().unwrap();
    let tr = kitcorpus::load_trail(ctx.lib, trail)?;
    let fps = tr.fps;
    let n = tr.arrays.get("energy").ok_or("dance_trail lacks energy")?.data.len();
    let a0 = (pyfloat::round(f("t0") * fps).max(0) as usize).min(n.saturating_sub(3));
    let a1 = (a0 + pyfloat::round(f("seconds") * fps).max(3) as usize).min(n);
    let (host, with) = (sp["host"].as_str().unwrap(), sp["with_"].as_str().unwrap());
    let hosts: Vec<&str> = if with == "others" {
        std::iter::once(host).chain(EFFECTORS.iter().copied().filter(|e| *e != host)).collect()
    } else if with != "none" && with != host {
        vec![host, with]
    } else {
        vec![host]
    };
    let mut allp = Vec::new();
    for h in &hosts {
        allp.extend_from_slice(&arrs(&tr, h)?.xy[a0..a1]);
    }
    let diag = ext_of(&allp);
    let mut lines: Vec<Line> = hosts.iter().map(|h| host_line(&tr, h, a0, a1, sp, diag)).collect::<Result<_, _>>()?;
    if sp["layout"].as_str() == Some("rows") && lines.len() > 1 {
        let span = |p: &[Pt]| {
            let (lo, hi) = p.iter().fold((f64::INFINITY, f64::NEG_INFINITY), |(a, b), q| (a.min(q.1), b.max(q.1)));
            (lo, hi)
        };
        let hts: Vec<f64> = lines.iter().map(|l| { let (lo, hi) = span(&l.0); hi - lo }).collect();
        let band = hts.iter().copied().fold(f64::NEG_INFINITY, pyfloat::max) * (1.0 + f("row_gap"));
        for (k, l) in lines.iter_mut().enumerate() {
            let (lo, hi) = span(&l.0);
            let d = (lo + hi) / 2.0 - k as f64 * band;
            for p in l.0.iter_mut() {
                p.1 -= d;
            }
        }
    }
    let (w, m, phi) = (f("nib_mm"), f("mass_mm"), pyfloat::radians(f("nib_deg")));
    let refs: Vec<(Vec<Pt>, Option<Vec<f64>>, Option<&'static str>)> = lines.iter().map(|l| (l.0.clone(), None, None)).collect();
    let mut marks = kit::fitted(refs, ctx.box_);
    for (mk, (p, ch)) in marks.iter_mut().zip(lines) {
        let n = p.len();
        for (name, v) in ["dance_t", "dance_speed", "dance_acc", "glyph", "r"].iter().zip(ch) {
            mk.ch.insert((*name).into(), v);
        }
        mk.ch.insert("W".into(), vec![w; n]);
        mk.ch.insert("M".into(), vec![m; n]);
        mk.ch.insert("phi".into(), vec![phi; n]);
        mk.meta.voices = Some(std::sync::Arc::new(vec![format!("dance:{trail}")]));
    }
    Ok(marks)
}

/// `_inks(s)`: the Flexoki pen names, in order.
fn inks(s: &str) -> Result<Vec<&'static str>, String> {
    let names: Vec<&str> = s.split(',').map(str::trim).filter(|x| !x.is_empty()).collect();
    let names = if names.is_empty() { vec!["black"] } else { names };
    names.iter().map(|n| FLEXOKI.iter().find(|(k, _)| k == n).map(|(k, _)| *k)
        .ok_or_else(|| format!("revisit_nib: unknown ink(s) [{n:?}]"))).collect()
}

/// The `revisit_nib` renderer: the nib renderer on each mark, the k-th mark in ink k (cycled).
pub fn revisit_nib(r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    let names = inks(r["inks"].as_str().unwrap_or("black"))?;
    let mut out = Vec::new();
    for (k, m) in marks.iter().enumerate() {
        let name = names[k % names.len()];
        for mut ink in super::kitnib::nib(r, std::slice::from_ref(m))? {
            ink.name = Some(name);
            out.push(ink);
        }
    }
    Ok(out)
}
