//! `axibridge/sources/_fontglyph.py`: a glyph's recorded pen ops replayed into flattened
//! polylines (`_pen_contours`, `_flatten_quad` over `pen.py`'s `_flatten_cubic`), and the
//! bundled CamBam stick fonts `text` draws, embedded as fontTools records them
//! (`data/stick/<id>.bin`, written by `parity/export_fonts.py`: `DecomposingRecordingPen`
//! values, all small ints, so the export is lossless).

use std::collections::HashMap;
use std::sync::OnceLock;

use crate::geom::Pt;
use super::pen::flatten_cubic;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Op {
    MoveTo,
    LineTo,
    CurveTo,
    QCurveTo,
    ClosePath,
    EndPath,
}

/// One recorded op; `None` is a `qCurveTo`'s implied closing on-curve point.
pub type PenOp = (Op, Vec<Option<Pt>>);

pub struct StickGlyph {
    pub advance: f64,
    pub ops: Vec<PenOp>,
}

pub struct StickFont {
    pub units_per_em: f64,
    pub cmap: HashMap<u32, usize>,
    pub glyphs: Vec<StickGlyph>,
}

/// `text._STICK_FILES`' ids, in order
pub const STICK_IDS: &[&str] = &["stick0", "stick1", "stick2", "stick3", "stick4", "stick5", "stick6", "stick7",
                                 "stick8", "stick9"];

fn stick_bytes(id: &str) -> &'static [u8] {
    match id {
        "stick0" => include_bytes!("../../data/stick/stick0.bin"),
        "stick1" => include_bytes!("../../data/stick/stick1.bin"),
        "stick2" => include_bytes!("../../data/stick/stick2.bin"),
        "stick3" => include_bytes!("../../data/stick/stick3.bin"),
        "stick4" => include_bytes!("../../data/stick/stick4.bin"),
        "stick5" => include_bytes!("../../data/stick/stick5.bin"),
        "stick6" => include_bytes!("../../data/stick/stick6.bin"),
        "stick7" => include_bytes!("../../data/stick/stick7.bin"),
        "stick8" => include_bytes!("../../data/stick/stick8.bin"),
        "stick9" => include_bytes!("../../data/stick/stick9.bin"),
        _ => panic!("no stick font {id:?}"),
    }
}

fn parse_stick(b: &[u8]) -> StickFont {
    let mut pos = 0usize;
    let mut take = |n: usize| { let s = &b[pos..pos + n]; pos += n; s };
    let u16_ = |s: &[u8]| u16::from_le_bytes([s[0], s[1]]);
    let upm = u16_(take(2)) as f64;
    let nc = u16_(take(2)) as usize;
    let mut cmap = HashMap::with_capacity(nc);
    for _ in 0..nc {
        let cp = u32::from_le_bytes(take(4).try_into().unwrap());
        cmap.insert(cp, u16_(take(2)) as usize);
    }
    let ng = u16_(take(2)) as usize;
    let mut glyphs = Vec::with_capacity(ng);
    for _ in 0..ng {
        let advance = u16_(take(2)) as f64;
        let nops = u16_(take(2)) as usize;
        let mut ops = Vec::with_capacity(nops);
        for _ in 0..nops {
            let code = take(1)[0];
            let np = u16_(take(2)) as usize;
            let op = [Op::MoveTo, Op::LineTo, Op::CurveTo, Op::QCurveTo, Op::ClosePath, Op::EndPath][code as usize];
            let pts = (0..np).map(|_| {
                let s = take(4);
                Some((i16::from_le_bytes([s[0], s[1]]) as f64, i16::from_le_bytes([s[2], s[3]]) as f64))
            }).collect();
            ops.push((op, pts));
        }
        glyphs.push(StickGlyph { advance, ops });
    }
    StickFont { units_per_em: upm, cmap, glyphs }
}

/// The stick font `id`, parsed once per process.
pub fn stick_font(id: &str) -> &'static StickFont {
    static FONTS: OnceLock<Vec<StickFont>> = OnceLock::new();
    let all = FONTS.get_or_init(|| STICK_IDS.iter().map(|i| parse_stick(stick_bytes(i))).collect());
    &all[STICK_IDS.iter().position(|i| *i == id).expect("stick font id")]
}

/// `_flatten_quad`: degree-elevate to a cubic, then `_flatten_cubic`. Points after p0.
fn flatten_quad(out: &mut Vec<Pt>, p0: Pt, q: Pt, p2: Pt, tol: f64) {
    let c1 = (p0.0 + (q.0 - p0.0) * 2.0 / 3.0, p0.1 + (q.1 - p0.1) * 2.0 / 3.0);
    let c2 = (p2.0 + (q.0 - p2.0) * 2.0 / 3.0, p2.1 + (q.1 - p2.1) * 2.0 / 3.0);
    flatten_cubic(out, p0, c1, c2, p2, tol, 0);
}

/// `_pen_contours(ops, tol)`
pub fn pen_contours(ops: &[PenOp], tol: f64) -> Vec<Vec<Pt>> {
    let mut contours = Vec::new();
    let mut cur: Vec<Pt> = Vec::new();
    let mut start: Pt = (0.0, 0.0);
    let mut pos: Pt = (0.0, 0.0);
    for (op, args) in ops {
        let pts: Vec<Pt> = args.iter().flatten().copied().collect();
        match op {
            Op::MoveTo => {
                if !cur.is_empty() {
                    contours.push(std::mem::take(&mut cur));
                }
                cur = vec![pts[0]];
                start = pts[0];
                pos = pts[0];
            }
            Op::LineTo => {
                cur.extend_from_slice(&pts);
                pos = *pts.last().unwrap();
            }
            Op::CurveTo => {
                for c in pts.chunks(3) {
                    flatten_cubic(&mut cur, pos, c[0], c[1], c[2], tol, 0);
                    pos = c[2];
                }
            }
            Op::QCurveTo => {
                let mut raw: Vec<Option<Pt>> = args.clone();
                if let Some(None) = raw.last() {
                    *raw.last_mut().unwrap() = Some(start);
                }
                // a None left anywhere else would raise in Python's float(); fontTools never
                // records one
                let qpts: Vec<Pt> = raw.into_iter().map(|p| p.expect("qCurveTo point")).collect();
                let controls = &qpts[..qpts.len() - 1];
                if controls.is_empty() {
                    pos = qpts[qpts.len() - 1];
                    continue;
                }
                let mut ends: Vec<Pt> = (0..controls.len() - 1)
                    .map(|i| ((controls[i].0 + controls[i + 1].0) / 2.0, (controls[i].1 + controls[i + 1].1) / 2.0))
                    .collect();
                ends.push(qpts[qpts.len() - 1]);
                for (q, end) in controls.iter().zip(ends) {
                    flatten_quad(&mut cur, pos, *q, end, tol);
                    pos = end;
                }
            }
            Op::ClosePath | Op::EndPath => {
                if *op == Op::ClosePath && !cur.is_empty() && *cur.last().unwrap() != start {
                    cur.push(start);
                }
                if !cur.is_empty() {
                    contours.push(std::mem::take(&mut cur));
                }
                pos = start;
            }
        }
    }
    if !cur.is_empty() {
        contours.push(cur);
    }
    contours
}
