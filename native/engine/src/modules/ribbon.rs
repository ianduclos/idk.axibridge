//! `ribbon` <- axibridge/effects/ribbon.py (+ `_ribbon_profile.py`,
//! `_ribbon_geometry.py`, `_ribbon_fracture.py`: [`super::ribbon_profile`],
//! [`super::ribbon_geometry`]).
//!
//! Open paths (scaled to 4 units/mm, consecutive duplicates dropped) are
//! resampled into a spine, framed, given two seeded width profiles, and
//! built into strand lanes (spine or edge interpolation, corner envelopes),
//! with optional silhouettes (`unary_union` of sweep triangles), self masks
//! and inter-path masks; output strands, outlines or filled solids.
//! Closed or one-point paths pass through. Pydantic's unvalidated int
//! defaults (`width=6`, `wavelength=30`, ...) only ever meet floats here, so
//! they are read as floats.

use crate::context::EffectContext;
use crate::geom::poly::{self, Geom, GeomLike, POLYGON};
use crate::geom::{Path, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat;
use crate::registry::EffectModule;

use super::ribbon_geometry::{self as rg, Corner, Node};
use super::ribbon_profile::{make_profiles, ProfileParams};

const SCALE: f64 = 4.0;
const MAX_STEPS: i64 = 512;
const MAX_POINTS: i64 = 1_000_000;

pub struct RibbonParams {
    pub width: f64,
    pub wavelength: f64,
    pub independent_wavelengths: bool,
    pub wavelength_right: f64,
    pub relation: String,
    pub taper: f64,
    pub seed: i64,
    pub seed_b: i64,
    pub seed_blend: f64,
    pub rhythm: String,
    pub spacing_variation: f64,
    pub height_variation: f64,
    pub phrasing: f64,
    pub variation: f64,
    pub crest_softening: f64,
    pub smoothing_variation: f64,
    pub interpolation: String,
    pub fractured_edges: bool,
    pub steps: i64,
    pub auto_density: bool,
    pub width_by_length: bool,
    pub remove_outer: i64,
    pub output: String,
    pub merge_overlaps: bool,
    pub solid_occluder: bool,
    pub mask_overlaps: bool,
    pub reverse_order: bool,
}

impl FromParams for RibbonParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(RibbonParams {
            width: r.float_int_default("width", 6, ge_le(0.0, 40.0))?.v,
            wavelength: r.float_int_default("wavelength", 30, ge_le(0.5, 200.0))?.v,
            independent_wavelengths: r.bool("independent_wavelengths", false)?,
            wavelength_right: r.float_int_default("wavelength_right", 45, ge_le(0.5, 200.0))?.v,
            relation: r.choice("relation", "related", &["mirrored", "related", "independent"])?,
            taper: r.float("taper", 0.12, ge_le(0.0, 0.49))?,
            seed: r.int("seed", 7, ge_le(0.0, 4294967295.0))?,
            seed_b: r.int("seed_b", 19, ge_le(0.0, 4294967295.0))?,
            seed_blend: r.float_int_default("seed_blend", 0, ge_le(0.0, 1.0))?.v,
            rhythm: r.choice("rhythm", "phrased", &["phrased", "legacy"])?,
            spacing_variation: r.float("spacing_variation", 0.75, ge_le(0.0, 1.0))?,
            height_variation: r.float("height_variation", 0.75, ge_le(0.0, 1.0))?,
            phrasing: r.float("phrasing", 0.7, ge_le(0.0, 1.0))?,
            variation: r.float("variation", 0.75, ge_le(0.0, 1.0))?,
            crest_softening: r.float("crest_softening", 0.055, ge_le(0.0, 0.2))?,
            smoothing_variation: r.float_int_default("smoothing_variation", 0, ge_le(0.0, 1.0))?.v,
            interpolation: r.choice("interpolation", "spine", &["spine", "edges"])?,
            fractured_edges: r.bool("fractured_edges", false)?,
            steps: r.int("steps", 10, ge_le(1.0, 512.0))?,
            auto_density: r.bool("auto_density", false)?,
            width_by_length: r.bool("width_by_length", false)?,
            remove_outer: r.int("remove_outer", 0, ge_le(0.0, 511.0))?,
            output: r.choice("output", "strands", &["strands", "outline", "solid"])?,
            merge_overlaps: r.bool("merge_overlaps", true)?,
            solid_occluder: r.bool("solid_occluder", false)?,
            mask_overlaps: r.bool("mask_overlaps", false)?,
            reverse_order: r.bool("reverse_order", false)?,
        })
    }
}

fn smooth(t: f64) -> f64 {
    t * t * (3.0 - 2.0 * t)
}

/// `_taper(s, total, amount)`
fn taper(s: f64, total: f64, amount: f64) -> f64 {
    let edge = pyfloat::max(1e-9, total * amount);
    let a = smooth(pyfloat::max(0.0, pyfloat::min(1.0, s / edge)));
    let b = smooth(pyfloat::max(0.0, pyfloat::min(1.0, (total - s) / edge)));
    pyfloat::min(pyfloat::min(1.0, a), b)
}

/// `_points(path)`: scaled, consecutive duplicates dropped
fn points(path: &Path) -> Vec<Pt> {
    let mut out: Vec<Pt> = Vec::with_capacity(path.points.len());
    for &(x, y) in &path.points {
        let p = (x * SCALE, y * SCALE);
        if out.last() != Some(&p) {
            out.push(p);
        }
    }
    out
}

struct Prepared {
    spine: Vec<Pt>,
    ss: Vec<f64>,
    total: f64,
    frame: Vec<Pt>,
    corners: Vec<Corner>,
    widths: [Vec<f64>; 2],
    width: f64,
    required: i64,
}

fn prepare(pts: &[Pt], p: &RibbonParams, ctx: &EffectContext) -> Result<Prepared, String> {
    let width = p.width * SCALE;
    let wavelength = p.wavelength * SCALE;
    let wavelength_right = p.wavelength_right * SCALE;
    let wave = if p.independent_wavelengths { pyfloat::min(wavelength, wavelength_right) } else { wavelength };
    let (spine, ss, total) = rg::sample_polyline(pts, pyfloat::min(2.0, wave / 12.0))?;
    let frame = if p.fractured_edges { rg::frames(&spine) } else { rg::curve_frames(pts, &spine, &ss) };
    let corners = rg::sharp_corners(&spine, &ss);
    let ctx_seed = ctx.seed as u64;
    let seed_a = (p.seed as u64 ^ ctx_seed) & 0xFFFF_FFFF;
    let seed_b = (p.seed_b as u64 ^ ctx_seed) & 0xFFFF_FFFF;
    let pp = ProfileParams {
        variation: p.variation,
        wavelength,
        wavelength_right,
        spacing_variation: p.spacing_variation,
        height_variation: p.height_variation,
        phrasing: p.phrasing,
        crest_softening: p.crest_softening,
        smoothing_variation: p.smoothing_variation,
        phrased: p.rhythm == "phrased",
        independent_wavelengths: p.independent_wavelengths,
        relation: p.relation.clone(),
    };
    let a = make_profiles(total, &pp, seed_a);
    let b = if seed_a == seed_b { a.clone() } else { make_profiles(total, &pp, seed_b) };
    let t = p.seed_blend;
    let tap: Vec<f64> = ss.iter().map(|&s| width * taper(s, total, p.taper)).collect();
    let sample = |pr: &super::ribbon_profile::Profile| -> Vec<f64> {
        ss.iter().zip(&tap).map(|(&s, &g)| pr.at(s) * g).collect()
    };
    let samples_a = [sample(&a.0), sample(&a.1)];
    let samples_b = [sample(&b.0), sample(&b.1)];
    let mut widths: [Vec<f64>; 2] = [vec![], vec![]];
    for k in 0..2 {
        let (aa, bb) = (&samples_a[k], &samples_b[k]);
        let mut values = if t == 0.0 || seed_a == seed_b {
            aa.clone()
        } else if t == 1.0 {
            bb.clone()
        } else {
            let mut v: Vec<f64> = aa.iter().zip(bb).map(|(x, y)| x + (y - x) * t).collect();
            let target = rg::list_max(aa) + (rg::list_max(bb) - rg::list_max(aa)) * t;
            let peak = rg::list_max(&v);
            if peak > 1e-12 {
                v = v.iter().map(|x| x * target / peak).collect();
            }
            v
        };
        let n = values.len();
        values[0] = 0.0;
        values[n - 1] = 0.0;
        widths[k] = values;
    }
    let mut required = p.steps;
    if p.auto_density && p.output == "strands" {
        let pen_width = ctx.line_diameter_mm * SCALE;
        let left = pyfloat::max(rg::list_max(&samples_a[0]), rg::list_max(&samples_b[0]));
        let right = pyfloat::max(rg::list_max(&samples_a[1]), rg::list_max(&samples_b[1]));
        let hs: Vec<f64> = frame.iter().map(|n| pyfloat::hypot(n.0, n.1)).collect();
        let max_frame = rg::list_max(&hs);
        let edges = p.interpolation == "edges";
        let span = (if edges { left + right } else { pyfloat::max(left, right) }) * max_frame;
        let intervals = (span / (pen_width * 0.9)).ceil() as i64;
        required = 1i64.max(if edges { ((intervals + 1) as f64 / 2.0).ceil() as i64 } else { intervals });
        if required > MAX_STEPS {
            return Err("ValueError: Ribbon pen density exceeds 512 strands per side; reduce amplitude or use a wider pen".into());
        }
    }
    Ok(Prepared { spine, ss, total, frame, corners, widths, width, required })
}

struct Built {
    strokes: Vec<Vec<Pt>>,
    shape: Option<Geom>,
    raw: Vec<Pt>,
}

fn construct(d: &Prepared, p: &RibbonParams, steps: i64, retained: i64) -> Result<Built, String> {
    let (spine, ss, frame) = (&d.spine, &d.ss, &d.frame);
    let (mut left, mut right) = (d.widths[0].clone(), d.widths[1].clone());
    let edges = p.interpolation == "edges";
    if edges && !p.fractured_edges {
        let (l, r) = rg::balance_edge_widths(&left, &right, ss, &d.corners, d.width);
        left = l;
        right = r;
    }
    let side = |widths: &[f64]| -> Result<Vec<Node>, String> {
        let mut nodes: Vec<Node> = spine.iter().zip(frame).zip(widths).zip(ss)
            .map(|(((pt, n), &w), &s)| Node { p: (pt.0 + n.0 * w, pt.1 + n.1 * w), s }).collect();
        let n = nodes.len();
        nodes[0].p = spine[0];
        nodes[n - 1].p = spine[spine.len() - 1];
        if d.corners.is_empty() {
            return Ok(nodes);
        }
        if edges && p.fractured_edges {
            rg::fractured_envelope(&nodes, spine, ss, &d.corners, d.width)
        } else {
            rg::envelope(&nodes, spine, ss, &d.corners, d.width)
        }
    };
    let spine_nodes: Vec<Node> = spine.iter().zip(ss).map(|(&p, &s)| Node { p, s }).collect();
    let mut lanes: Vec<Vec<Node>> = Vec::new();
    let anchor: Vec<Node>;
    if edges {
        let count = 2 * steps;
        for i in (steps - retained)..(count - (steps - retained)) {
            let w: Vec<f64> = left.iter().zip(&right).map(|(a, b)| a + (-b - a) * i as f64 / (count - 1) as f64).collect();
            lanes.push(side(&w)?);
        }
        let w: Vec<f64> = left.iter().zip(&right).map(|(a, b)| (a - b) / 2.0).collect();
        anchor = side(&w)?;
    } else {
        for i in (1..=retained).rev() {
            let w: Vec<f64> = left.iter().map(|w| w * i as f64 / steps as f64).collect();
            lanes.push(side(&w)?);
        }
        lanes.push(spine_nodes.clone());
        for i in 1..=retained {
            let w: Vec<f64> = right.iter().map(|w| -w * i as f64 / steps as f64).collect();
            lanes.push(side(&w)?);
        }
        anchor = spine_nodes;
    }
    let (left_nodes, right_nodes) = (&lanes[0], &lanes[lanes.len() - 1]);
    let shape = if p.output != "strands" || p.solid_occluder || p.mask_overlaps {
        Some(rg::silhouette(left_nodes, right_nodes, &anchor)?)
    } else {
        None
    };
    let strokes = if p.output == "strands" && p.mask_overlaps {
        rg::self_mask(&lanes, left_nodes, right_nodes, ss, &d.corners, d.width, p.reverse_order)?
    } else {
        lanes.iter().map(|lane| lane.iter().map(|n| n.p).collect()).collect()
    };
    let mut raw: Vec<Pt> = left_nodes.iter().map(|n| n.p).collect();
    raw.extend(right_nodes.iter().rev().map(|n| n.p));
    if raw[raw.len() - 1] != raw[0] {
        raw.push(raw[0]);
    }
    Ok(Built { strokes, shape, raw })
}

/// `_rings(shape)`
fn rings(shape: &Geom) -> Vec<Vec<Pt>> {
    if shape.is_empty() {
        return Vec::new();
    }
    let polys: Vec<poly::GeomRef> = if shape.type_id() == POLYGON { vec![shape.view()] } else {
        shape.parts().into_iter().filter(|g| g.type_id() == POLYGON).collect()
    };
    let mut out = Vec::new();
    for pg in polys {
        out.push(pg.exterior().coords());
        for r in pg.interiors() {
            out.push(r.coords());
        }
    }
    out
}

fn to_path(pts: &[Pt], filled: bool) -> Path {
    Path::new(pts.iter().map(|&(x, y)| (x / SCALE, y / SCALE)).collect(), filled)
}

pub struct Ribbon;

impl EffectModule for Ribbon {
    type P = RibbonParams;
    const ID: &'static str = "ribbon";

    fn apply(paths: &[Path], p: &RibbonParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("ribbon")
    }

    fn try_apply(paths: &[Path], p: &RibbonParams, ctx: &EffectContext) -> Result<Vec<Path>, String> {
        let mut bypass: Vec<Path> = Vec::new();
        let mut prepared: Vec<Prepared> = Vec::new();
        for path in paths {
            let pts = points(path);
            if path.is_closed() || pts.len() < 2 {
                bypass.push(path.clone());
            } else {
                prepared.push(prepare(&pts, p, ctx)?);
            }
        }
        if prepared.is_empty() {
            return Ok(paths.to_vec());
        }
        let steps = prepared.iter().map(|d| d.required).max().unwrap();
        let longest = prepared.iter().map(|d| d.total).fold(f64::NAN, |m, t| if m.is_nan() { t } else { pyfloat::max(m, t) });
        let counts: Vec<i64> = prepared.iter().map(|d| {
            let k = if p.width_by_length { (steps as f64 * d.total / longest - 1e-10).ceil() as i64 } else { steps };
            1i64.max(k.min(steps - p.remove_outer))
        }).collect();
        let interp_spine = (p.interpolation == "spine") as i64;
        let estimate: i64 = prepared.iter().zip(&counts).map(|(d, &k)| d.spine.len() as i64 * (2 * k + interp_spine)).sum();
        if estimate > MAX_POINTS {
            return Err("ValueError: Ribbon exceeds one million points; reduce strand density or simplify the source paths".into());
        }
        let mut built = Vec::with_capacity(prepared.len());
        for (d, &c) in prepared.iter().zip(&counts) {
            built.push(construct(d, p, steps, c)?);
        }
        if p.mask_overlaps && p.output == "strands" && built.len() > 1 {
            for i in 0..built.len() {
                let blockers: Vec<&Geom> = built.iter().enumerate()
                    .filter(|(j, _)| if p.reverse_order { *j < i } else { *j > i })
                    .map(|(_, r)| r.shape.as_ref().expect("mask_overlaps builds shapes")).collect();
                if !blockers.is_empty() {
                    let mask = poly::unary_union(blockers)?;
                    built[i].strokes = rg::clip_paths(&built[i].strokes, &mask)?;
                }
            }
        }
        let need_fill = p.solid_occluder || p.output == "solid";
        let merged = if need_fill || (p.output != "strands" && p.merge_overlaps) {
            poly::unary_union(built.iter().filter_map(|r| r.shape.as_ref()))?
        } else {
            Geom::empty_collection()
        };
        let mut out = bypass;
        if p.output == "strands" {
            for r in &built {
                for s in &r.strokes {
                    if s.len() > 1 {
                        out.push(to_path(s, false));
                    }
                }
            }
            if need_fill {
                out.extend(rings(&merged).iter().map(|r| to_path(r, true)));
            }
        } else if p.merge_overlaps || need_fill {
            out.extend(rings(&merged).iter().map(|r| to_path(r, need_fill)));
        } else {
            out.extend(built.iter().map(|r| to_path(&r.raw, false)));
        }
        Ok(out)
    }
}
