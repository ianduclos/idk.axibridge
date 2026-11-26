//! The compositor: `axibridge/compose.py` `resolve_project()`.
//!
//! `resolved = occlusion(regions(effects(transform(source))))`, per layer:
//!
//! 1. `groups.placed_project`: every non-tween layer's transform is
//!    `mul(world(group chain), transform)` and its visibility the group
//!    chain's (`groups.visible`); `mul` is ported literally (an identity
//!    product turns a `-0.0` into `+0.0`, which reaches the coordinates).
//! 2. shape every visible, non-region, non-animation-owned layer:
//!    `transform_paths` then the enabled effects with its `EffectContext`
//!    (translation = placed (e, f), seed = `effect_seed` or
//!    `sha256(id)[:4]` big-endian, page = the paper guide, pen line diameter).
//! 3. regions, bottom to top: the region's placed silhouette (`build_mask`,
//!    margin 0) clips every shaped layer below; `cut` = outside pieces +
//!    the region's effect stack over the inside pieces, `continuous` =
//!    `region_stitch_paths`.
//! 4. occlusion, top to bottom, with a global channel and one per group
//!    letter; a receiver is clipped by `unary_union` of the global channel and
//!    every group channel it listens to; an occluder folds its mask
//!    (`build_mask` with its margin) into each channel it targets.
//!
//! [`resolve_project`] is uncached; a [`Resolver`] holds Python's caches
//! (content-keyed, see [`crate::cache`]) across resolves. Exact mode (the
//! default) issues Python's GEOS calls through [`crate::geom::poly`] with the
//! same arguments and consumes them in the same order, including shapely 2's
//! in-place `prepare` state, which [`clip_paths`] leaves on the mask exactly
//! as Python does; per-path and per-layer work runs in parallel and is
//! assembled in input order. Fast mode ([`ResolveOptions::fast`]) swaps in
//! the routes of PORTING.md "Two modes".
//!
//! Input: the project as `Project.model_dump(mode="json")` (= the saved
//! `project.json` structure), pen line diameters by pen id, and the source
//! geometry per layer id (what `Session.resolved()` hands `resolve_project`).
//! A layer that would need something not ported makes the whole resolve
//! return [`Resolve::Unsupported`] with the blocking module ids.

use std::collections::{BTreeSet, HashMap};
use std::sync::{Arc, Mutex};

use rayon::prelude::*;
use serde_json::Value;

use crate::cache::{paths_bytes, Hashed, Hasher128, Key, Kind, Stats, Store};
use crate::context::{EffectContext, Exactness};
use crate::geom::fast::{self, EdgeMask, Shapes};
use crate::geom::poly::{self, Buffer, Frozen, Geom, GeomLike, GeomOps, ReadOnly, LINESTRING, MULTIPOLYGON, POLYGON};
use crate::geom::{is_closed, Path, Pt};
use crate::pyfloat;

/// The DEFAULT bed (the AxiDraw V3's): a project carries its own (`Project.bed`, [`project_bed`]).
pub const BED_WIDTH: f64 = 300.0;
pub const BED_HEIGHT: f64 = 218.0;

/// `compose.project_bed`: (width, height) of a project JSON's `bed`, the default bed when it has
/// none (a project saved before the field existed).
pub fn project_bed(v: &Value) -> (f64, f64) {
    let bed = v.get("bed");
    let n = |k: &str, d: f64| bed.and_then(|b| b.get(k)).and_then(Value::as_f64).unwrap_or(d);
    (n("width", BED_WIDTH), n("height", BED_HEIGHT))
}
pub const DEFAULT_LINE_DIAMETER_MM: f64 = 0.2;
const DEDUPE_EPS: f64 = 1e-7;

/// `compose.Affine`: x' = a x + c y + e, y' = b x + d y + f.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Affine {
    pub a: f64,
    pub b: f64,
    pub c: f64,
    pub d: f64,
    pub e: f64,
    pub f: f64,
}

impl Default for Affine {
    fn default() -> Self {
        Affine { a: 1.0, b: 0.0, c: 0.0, d: 1.0, e: 0.0, f: 0.0 }
    }
}

impl Affine {
    pub fn from_json(v: Option<&Value>) -> Result<Affine, String> {
        let mut t = Affine::default();
        if let Some(m) = v.and_then(Value::as_object) {
            for (k, slot) in [("a", &mut t.a), ("b", &mut t.b), ("c", &mut t.c), ("d", &mut t.d), ("e", &mut t.e),
                              ("f", &mut t.f)] {
                if let Some(x) = m.get(k) {
                    *slot = x.as_f64().ok_or_else(|| format!("transform.{k}: not a number"))?;
                }
            }
        }
        Ok(t)
    }

    #[inline]
    pub fn apply(&self, x: f64, y: f64) -> Pt {
        (self.a * x + self.c * y + self.e, self.b * x + self.d * y + self.f)
    }
}

/// `groups.mul`, literally.
pub fn mul(l: &Affine, r: &Affine) -> Affine {
    Affine {
        a: l.a * r.a + l.c * r.b,
        b: l.b * r.a + l.d * r.b,
        c: l.a * r.c + l.c * r.d,
        d: l.b * r.c + l.d * r.d,
        e: l.a * r.e + l.c * r.f + l.e,
        f: l.b * r.e + l.d * r.f + l.f,
    }
}

pub struct EffectStep {
    pub effect: String,
    pub enabled: bool,
    pub params: Value,
}

pub struct CanvasLayer {
    pub id: String,
    pub group_id: Option<String>,
    pub inherited_visible: bool,
    pub animation_owner_id: Option<String>,
    pub visible: bool,
    pub draw: bool,
    pub source_type: String,
    pub generator: Option<String>,
    pub transform: Affine,
    pub effects: Vec<EffectStep>,
    pub effect_seed: Option<i64>,
    pub pen_id: Option<String>,
    pub occluder: bool,
    pub receives_occlusion: bool,
    pub occlude_groups: Vec<String>,
    pub receives_groups: Vec<String>,
    pub region: bool,
    pub region_continuous: bool,
    pub occlusion_margin_mm: f64,
    /// A tween's `tween_input_transform` (its effect origin inside groups: [`Project::effect_origins`]).
    pub tween_input_transform: Affine,
}

pub struct LayerGroup {
    pub id: String,
    pub parent_id: Option<String>,
    pub visible: bool,
    pub inherited_visible: bool,
    pub transform: Affine,
}

pub struct Project {
    pub layers: Vec<CanvasLayer>,
    pub groups: Vec<LayerGroup>,
    pub page: (f64, f64, f64, f64),
}

fn opt_str(v: Option<&Value>) -> Option<String> {
    v.and_then(Value::as_str).map(String::from)
}

fn bool_or(v: Option<&Value>, d: bool) -> bool {
    v.and_then(Value::as_bool).unwrap_or(d)
}

fn str_list(v: Option<&Value>) -> Vec<String> {
    v.and_then(Value::as_array).map(|a| a.iter().filter_map(|x| x.as_str().map(String::from)).collect())
        .unwrap_or_default()
}

impl Project {
    /// From `Project.model_dump(mode="json")` (the saved `project.json`).
    pub fn from_json(v: &Value) -> Result<Project, String> {
        let mut layers = Vec::new();
        for l in v.get("layers").and_then(Value::as_array).ok_or("project.layers")? {
            let src = l.get("source").ok_or("layer.source")?;
            let mut effects = Vec::new();
            for s in l.get("effects").and_then(Value::as_array).into_iter().flatten() {
                effects.push(EffectStep {
                    effect: s.get("effect").and_then(Value::as_str).ok_or("effect id")?.to_string(),
                    enabled: bool_or(s.get("enabled"), true),
                    params: s.get("params").cloned().unwrap_or_else(|| Value::Object(Default::default())),
                });
            }
            let legacy = opt_str(l.get("occlusion_group"));
            let mut occlude_groups = str_list(l.get("occlude_groups"));
            let mut receives_groups = str_list(l.get("receives_groups"));
            if let Some(g) = legacy {
                if l.get("occlude_groups").is_none() { occlude_groups = vec![g.clone()]; }
                if l.get("receives_groups").is_none() { receives_groups = vec![g]; }
            }
            layers.push(CanvasLayer {
                id: l.get("id").and_then(Value::as_str).ok_or("layer.id")?.to_string(),
                group_id: opt_str(l.get("group_id")),
                inherited_visible: bool_or(l.get("inherited_visible"), true),
                animation_owner_id: opt_str(l.get("animation_owner_id")),
                visible: bool_or(l.get("visible"), true),
                draw: bool_or(l.get("draw"), true),
                source_type: src.get("type").and_then(Value::as_str).ok_or("source.type")?.to_string(),
                generator: opt_str(src.get("generator")),
                transform: Affine::from_json(l.get("transform"))?,
                effects,
                effect_seed: l.get("effect_seed").and_then(Value::as_i64),
                pen_id: opt_str(l.get("pen_id")),
                occluder: bool_or(l.get("occluder"), false),
                receives_occlusion: bool_or(l.get("receives_occlusion"), true),
                occlude_groups,
                receives_groups,
                region: bool_or(l.get("region"), false),
                region_continuous: l.get("region_boundary").and_then(Value::as_str) == Some("continuous"),
                occlusion_margin_mm: l.get("occlusion_margin_mm").and_then(Value::as_f64).unwrap_or(0.0),
                tween_input_transform: match l.get("tween_input_transform") {
                    None | Some(Value::Null) => Affine::default(),
                    v => Affine::from_json(v)?,
                },
            });
        }
        let mut groups = Vec::new();
        for g in v.get("groups").and_then(Value::as_array).into_iter().flatten() {
            groups.push(LayerGroup {
                id: g.get("id").and_then(Value::as_str).ok_or("group.id")?.to_string(),
                parent_id: opt_str(g.get("parent_id")),
                visible: bool_or(g.get("visible"), true),
                inherited_visible: bool_or(g.get("inherited_visible"), true),
                transform: Affine::from_json(g.get("transform"))?,
            });
        }
        // guide_page: the paper guide, else the full bed
        let page = match v.get("guide") {
            Some(g) if g.is_object() => {
                let n = |k: &str, d: f64| g.get(k).and_then(Value::as_f64).unwrap_or(d);
                (n("x", 0.0), n("y", 0.0), n("width", 297.0), n("height", 210.0))
            }
            _ => {
                let (w, h) = project_bed(v);
                (0.0, 0.0, w, h)
            }
        };
        Ok(Project { layers, groups, page })
    }

    fn group(&self, gid: &str) -> Result<&LayerGroup, String> {
        self.groups.iter().find(|g| g.id == gid).ok_or_else(|| format!("unknown group: {gid}"))
    }

    /// `groups.chain`: root first.
    pub(crate) fn chain(&self, gid: Option<&str>) -> Result<Vec<&LayerGroup>, String> {
        let mut out: Vec<&LayerGroup> = Vec::new();
        let mut cur = gid.map(String::from);
        while let Some(id) = cur {
            if out.iter().any(|g| g.id == id) {
                return Err("group cycle".into());
            }
            let g = self.group(&id)?;
            out.push(g);
            cur = g.parent_id.clone();
        }
        out.reverse();
        Ok(out)
    }

    /// `groups.placed_project` (non-tween layers; tweens are unsupported):
    /// placed transform and visibility per layer, in layer order.
    pub fn placed(&self) -> Result<Vec<(Affine, bool)>, String> {
        let mut out = Vec::with_capacity(self.layers.len());
        for l in &self.layers {
            let ch = self.chain(l.group_id.as_deref())?;
            let mut world = Affine::default();
            for g in &ch {
                world = mul(&world, &g.transform);
            }
            let tf = if l.source_type == "tween" { l.transform } else { mul(&world, &l.transform) };
            let vis = l.visible && l.inherited_visible && ch.iter().all(|g| g.visible && g.inherited_visible);
            out.push((tf, vis));
        }
        Ok(out)
    }

    /// `placed_project`'s `_effect_translation`: a tween inside groups (or with an input transform) runs its
    /// effects from `mul(world(group), mul(transform, tween_input_transform))`'s translation when that differs from
    /// its own; layer id -> origin, only for those.
    pub fn effect_origins(&self) -> Result<HashMap<String, (f64, f64)>, String> {
        let mut out = HashMap::new();
        for l in self.layers.iter().filter(|l| l.source_type == "tween") {
            let mut world = Affine::default();
            for g in self.chain(l.group_id.as_deref())? {
                world = mul(&world, &g.transform);
            }
            let o = mul(&world, &mul(&l.transform, &l.tween_input_transform));
            if (o.e, o.f) != (l.transform.e, l.transform.f) {
                out.insert(l.id.clone(), (o.e, o.f));
            }
        }
        Ok(out)
    }
}

/// `compose._layer_seed` / `layer_effect_seed`.
pub fn layer_effect_seed(layer: &CanvasLayer) -> i64 {
    layer.effect_seed.unwrap_or_else(|| {
        let d = crate::sha256::sha256(layer.id.as_bytes());
        u32::from_be_bytes([d[0], d[1], d[2], d[3]]) as i64
    })
}

pub fn transform_paths(paths: &[Path], t: &Affine) -> Vec<Path> {
    paths.iter().map(|p| Path::new(p.points.iter().map(|&(x, y)| t.apply(x, y)).collect(), p.filled)).collect()
}

/// `compose._apply_effect_stack`
pub fn apply_effect_stack(paths: Vec<Path>, steps: &[EffectStep], ctx: &EffectContext) -> Result<Vec<Path>, String> {
    apply_effect_stack_with(paths, steps, ctx, None)
}

/// The start of the error a [`ForeignEffects`] hook returns when a step cannot run now (no
/// Python, no memo): the resolve leaves that layer out and lists it in `waiting`.
pub const WAITS: &str = "\u{1}waits for Python";

/// Effects the Rust engine lacks, run by the caller (the document's Python door,
/// native/DOCUMENT.md F3) with the step's full context. A resolve that has one treats such
/// effects as available; a step whose hook answers [`WAITS`] leaves its layer (or a region's
/// effect on the layers below it) out of that resolve, and the layer's id lands in `waiting`.
#[derive(Clone)]
pub struct ForeignEffects {
    #[allow(clippy::type_complexity)]
    pub apply: Arc<dyn Fn(&str, &Value, &[Path], &EffectContext) -> Result<Vec<Path>, String> + Send + Sync>,
    pub waiting: Arc<Mutex<BTreeSet<String>>>,
}

impl std::fmt::Debug for ForeignEffects {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("ForeignEffects")
    }
}

impl PartialEq for ForeignEffects {
    fn eq(&self, other: &Self) -> bool {
        Arc::ptr_eq(&self.apply, &other.apply)
    }
}

fn waits(e: &str) -> bool {
    e.starts_with(WAITS) || e.contains(WAITS)
}

/// [`apply_effect_stack`], with the effects Rust lacks run by `foreign`.
pub fn apply_effect_stack_with(paths: Vec<Path>, steps: &[EffectStep], ctx: &EffectContext, foreign: Option<&ForeignEffects>)
                               -> Result<Vec<Path>, String> {
    let mut paths = paths;
    for st in steps {
        if !st.enabled {
            continue;
        }
        paths = match foreign {
            Some(f) if crate::registry::get_effect(&st.effect).is_none() => (f.apply)(&st.effect, &st.params, &paths, ctx),
            _ => crate::registry::run_effect(&st.effect, &st.params, &paths, ctx),
        }
        .map_err(|e| format!("effect {}: {e}", st.effect))?;
    }
    Ok(paths)
}

/// `compose.build_mask`: filled closed paths as even-odd polygons, every
/// other path as a round band at the pen's half width, unioned, then
/// buffered by the signed margin. `None` when empty. (Exact.)
pub fn build_mask(shaped: &[Path], line_diameter_mm: f64, margin_mm: f64) -> Result<Option<Geom>, String> {
    build_mask_with(shaped, line_diameter_mm, margin_mm, Exactness::Exact)
}

enum MaskItem {
    Fill(Geom),
    Stroke(Geom),
    Skip,
}

/// [`build_mask`] in either mode. Both: the per-path polygons / bands and the
/// fill depths (`covers` of each fill's representative point by the larger
/// fills, with a bounding-box reject that cannot change a `covers` answer)
/// are computed in parallel, then consumed in Python's order, so the GEOS
/// calls that build the mask, and the first error, are Python's. Fast also
/// folds each run of same-parity fills with one `unary_union` (set-equal:
/// unions commute within a run, `A - B - C = A - (B | C)`) and the final union
/// as a tree of `unary_union`s (M3).
pub fn build_mask_with(shaped: &[Path], line_diameter_mm: f64, margin_mm: f64, ex: Exactness)
                       -> Result<Option<Geom>, String> {
    let geoms = mask_pieces(shaped, line_diameter_mm, ex)?;
    if geoms.is_empty() {
        return Ok(None);
    }
    let prof = crate::geom::rpoly::prof_on();
    let t0 = std::time::Instant::now();
    let mut mask = if ex.is_fast() { tree_union(&geoms)? } else { poly::unary_union(&geoms)? };
    if prof {
        eprintln!("prof     build_mask union {:8.1} ms", t0.elapsed().as_secs_f64() * 1e3);
    }
    if margin_mm != 0.0 {
        mask = mask.buffer(margin_mm, &Buffer::METHOD)?;
    }
    Ok(if mask.is_empty() { None } else { Some(mask) })
}

/// Fast (rsperf, `rpoly::rust_route`): the occluder mask as its pieces (the
/// fill mask, then every stroke band, each a valid polygon), never unioned:
/// a [`FastMask::new_any`]. With a margin the union is built as before (a
/// negative margin is not a per-piece buffer).
pub fn build_mask_lazy(shaped: &[Path], line_diameter_mm: f64, margin_mm: f64) -> Result<Option<FastMask>, String> {
    if margin_mm != 0.0 {
        return Ok(build_mask_with(shaped, line_diameter_mm, margin_mm, Exactness::Fast)?.map(|g| FastMask::from_geom(&g)));
    }
    let geoms = mask_pieces(shaped, line_diameter_mm, Exactness::Fast)?;
    let shapes: Shapes = geoms.iter().flat_map(|g| fast::shapes_of(g)).collect();
    Ok(if shapes.is_empty() { None } else { Some(FastMask::new_any(shapes)) })
}

/// The pieces [`build_mask_with`] unions: the fill mask (if any) first, then
/// the stroke bands, in Python's order.
fn mask_pieces(shaped: &[Path], line_diameter_mm: f64, ex: Exactness) -> Result<Vec<Geom>, String> {
    let half = pyfloat::max(line_diameter_mm, 0.01) / 2.0;
    let prof = crate::geom::rpoly::prof_on();
    let t0 = std::time::Instant::now();
    let lap = |what: &str| if prof { eprintln!("prof     build_mask {what:>8} {:8.1} ms", t0.elapsed().as_secs_f64() * 1e3) };
    // `.buffer(d)` METHOD calls: quad_segs=16 (not shapely.buffer's 8)
    let dflt = Buffer::METHOD;
    let items: Vec<Result<MaskItem, String>> = shaped.par_iter().with_min_len(4).map(|p| {
        let pts = &p.points;
        if p.filled && p.is_closed() {
            let mut poly = Geom::polygon(pts)?;
            if !poly.is_valid()? {
                poly = poly.buffer(0.0, &dflt)?;
            }
            Ok(if poly.is_empty() { MaskItem::Skip } else { MaskItem::Fill(poly) })
        } else if pts.len() >= 2 {
            Ok(MaskItem::Stroke(Geom::line_string(pts)?.buffer(half, &dflt)?))
        } else if let Some(&(x, y)) = pts.first() {
            Ok(MaskItem::Stroke(Geom::point(x, y).buffer(half, &dflt)?))
        } else {
            Ok(MaskItem::Skip)
        }
    }).collect();
    lap("items");
    let mut fill_polys: Vec<Geom> = Vec::new();
    let mut stroke_geoms: Vec<Geom> = Vec::new();
    for it in items {
        match it? {
            MaskItem::Fill(g) => fill_polys.push(g),
            MaskItem::Stroke(g) => stroke_geoms.push(g),
            MaskItem::Skip => {}
        }
    }
    let mut geoms: Vec<Geom> = Vec::new();
    if !fill_polys.is_empty() {
        // sorted(key=area, reverse=True): stable, equal areas keep input order
        let areas: Vec<f64> = fill_polys.iter().map(|g| g.area()).collect();
        let mut order: Vec<usize> = (0..fill_polys.len()).collect();
        order.sort_by(|&i, &j| areas[j].partial_cmp(&areas[i]).unwrap_or(std::cmp::Ordering::Equal));
        let ro: Vec<ReadOnly> = fill_polys.iter().map(|g| g.read_only()).collect();
        let boxes: Vec<(f64, f64, f64, f64)> = fill_polys.iter().map(|g| g.bounds()).collect();
        let depths: Vec<Result<usize, String>> = (0..order.len()).into_par_iter().map(|k| {
            let pt = ro[order[k]].get().representative_point()?;
            let at = pt.coords().first().copied();
            let mut depth = 0usize;
            for &j in &order[..k] {
                if let Some((px, py)) = at {
                    let b = boxes[j];
                    if px < b.0 || px > b.2 || py < b.1 || py > b.3 {
                        continue;
                    }
                }
                if ro[j].get().covers_plain(&pt)? {
                    depth += 1;
                }
            }
            Ok(depth)
        }).collect();
        drop(ro);
        lap("depths");
        let mut fill_mask: Option<Geom> = None;
        if ex.is_fast() {
            let mut k = 0;
            while k < order.len() {
                let par = depths[k].clone()? % 2;
                let mut e = k + 1;
                while e < order.len() && matches!(depths[e], Ok(d) if d % 2 == par) {
                    e += 1;
                }
                let run = if e - k == 1 { fill_polys[order[k]].clone() }
                          else { poly::unary_union(order[k..e].iter().map(|&i| &fill_polys[i]))? };
                fill_mask = if par == 0 {
                    Some(match fill_mask { None => run, Some(m) => m.union(&run)? })
                } else {
                    match fill_mask { None => None, Some(m) => Some(m.difference(&run)?) }
                };
                k = e;
            }
        } else {
            for (k, &i) in order.iter().enumerate() {
                let depth = depths[k].clone()?;
                if depth % 2 == 0 {
                    fill_mask = Some(match fill_mask {
                        None => fill_polys[i].clone(),
                        Some(m) => m.union(&fill_polys[i])?,
                    });
                } else if let Some(m) = fill_mask.take() {
                    fill_mask = Some(m.difference(&fill_polys[i])?);
                }
            }
        }
        if let Some(m) = fill_mask {
            if !m.is_empty() {
                geoms.push(m);
            }
        }
    }
    lap("fills");
    geoms.extend(stroke_geoms);
    Ok(geoms)
}

/// Fast: `unary_union` as a tree (chunks in parallel, then their union).
/// Set-equal to one `unary_union`; vertex order and starting points differ.
fn tree_union(geoms: &[Geom]) -> Result<Geom, String> {
    if geoms.len() <= 64 {
        return poly::unary_union(geoms);
    }
    let ro: Vec<ReadOnly> = geoms.iter().map(|g| g.read_only()).collect();
    let chunk = (geoms.len() / (rayon::current_num_threads() * 2)).max(32);
    let mid: Vec<Result<Geom, String>> = ro.par_chunks(chunk).map(|c| poly::unary_union(c.iter().map(|r| r.get())))
        .collect();
    let mid = mid.into_iter().collect::<Result<Vec<_>, _>>()?;
    poly::unary_union(&mid)
}

/// `compose._dedupe`
pub fn dedupe(pts: &[Pt]) -> Vec<Pt> {
    let mut out = vec![pts[0]];
    for &p in &pts[1..] {
        let l = out[out.len() - 1];
        if (p.0 - l.0).abs() > DEDUPE_EPS || (p.1 - l.1).abs() > DEDUPE_EPS {
            out.push(p);
        }
    }
    out
}

/// The LineString pieces of a GEOS result (`getattr(g, "geoms", [g])` /
/// `shapely.get_parts`), each with >= 2 coordinates, as point lists.
fn line_pieces(g: &Geom) -> Vec<Vec<Pt>> {
    g.parts().into_iter()
        .filter(|p| p.type_id() == LINESTRING)
        .map(|p| p.coords())
        .filter(|c| c.len() >= 2)
        .collect()
}

fn bbox_of(pts: &[Pt]) -> (f64, f64, f64, f64) {
    let (mut lx, mut ly, mut hx, mut hy) = (pts[0].0, pts[0].1, pts[0].0, pts[0].1);
    for &(x, y) in &pts[1..] {
        // np.minimum / np.maximum (no NaN in real geometry)
        if x < lx { lx = x; }
        if y < ly { ly = y; }
        if x > hx { hx = x; }
        if y > hy { hy = y; }
    }
    (lx, ly, hx, hy)
}

fn boxes_meet(a: (f64, f64, f64, f64), b: (f64, f64, f64, f64)) -> bool {
    !(a.2 < b.0 || a.0 > b.2 || a.3 < b.1 || a.1 > b.3)
}

/// GEOS line pieces as output paths: `_dedupe`, >= 2 points, the
/// survived-closed `filled` rule.
fn pieces_into(g: &Geom, filled: bool, out: &mut Vec<Path>) {
    for piece in line_pieces(g) {
        let d = dedupe(&piece);
        if d.len() < 2 {
            continue;
        }
        let f = filled && is_closed(&d);
        out.push(Path::new(d, f));
    }
}

/// `compose.clip_paths`: subtract a mask from pen-down geometry. Prepares the
/// mask in place (as `shapely.prepare` does). The vectorised Python's two
/// rejects (bounds, prepared `intersects`) are pure filters and are kept;
/// `_dedupe` runs on every piece (where Python skips it, it is the identity).
pub fn clip_paths(shaped: &[Path], mask: &mut Geom) -> Result<Vec<Path>, String> {
    if mask.is_empty() {
        return Ok(shaped.to_vec());
    }
    mask.prepare();
    clip_paths_shared(shaped, mask)
}

/// [`clip_paths`] on a mask that is not marked prepared afterwards (a cached
/// one): dots go through a prepared engine made for this call, as Python's
/// would through the mask it prepared.
///
/// The identical-output speedup (both modes; L2 in the spike): paths run in
/// parallel, and a path is subtracted only from the mask's polygons whose
/// bounding box meets its own (a MultiPolygon of those parts, or the one
/// part). Whether the path meets the mask is the same question asked part by
/// part. Dots are decided on the calling thread with the prepared mask, as
/// in Python. Results are assembled in path order; the first error is the
/// first path's.
pub fn clip_paths_shared(shaped: &[Path], mask: &Geom) -> Result<Vec<Path>, String> {
    if mask.is_empty() {
        return Ok(shaped.to_vec());
    }
    let prep = mask.prepared_ref();
    let mb = mask.bounds();
    let polygonal = matches!(mask.type_id(), POLYGON | MULTIPOLYGON);
    let parts = if polygonal { mask.parts() } else { Vec::new() };
    let pro: Vec<ReadOnly> = parts.iter().map(|p| p.read_only()).collect();
    let boxes: Vec<(f64, f64, f64, f64)> = parts.iter().map(|p| p.bounds()).collect();
    let whole = mask.read_only();
    // None = a dot inside the mask's box (decided below, on this thread)
    let lines: Vec<Option<Result<Vec<Path>, String>>> = shaped.par_iter().with_min_len(8).map(|p| {
        let pts = &p.points;
        if pts.is_empty() {
            return Some(Err("clip_paths: a path has no points".into()));
        }
        let pb = bbox_of(pts);
        if !boxes_meet(pb, mb) {
            return Some(Ok(vec![p.clone()]));
        }
        if pts.len() == 1 {
            return None;
        }
        Some((|| {
            let line = Geom::line_string(pts)?;
            let mut out = Vec::new();
            let diff = if polygonal {
                let hits: Vec<usize> = (0..boxes.len()).filter(|&i| boxes_meet(pb, boxes[i])).collect();
                let mut meets = false;
                for &i in &hits {
                    if pro[i].get().intersects_plain(&line)? {
                        meets = true;
                        break;
                    }
                }
                if !meets {
                    return Ok(vec![p.clone()]);
                }
                if hits.len() == 1 {
                    line.difference(&pro[hits[0]].get())?
                } else {
                    let sub = Geom::multi(MULTIPOLYGON, hits.iter().map(|&i| pro[i].get().to_owned_geom()).collect())?;
                    line.difference(&sub)?
                }
            } else {
                if !whole.get().intersects_plain(&line)? {
                    return Ok(vec![p.clone()]);
                }
                line.difference(&whole.get())?
            };
            pieces_into(&diff, p.filled, &mut out);
            Ok(out)
        })())
    }).collect();
    let mut out = Vec::new();
    for (p, r) in shaped.iter().zip(lines) {
        match r {
            Some(r) => out.extend(r?),
            None => {
                if !prep.covers(&Geom::point(p.points[0].0, p.points[0].1))? {
                    out.push(p.clone());
                }
            }
        }
    }
    Ok(out)
}

/// `compose.clip_paths_inside`: keep only the pieces inside the mask. Lines
/// in parallel (the same `intersection` call per path), dots on the calling
/// thread with the mask's own (possibly prepared) predicate, in path order.
pub fn clip_paths_inside(shaped: &[Path], mask: &Geom) -> Result<Vec<Path>, String> {
    let whole = mask.read_only();
    let lines: Vec<Option<Result<Vec<Path>, String>>> = shaped.par_iter().with_min_len(8).map(|p| {
        if p.points.len() == 1 {
            return None;
        }
        Some((|| {
            let hit = Geom::line_string(&p.points)?.intersection(&whole.get())?;
            let mut out = Vec::new();
            if !hit.is_empty() {
                pieces_into(&hit, p.filled, &mut out);
            }
            Ok(out)
        })())
    }).collect();
    let mut out = Vec::new();
    for (p, r) in shaped.iter().zip(lines) {
        match r {
            Some(r) => out.extend(r?),
            None => {
                if mask.covers(&Geom::point(p.points[0].0, p.points[0].1))? {
                    out.push(p.clone());
                }
            }
        }
    }
    Ok(out)
}

/// A mask as plain coordinates for the Fast routes, with its line clipper
/// (built on first use) and each polygon's box (for the GEOS fallback).
pub struct FastMask {
    pub shapes: Shapes,
    boxes: Vec<(f64, f64, f64, f64)>,
    edge: std::sync::OnceLock<EdgeMask>,
    /// the shapes may overlap each other: the mask is their union, never
    /// computed ([`EdgeMask::new_any`])
    any: bool,
}

impl FastMask {
    pub fn new(shapes: Shapes) -> FastMask {
        let boxes = shapes.iter().map(|s| bbox_of(&s[0])).collect();
        FastMask { shapes, boxes, edge: std::sync::OnceLock::new(), any: false }
    }
    /// shapes that may overlap: the mask is their union ([`EdgeMask::new_any`])
    pub fn new_any(shapes: Shapes) -> FastMask {
        FastMask { any: true, ..FastMask::new(shapes) }
    }
    pub fn from_geom(g: &Geom) -> FastMask {
        FastMask::new(fast::shapes_of(g))
    }
    pub fn edges(&self) -> &EdgeMask {
        self.edge.get_or_init(|| if self.any { EdgeMask::new_any(&self.shapes, 0.5) } else { EdgeMask::new(&self.shapes, 0.5) })
    }
    pub fn coords(&self) -> usize {
        fast::ring_count(&self.shapes)
    }
    /// the polygons whose box meets `b`, as GEOS (the retrace fallback)
    fn geos_near(&self, b: (f64, f64, f64, f64)) -> Result<Option<Geom>, String> {
        let near: Vec<Vec<Vec<Pt>>> = self.shapes.iter().zip(&self.boxes).filter(|(_, sb)| boxes_meet(b, **sb))
            .map(|(s, _)| s.clone()).collect();
        if self.any && near.len() > 1 {
            // overlapping pieces: a MultiPolygon of them would be invalid
            let mut gs = Vec::with_capacity(near.len());
            for s in &near {
                if let Some(g) = fast::to_geom(std::slice::from_ref(s))? {
                    gs.push(g);
                }
            }
            return Ok(Some(poly::unary_union(&gs)?));
        }
        fast::to_geom(&near)
    }
}

/// Fast (L7): the outside and inside pieces of every path against a mask,
/// through the purpose-built clipper, in parallel, in path order. Untouched
/// paths keep their object (outside) or become one deduped piece (inside),
/// as GEOS's difference / intersection would give them. A touched path that
/// retraces itself goes through GEOS instead (which dissolves the retrace),
/// unless `keep_retraces`. `want_inside = false` skips building the inside.
/// The third list: per input path, whether it touches or lies inside the mask.
pub fn clip_fast(shaped: &[Path], mask: &FastMask, keep_retraces: bool, want_inside: bool)
                 -> Result<(Vec<Path>, Vec<Path>, Vec<bool>), String> {
    if mask.shapes.is_empty() {
        return Ok((shaped.to_vec(), Vec::new(), vec![false; shaped.len()]));
    }
    let em = mask.edges();
    let chunk = (shaped.len() / (rayon::current_num_threads() * 4)).max(1);
    let res: Vec<Result<(Vec<Path>, Vec<Path>, Vec<bool>), String>> = shaped.par_chunks(chunk).map(|c| {
        let mut s = em.scratch();
        let (mut outside, mut inside, mut meets) = (Vec::new(), Vec::new(), Vec::with_capacity(c.len()));
        for p in c {
            meets.push(true);
            let pts = &p.points;
            if pts.is_empty() {
                return Err("clip_paths: a path has no points".into());
            }
            if pts.len() == 1 {
                if em.covers(pts[0], &mut s) { inside.push(p.clone()) } else { outside.push(p.clone()) }
                continue;
            }
            let pb = bbox_of(pts);
            if !boxes_meet(pb, em.bbox) {
                outside.push(p.clone());
                *meets.last_mut().unwrap() = false;
                continue;
            }
            match em.split(pts, &mut s) {
                Err(false) => {
                    outside.push(p.clone());
                    *meets.last_mut().unwrap() = false;
                }
                Err(true) => {
                    if want_inside {
                        let d = dedupe(pts);
                        if d.len() >= 2 {
                            let f = p.filled && is_closed(&d);
                            inside.push(Path::new(d, f));
                        }
                    }
                }
                Ok(pieces) => {
                    // GEOS on the nearby polygons for a path that meets itself
                    // where it matters: a retrace (GEOS dissolves it, unless
                    // `keep_retraces`), or a filled path that crosses / touches
                    // itself (GEOS cuts it at that node, and which pieces come
                    // out closed decides which stay filled)
                    let (retrace, touch) = fast::self_contact(pts, p.filled);
                    if (retrace && !keep_retraces) || touch {
                        let line = Geom::line_string(pts)?;
                        match mask.geos_near(pb)? {
                            None => outside.push(p.clone()),
                            Some(sub) => {
                                pieces_into(&line.difference(&sub)?, p.filled, &mut outside);
                                if want_inside {
                                    pieces_into(&line.intersection(&sub)?, p.filled, &mut inside);
                                }
                            }
                        }
                        continue;
                    }
                    for pc in pieces {
                        if pc.inside && !want_inside {
                            continue;
                        }
                        let d = dedupe(&pc.pts);
                        if d.len() < 2 {
                            continue;
                        }
                        let f = p.filled && is_closed(&d);
                        if pc.inside { inside.push(Path::new(d, f)) } else { outside.push(Path::new(d, f)) }
                    }
                }
            }
        }
        Ok((outside, inside, meets))
    }).collect();
    let (mut outside, mut inside, mut meets) = (Vec::new(), Vec::new(), Vec::new());
    for r in res {
        let (o, i, m) = r?;
        outside.extend(o);
        inside.extend(i);
        meets.extend(m);
    }
    Ok((outside, inside, meets))
}

/// `compose.region_stitch_paths` (the 'continuous' region boundary).
pub fn region_stitch_paths(shaped: &[Path], mask: &Geom, steps: &[EffectStep], ctx: &EffectContext)
                           -> Result<Vec<Path>, String> {
    region_stitch_paths_with(shaped, mask, steps, ctx, None)
}

/// [`region_stitch_paths`] with the effects Rust lacks run by `foreign`.
pub fn region_stitch_paths_with(shaped: &[Path], mask: &Geom, steps: &[EffectStep], ctx: &EffectContext,
                                foreign: Option<&ForeignEffects>) -> Result<Vec<Path>, String> {
    let effected = |pts: &[Pt], filled: bool| -> Result<Vec<Pt>, String> {
        let piece = Path::new(pts.to_vec(), filled && is_closed(pts));
        Ok(apply_effect_stack_with(vec![piece], steps, ctx, foreign)?.into_iter().flat_map(|f| f.points).collect())
    };
    let mut out = Vec::new();
    for p in shaped {
        if p.points.len() == 1 {
            if !mask.covers(&Geom::point(p.points[0].0, p.points[0].1))? {
                out.push(p.clone());
                continue;
            }
            let pts = effected(&p.points, p.filled)?;
            if !pts.is_empty() {
                out.push(Path::new(dedupe(&pts), false));
            }
            continue;
        }
        let line = Geom::line_string(&p.points)?;
        let inside = line.intersection(mask)?;
        if inside.is_empty() {
            out.push(p.clone());
            continue;
        }
        let outside = line.difference(mask)?;
        let mut pieces: Vec<(f64, bool, Vec<Pt>)> = Vec::new();
        for (geom, is_inside) in [(&outside, false), (&inside, true)] {
            for part in geom.parts() {
                if part.type_id() != LINESTRING {
                    continue;
                }
                let c = part.coords();
                if c.len() < 2 {
                    continue;
                }
                let pts = dedupe(&c);
                if pts.len() < 2 {
                    continue;
                }
                let mid = part.interpolate_normalized(0.5)?;
                pieces.push((line.project(&mid)?, is_inside, pts));
            }
        }
        // list.sort(key=pos): stable
        pieces.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
        let mut stitched: Vec<Pt> = Vec::new();
        for (_, is_inside, pts) in pieces {
            if is_inside {
                stitched.extend(effected(&pts, p.filled)?);
            } else {
                stitched.extend(pts);
            }
        }
        if stitched.is_empty() {
            continue;
        }
        let stitched = dedupe(&stitched);
        let filled = p.filled && is_closed(&stitched);
        out.push(Path::new(stitched, filled));
    }
    Ok(out)
}

pub enum Resolve {
    /// `{layer_id: resolved paths}` in Python's dict order
    Done(Vec<(String, Vec<Path>)>),
    /// module ids (or "tween") the port does not have yet
    Unsupported(Vec<String>),
}

/// What this resolve would need that is not ported: the generator of every
/// visible generator layer (svg / baked layers carry their geometry; skipped
/// when `sources_given`, i.e. the caller supplies generated geometry), every
/// enabled effect of a visible layer, and visible tween layers (also skipped
/// when `sources_given`: their geometry is then the caller's, materialised).
pub fn unsupported(project: &Project, sources_given: bool) -> Result<Vec<String>, String> {
    unsupported_with(project, sources_given, false)
}

/// [`unsupported`]; with `foreign_effects` every effect counts as available (a
/// [`ForeignEffects`] hook runs the ones Rust lacks).
pub fn unsupported_with(project: &Project, sources_given: bool, foreign_effects: bool) -> Result<Vec<String>, String> {
    let placed = project.placed()?;
    let effects: BTreeSet<&str> = crate::registry::effects().iter().map(|m| m.id).collect();
    let sources: BTreeSet<&str> = crate::registry::sources().iter().map(|m| m.id).collect();
    let mut missing = BTreeSet::new();
    for (l, &(_, vis)) in project.layers.iter().zip(&placed) {
        if l.animation_owner_id.is_some() || !vis {
            continue;
        }
        match l.source_type.as_str() {
            // tween geometry is materialised before the compositor runs
            // (`project::LoadedProject::resolve`, or given by the caller)
            "tween" if !sources_given => { missing.insert("tween".to_string()); }
            "generator" if !sources_given => {
                if let Some(g) = &l.generator {
                    if !sources.contains(g.as_str()) {
                        missing.insert(g.clone());
                    }
                }
            }
            _ => {}
        }
        for s in &l.effects {
            if s.enabled && !foreign_effects && !effects.contains(s.effect.as_str()) {
                missing.insert(s.effect.clone());
            }
        }
    }
    Ok(missing.into_iter().collect())
}

/// How a resolve runs (PORTING.md "Two modes").
#[derive(Clone, Debug, PartialEq)]
pub struct ResolveOptions {
    /// Effects the Rust engine lacks, run by the caller (`None`: they make the resolve
    /// [`Resolve::Unsupported`]).
    pub foreign: Option<ForeignEffects>,
    /// Exact (default): bit-identical to Python. Fast: the polygon routes
    /// within 0.05 mm.
    pub exactness: Exactness,
    /// worker threads: 0 = every core (the default), 1 = one thread. Never
    /// reaches the output.
    pub threads: usize,
    /// Fast only: keep the stretches of a touched path that retrace
    /// themselves (drawn twice, faithful to the source) instead of
    /// dissolving them as GEOS does (the default).
    pub keep_retraces: bool,
    /// Set by another thread to stop a running resolve: it returns
    /// `Err(CANCELLED)` at the next check (between phases, layers, channel
    /// merges and receiver clips; a GEOS call already running finishes
    /// first). Nothing half-made is cached. The document host cancels an
    /// Exact pass whose revision is no longer wanted (rsperf).
    pub cancel: Option<Cancel>,
}

/// What a cancelled resolve returns as its error.
pub const CANCELLED: &str = "resolve cancelled";

/// A flag to stop a running resolve ([`ResolveOptions::cancel`]).
#[derive(Clone, Debug, Default)]
pub struct Cancel(pub Arc<std::sync::atomic::AtomicBool>);

impl Cancel {
    pub fn set(&self, on: bool) {
        self.0.store(on, std::sync::atomic::Ordering::SeqCst);
    }
    pub fn is_set(&self) -> bool {
        self.0.load(std::sync::atomic::Ordering::SeqCst)
    }
}

impl PartialEq for Cancel {
    fn eq(&self, other: &Self) -> bool {
        Arc::ptr_eq(&self.0, &other.0)
    }
}

impl Default for ResolveOptions {
    fn default() -> Self {
        ResolveOptions { foreign: None, exactness: Exactness::Exact, threads: 0, keep_retraces: false, cancel: None }
    }
}

impl ResolveOptions {
    pub fn fast() -> Self {
        ResolveOptions { exactness: Exactness::Fast, ..Default::default() }
    }
}

/// A channel or receiver mask, in the mode's representation.
#[derive(Clone)]
pub(crate) enum Mask {
    Exact(Arc<Frozen>),
    Fast(Arc<FastMask>),
    /// Fast (rsperf): the union of these masks, never computed; a clip runs
    /// through each in turn (line minus A, minus B = line minus A | B)
    Lazy(Arc<Vec<Arc<FastMask>>>),
}

impl Mask {
    fn bytes(&self) -> usize {
        match self {
            Mask::Exact(g) => 64 + 32 * fast::ring_count(&fast::shapes_of(g.get())),
            Mask::Fast(m) => 64 + 16 * m.coords(),
            // the masks are shared with their occluders' cache entries
            Mask::Lazy(l) => 64 + 16 * l.len(),
        }
    }
}

/// what the cache holds
#[derive(Clone)]
pub(crate) enum CacheVal {
    Paths(Hashed),
    Mask(Option<Mask>),
}

fn cache_bytes(v: &CacheVal) -> usize {
    match v {
        CacheVal::Paths(h) => paths_bytes(&h.paths),
        CacheVal::Mask(None) => 64,
        CacheVal::Mask(Some(m)) => m.bytes(),
    }
}

struct Channel {
    mask: Mask,
    /// content key of everything folded in, in order (Python's `_Channel.sig`)
    sig: Key,
}

/// Default cache budget: 1 GiB, scaled like Python's budgets by the
/// `AXIBRIDGE_CACHE_BUDGET` env float.
pub fn default_cache_budget() -> usize {
    let k = std::env::var("AXIBRIDGE_CACHE_BUDGET").ok().and_then(|v| v.parse::<f64>().ok())
        .filter(|k| k.is_finite() && *k >= 0.0).unwrap_or(1.0);
    (k * (1u64 << 30) as f64) as usize
}

/// The compositor with a memory: holds the caches (and the thread pool)
/// across resolves, so an edit redoes only what depends on it. Keys follow
/// Python's (see [`crate::cache`]): a layer's shaped geometry on its source,
/// placed transform, effect stack, page, and (with an enabled effect) pen
/// width, effect seed, asset version and mode; an occluder's mask on its
/// shaped geometry, pen width and margin; channel unions on the masks folded
/// in, in order; a receiver's clip on its shaped geometry and the union it
/// receives. Results are the uncached resolve's, byte for byte.
pub struct Resolver {
    pub opts: ResolveOptions,
    pool: Option<rayon::ThreadPool>,
    store: Store<CacheVal>,
}

impl Resolver {
    pub fn new(opts: ResolveOptions) -> Result<Resolver, String> {
        Resolver::with_budget(opts, default_cache_budget())
    }

    pub fn with_budget(opts: ResolveOptions, budget_bytes: usize) -> Result<Resolver, String> {
        let pool = make_pool(opts.threads)?;
        Ok(Resolver { opts, pool, store: Store::new(budget_bytes) })
    }

    /// `compose.resolve_project` with this resolver's caches.
    pub fn resolve(&mut self, project: &Project, source: &HashMap<String, Vec<Path>>,
                   diameters: &HashMap<String, f64>, sources_given: bool) -> Result<Resolve, String> {
        let opts = self.opts.clone();
        let store = &mut self.store;
        run_in(&self.pool, || resolve_inner(project, source, diameters, sources_given, &opts, Some(store)))
    }

    /// A tween's memoised geometry (`tween::materialize_all_memo`).
    pub fn tween_get(&mut self, key: Key) -> Option<Arc<Vec<Path>>> {
        match self.store.get(Kind::Tween, key) {
            Some(CacheVal::Paths(h)) => Some(h.paths),
            _ => None,
        }
    }

    pub fn tween_put(&mut self, key: Key, paths: Vec<Path>) {
        let v = CacheVal::Paths(Hashed { paths: Arc::new(paths), key: Key(0) });
        let b = cache_bytes(&v);
        self.store.put(Kind::Tween, key, v, b);
    }

    pub fn stats(&self) -> Stats {
        self.store.stats
    }

    pub fn clear(&mut self) {
        self.store.clear();
    }

    pub fn set_budget(&mut self, bytes: usize) {
        self.store.set_budget(bytes);
    }

    /// run `f` on this resolver's thread pool (e.g. tween materialisation)
    pub fn install<R: Send>(&self, f: impl FnOnce() -> R + Send) -> R {
        run_in(&self.pool, f)
    }
}

fn make_pool(threads: usize) -> Result<Option<rayon::ThreadPool>, String> {
    if threads == 0 {
        return Ok(None);
    }
    rayon::ThreadPoolBuilder::new().num_threads(threads).build().map(Some).map_err(|e| e.to_string())
}

fn run_in<R: Send>(pool: &Option<rayon::ThreadPool>, f: impl FnOnce() -> R + Send) -> R {
    match pool {
        Some(p) => p.install(f),
        None => f(),
    }
}

/// `compose.resolve_project(project, source_geometry, pens)` without caches,
/// Exact, on every core. `diameters`: pen id -> line diameter (mm),
/// `Session.pens()`. With `sources_given`, generator layers resolve from the
/// supplied geometry even when their generator is not ported
/// (compositor-only parity).
pub fn resolve_project(project: &Project, source: &HashMap<String, Vec<Path>>, diameters: &HashMap<String, f64>,
                       sources_given: bool) -> Result<Resolve, String> {
    resolve_project_with(project, source, diameters, sources_given, &ResolveOptions::default())
}

/// [`resolve_project`] with options, uncached.
pub fn resolve_project_with(project: &Project, source: &HashMap<String, Vec<Path>>,
                            diameters: &HashMap<String, f64>, sources_given: bool, opts: &ResolveOptions)
                            -> Result<Resolve, String> {
    let pool = make_pool(opts.threads)?;
    run_in(&pool, || resolve_inner(project, source, diameters, sources_given, opts, None))
}

pub(crate) fn effects_key(h: &mut Hasher128, steps: &[EffectStep]) {
    h.u64(steps.len() as u64);
    for s in steps {
        // a canonical (key-sorted) text of the params: serde_json's map order
        // is insertion order when a crate linking the engine enables
        // `preserve_order` (Cargo unifies features), sorted otherwise
        h.str(&s.effect).u64(s.enabled as u64).str(&crate::params::canonical_json(&s.params));
    }
}

fn resolve_inner(project: &Project, source: &HashMap<String, Vec<Path>>, diameters: &HashMap<String, f64>,
                 sources_given: bool, opts: &ResolveOptions, mut cache: Option<&mut Store<CacheVal>>)
                 -> Result<Resolve, String> {
    let foreign = opts.foreign.as_ref();
    let missing = unsupported_with(project, sources_given, foreign.is_some())?;
    if !missing.is_empty() {
        return Ok(Resolve::Unsupported(missing));
    }
    if let Some(f) = foreign {
        f.waiting.lock().unwrap_or_else(std::sync::PoisonError::into_inner).clear();
    }
    let wait_on = |id: &str| {
        if let Some(f) = foreign {
            f.waiting.lock().unwrap_or_else(std::sync::PoisonError::into_inner).insert(id.to_string());
        }
    };
    let ex = opts.exactness;
    let stop = || opts.cancel.as_ref().is_some_and(|c| c.is_set());
    if stop() {
        return Err(CANCELLED.into());
    }
    // Fast occlusion without polygon unions (rsperf; AXENGINE_GEOS=1 restores the unions)
    let lazy = crate::geom::rpoly::rust_route(ex, "occlusion");
    let prof = crate::geom::rpoly::prof_on();
    let t_start = std::time::Instant::now();
    let lap = |what: &str| if prof { eprintln!("prof {what:>10} {:8.1} ms", t_start.elapsed().as_secs_f64() * 1e3) };
    let placed = project.placed()?;
    let page = project.page;
    let no_source: Vec<Path> = Vec::new();
    let diameter = |l: &CanvasLayer| -> f64 {
        diameters.get(l.pen_id.as_deref().unwrap_or("")).copied().unwrap_or(DEFAULT_LINE_DIAMETER_MM)
    };
    let origins = project.effect_origins()?;
    let ctx_for = |l: &CanvasLayer, tf: &Affine| EffectContext {
        layer_id: l.id.clone(),
        translation: origins.get(&l.id).copied().unwrap_or((tf.e, tf.f)),
        seed: layer_effect_seed(l),
        page: Some(page),
        line_diameter_mm: diameter(l),
        exactness: ex,
    };
    let asset_version = crate::image::assets::store().version();

    // 1. shape every visible layer (regions are a payload for those below),
    // layers in parallel: each layer's shaping depends on that layer alone
    let todo: Vec<usize> = project.layers.iter().zip(&placed).enumerate()
        .filter(|(_, (l, (_, vis)))| !(l.animation_owner_id.is_some() || !*vis || l.region)).map(|(i, _)| i).collect();
    let keys: Vec<Option<Key>> = if cache.is_some() {
        todo.par_iter().map(|&i| {
            let (l, (tf, _)) = (&project.layers[i], &placed[i]);
            let src = source.get(&l.id).unwrap_or(&no_source);
            let mut h = Hasher128::new();
            h.str("shape").key(crate::cache::hash_paths(src));
            for v in [tf.a, tf.b, tf.c, tf.d, tf.e, tf.f, page.0, page.1, page.2, page.3] {
                h.f64(v);
            }
            effects_key(&mut h, &l.effects);
            if let Some(&(x, y)) = origins.get(&l.id) {
                h.str("origin").f64(x).f64(y);
            }
            if l.effects.iter().any(|s| s.enabled) {
                h.f64(diameter(l)).u64(layer_effect_seed(l) as u64).u64(asset_version).u64(ex as u64);
            }
            Some(h.finish())
        }).collect()
    } else {
        vec![None; todo.len()]
    };
    let mut hits: Vec<Option<Hashed>> = vec![None; todo.len()];
    if let Some(c) = cache.as_deref_mut() {
        for (k, key) in keys.iter().enumerate() {
            if let Some(CacheVal::Paths(h)) = c.get(Kind::Shaped, key.unwrap()) {
                hits[k] = Some(h);
            }
        }
    }
    let computed: Vec<Option<Result<Vec<Path>, String>>> = todo.par_iter().zip(&hits).map(|(&i, hit)| {
        if hit.is_some() {
            return None;
        }
        if stop() {
            return Some(Err(CANCELLED.to_string()));
        }
        let (l, (tf, _)) = (&project.layers[i], &placed[i]);
        let src = source.get(&l.id).unwrap_or(&no_source);
        Some(apply_effect_stack_with(transform_paths(src, tf), &l.effects, &ctx_for(l, tf), foreign))
    }).collect();
    let mut shaped: HashMap<&str, Hashed> = HashMap::new();
    for ((&i, hit), (got, key)) in todo.iter().zip(hits).zip(computed.into_iter().zip(&keys)) {
        let l = &project.layers[i];
        let h = match (hit, got) {
            (Some(h), _) => h,
            (None, Some(Err(e))) if waits(&e) => {
                // A step waits for Python: the layer is left out of this resolve (and never cached).
                wait_on(&l.id);
                Hashed { paths: Arc::new(Vec::new()), key: Key(0) }
            }
            (None, Some(r)) => {
                let paths = r?;
                let h = if cache.is_some() { Hashed::new(paths) } else { Hashed { paths: Arc::new(paths), key: Key(0) } };
                if let (Some(c), Some(k)) = (cache.as_deref_mut(), key) {
                    let v = CacheVal::Paths(h.clone());
                    let b = cache_bytes(&v);
                    c.put(Kind::Shaped, *k, v, b);
                }
                h
            }
            (None, None) => unreachable!(),
        };
        shaped.insert(&l.id, h);
    }
    let rehash = |paths: Vec<Path>, cached: bool| -> Hashed {
        if cached { Hashed::new(paths) } else { Hashed { paths: Arc::new(paths), key: Key(0) } }
    };
    let cached = cache.is_some();

    lap("shaped");
    // 1.5 regions, bottom -> top (not cached, as in Python: their output is a
    // fresh list each resolve; the occlusion cache still hits on its content)
    for (r_idx, (region, (tf, vis))) in project.layers.iter().zip(&placed).enumerate() {
        if !(*vis && region.region) {
            continue;
        }
        if stop() {
            return Err(CANCELLED.into());
        }
        let src = source.get(&region.id).unwrap_or(&no_source);
        let Some(mut mask) = build_mask_with(&transform_paths(src, tf), diameter(region), 0.0, ex)? else { continue };
        let fmask = if ex.is_fast() { Some(FastMask::from_geom(&mask)) } else { None };
        let ctx = ctx_for(region, tf);
        for below in &project.layers[..r_idx] {
            let Some(cur) = shaped.get(below.id.as_str()) else { continue };
            if region.region_continuous {
                let next = match region_stitch_paths_with(&cur.paths, &mask, &region.effects, &ctx, foreign) {
                    Err(e) if waits(&e) => {
                        wait_on(&region.id);
                        continue;
                    }
                    r => r?,
                };
                shaped.insert(&below.id, rehash(next, cached));
                continue;
            }
            let mut next = if let Some(fm) = &fmask {
                // Fast: the clipper (L7) cuts the outside pieces. The inside
                // pieces feed the region's effect stack, whose output depends
                // on how the pieces are cut (GEOS splits a line where it
                // crosses itself and joins the pieces across a closed path's
                // seam; a per-piece effect then draws them differently), so
                // with an enabled effect they come from GEOS's own
                // intersection, run only on the paths the clipper found
                // touching or inside the region (the same call per path as
                // Exact). Without an effect they are linework and the clipper
                // gives them too.
                let has_effects = region.effects.iter().any(|e| e.enabled);
                let (outside, inside, meets) = clip_fast(&cur.paths, fm, opts.keep_retraces, !has_effects)?;
                let inside = if has_effects {
                    let near: Vec<Path> = cur.paths.iter().zip(&meets).filter(|(_, m)| **m).map(|(p, _)| p.clone()).collect();
                    clip_paths_inside(&near, &mask)?
                } else {
                    inside
                };
                if inside.is_empty() {
                    continue;
                }
                let mut next = outside;
                match apply_effect_stack_with(inside, &region.effects, &ctx, foreign) {
                    Err(e) if waits(&e) => {
                        wait_on(&region.id);
                        continue;
                    }
                    r => next.extend(r?),
                }
                next
            } else {
                let inside = clip_paths_inside(&cur.paths, &mask)?;
                if inside.is_empty() {
                    continue;
                }
                let effected = match apply_effect_stack_with(inside, &region.effects, &ctx, foreign) {
                    Err(e) if waits(&e) => {
                        wait_on(&region.id);
                        continue;
                    }
                    r => r?,
                };
                let mut next = clip_paths(&cur.paths, &mut mask)?;
                next.extend(effected);
                next
            };
            next.shrink_to_fit();
            shaped.insert(&below.id, rehash(next, cached));
        }
    }

    lap("regions");
    if stop() {
        return Err(CANCELLED.into());
    }
    // 2. occlusion, top -> bottom, per channel. A mask depends only on its
    // occluder's shaped geometry and a clip only on its receiver's shaped
    // geometry and the channels above it, so the work runs in three phases:
    // (a) every occluder's mask, in parallel; (b) the channel unions, in
    // order (each grows the one before); (c) every receiver's union and clip,
    // in parallel. Same calls, same arguments, results in layer order.
    let order: Vec<usize> = (0..project.layers.len()).rev()
        .filter(|&i| project.layers[i].animation_owner_id.is_none() && placed[i].1).collect();

    // (a) masks
    let occluders: Vec<usize> = order.iter().copied()
        .filter(|&i| !project.layers[i].region && project.layers[i].occluder).collect();
    let mkeys: Vec<Key> = occluders.iter().map(|&i| {
        let l = &project.layers[i];
        Hasher128::new().str("mask").key(shaped[l.id.as_str()].key).f64(diameter(l)).f64(l.occlusion_margin_mm)
            .u64(ex as u64).finish()
    }).collect();
    let mut masks: Vec<Option<Option<Mask>>> = vec![None; occluders.len()];
    if let Some(c) = cache.as_deref_mut() {
        for (k, key) in mkeys.iter().enumerate() {
            if let Some(CacheVal::Mask(m)) = c.get(Kind::Mask, *key) {
                masks[k] = Some(m);
            }
        }
    }
    let built: Vec<Option<Result<Option<Mask>, String>>> = occluders.par_iter().zip(&masks).map(|(&i, hit)| {
        if hit.is_some() {
            return None;
        }
        let l = &project.layers[i];
        let t0 = std::time::Instant::now();
        let r = if lazy {
            build_mask_lazy(&shaped[l.id.as_str()].paths, diameter(l), l.occlusion_margin_mm)
                .map(|b| b.map(|m| Mask::Lazy(Arc::new(vec![Arc::new(m)]))))
        } else {
            build_mask_with(&shaped[l.id.as_str()].paths, diameter(l), l.occlusion_margin_mm, ex).map(|b| {
                b.map(|g| if ex.is_fast() { Mask::Fast(Arc::new(FastMask::from_geom(&g))) }
                          else { Mask::Exact(Arc::new(Frozen::new(g))) })
            })
        };
        if prof {
            eprintln!("prof   mask {} {} paths {:.1} ms", &l.id[..8.min(l.id.len())], shaped[l.id.as_str()].paths.len(),
                      t0.elapsed().as_secs_f64() * 1e3);
        }
        Some(r)
    }).collect();
    // consumed in layer order below, so the first error is the top-most one
    let mut built: Vec<Option<Result<Option<Mask>, String>>> = built;

    lap("masks");
    // (b) channels, top -> bottom; each receiver records what it listens to
    struct Recv {
        layer: usize,
        parts: Vec<(Mask, Key)>,
    }
    let mut receivers: Vec<Recv> = Vec::new();
    let mut global: Option<Channel> = None;
    let mut groups: Vec<(String, Channel)> = Vec::new();
    let mut occ_k = 0usize;
    for &i in &order {
        if stop() {
            return Err(CANCELLED.into());
        }
        let l = &project.layers[i];
        if l.region {
            continue;
        }
        if l.receives_occlusion {
            let mut parts: Vec<(Mask, Key)> = Vec::new();
            if let Some(g) = &global {
                parts.push((g.mask.clone(), g.sig));
            }
            for g in &l.receives_groups {
                if let Some((_, ch)) = groups.iter().find(|(k, _)| k == g) {
                    parts.push((ch.mask.clone(), ch.sig));
                }
            }
            if !parts.is_empty() {
                receivers.push(Recv { layer: i, parts });
            }
        }
        if !l.occluder {
            continue;
        }
        let k = occ_k;
        occ_k += 1;
        let m = match masks[k].take() {
            Some(m) => m,
            None => {
                let m = built[k].take().unwrap()?;
                if let Some(c) = cache.as_deref_mut() {
                    let v = CacheVal::Mask(m.clone());
                    let b = cache_bytes(&v);
                    c.put(Kind::Mask, mkeys[k], v, b);
                }
                m
            }
        };
        let Some(m) = m else { continue };
        let mkey = mkeys[k];
        let targets: Vec<Option<&String>> =
            if l.occlude_groups.is_empty() { vec![None] } else { l.occlude_groups.iter().map(Some).collect() };
        for g in targets {
            let prev = match g {
                None => global.as_ref(),
                Some(k) => groups.iter().find(|(n, _)| n == k).map(|(_, c)| c),
            };
            let merged = match prev {
                None => Channel { mask: m.clone(), sig: Hasher128::new().str("ch").key(mkey).finish() },
                Some(p) => {
                    let sig = Hasher128::new().str("grow").key(p.sig).key(mkey).finish();
                    let got = match cache.as_deref_mut() {
                        Some(c) => match c.get(Kind::Union, sig) { Some(CacheVal::Mask(Some(m))) => Some(m), _ => None },
                        None => None,
                    };
                    let mask = match got {
                        Some(mm) => mm,
                        None => {
                            let mm = merge(&[&p.mask, &m])?;
                            if let Some(c) = cache.as_deref_mut() {
                                let v = CacheVal::Mask(Some(mm.clone()));
                                let b = cache_bytes(&v);
                                c.put(Kind::Union, sig, v, b);
                            }
                            mm
                        }
                    };
                    Channel { mask, sig }
                }
            };
            match g {
                None => global = Some(merged),
                Some(k) => match groups.iter_mut().find(|(n, _)| n == k) {
                    Some(slot) => slot.1 = merged,
                    None => groups.push((k.clone(), merged)),
                },
            }
        }
    }

    lap("channels");
    // (c) each receiver: the union it listens to (Python: unary_union(parts),
    // also of one part; Fast skips that one, U3), then its clip
    let rkeys: Vec<(Key, Key)> = receivers.iter().map(|r| {
        let mut sh = Hasher128::new();
        sh.str("|").u64(ex as u64);
        for (_, sig) in &r.parts {
            sh.key(*sig);
        }
        let usig = sh.finish();
        let s = &shaped[project.layers[r.layer].id.as_str()];
        (usig, Hasher128::new().str("clip").key(s.key).key(usig).u64(opts.keep_retraces as u64).finish())
    }).collect();
    let mut clips: Vec<Option<Arc<Vec<Path>>>> = vec![None; receivers.len()];
    let mut unions: Vec<Option<Mask>> = vec![None; receivers.len()];
    if let Some(c) = cache.as_deref_mut() {
        for (k, (usig, ckey)) in rkeys.iter().enumerate() {
            if let Some(CacheVal::Paths(h)) = c.get(Kind::Clip, *ckey) {
                clips[k] = Some(h.paths);
            } else if !(ex.is_fast() && receivers[k].parts.len() == 1) {
                if let Some(CacheVal::Mask(Some(m))) = c.get(Kind::Union, *usig) {
                    unions[k] = Some(m);
                }
            }
        }
    }
    let done: Vec<Option<Result<(Option<Mask>, Vec<Path>), String>>> = receivers.par_iter().zip(clips.par_iter())
        .zip(unions.par_iter()).map(|((r, hit), uhit)| {
            if hit.is_some() {
                return None;
            }
            if stop() {
                return Some(Err(CANCELLED.to_string()));
            }
            Some((|| {
                let (applicable, made) = match uhit {
                    Some(m) => (m.clone(), None),
                    None if ex.is_fast() && r.parts.len() == 1 => (r.parts[0].0.clone(), None),
                    None => {
                        let m = merge(&r.parts.iter().map(|(m, _)| m).collect::<Vec<_>>())?;
                        (m.clone(), Some(m))
                    }
                };
                let s = &shaped[project.layers[r.layer].id.as_str()];
                let out = match &applicable {
                    Mask::Exact(g) => clip_paths_shared(&s.paths, g.get())?,
                    Mask::Fast(m) => clip_fast(&s.paths, m, opts.keep_retraces, false)?.0,
                    Mask::Lazy(list) => {
                        let mut cur = clip_fast(&s.paths, &list[0], opts.keep_retraces, false)?.0;
                        for m in &list[1..] {
                            cur = clip_fast(&cur, m, opts.keep_retraces, false)?.0;
                        }
                        cur
                    }
                };
                Ok((made, out))
            })())
        }).collect();
    lap("clips");
    let mut clipped_of: HashMap<usize, Arc<Vec<Path>>> = HashMap::new();
    for (k, (r, d)) in receivers.iter().zip(done).enumerate() {
        let out = match d {
            None => clips[k].take().unwrap(),
            Some(res) => {
                let (made, out) = res?;
                let out = Arc::new(out);
                if let Some(c) = cache.as_deref_mut() {
                    if let Some(m) = made {
                        let v = CacheVal::Mask(Some(m));
                        let b = cache_bytes(&v);
                        c.put(Kind::Union, rkeys[k].0, v, b);
                    }
                    let v = CacheVal::Paths(Hashed { paths: out.clone(), key: Key(0) });
                    let b = cache_bytes(&v);
                    c.put(Kind::Clip, rkeys[k].1, v, b);
                }
                out
            }
        };
        clipped_of.insert(r.layer, out);
    }

    let mut resolved: Vec<(String, Vec<Path>)> = Vec::new();
    for &i in &order {
        let l = &project.layers[i];
        if l.region {
            resolved.push((l.id.clone(), Vec::new()));
            continue;
        }
        let paths = if !l.draw {
            Vec::new()
        } else {
            match clipped_of.get(&i) {
                Some(c) => c.as_ref().clone(),
                None => shaped[l.id.as_str()].paths.as_ref().clone(),
            }
        };
        resolved.push((l.id.clone(), paths));
    }
    lap("assembled");
    Ok(Resolve::Done(resolved))
}

/// The union of channel masks: GEOS `unary_union` (Exact), or i_overlay
/// folded pairwise (Fast, U1).
fn merge(parts: &[&Mask]) -> Result<Mask, String> {
    match parts[0] {
        Mask::Exact(_) => {
            let gs: Vec<&Geom> = parts.iter().map(|m| match m { Mask::Exact(g) => g.get(), _ => unreachable!() }).collect();
            Ok(Mask::Exact(Arc::new(Frozen::new(poly::unary_union(gs)?))))
        }
        Mask::Lazy(_) => {
            // the lists end to end, each mask once (a receiver may hear one
            // occluder on two channels)
            let mut all: Vec<Arc<FastMask>> = Vec::new();
            for m in parts {
                let Mask::Lazy(l) = m else { unreachable!() };
                for f in l.iter() {
                    if !all.iter().any(|g| Arc::ptr_eq(g, f)) {
                        all.push(f.clone());
                    }
                }
            }
            Ok(Mask::Lazy(Arc::new(all)))
        }
        Mask::Fast(_) => {
            let mut acc: Shapes = Vec::new();
            for m in parts {
                let Mask::Fast(f) = m else { unreachable!() };
                acc = if acc.is_empty() { f.shapes.clone() } else { fast::union(&acc, &f.shapes) };
            }
            Ok(Mask::Fast(Arc::new(FastMask::new(acc))))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn fast_clip_dissolves_retraces_like_geos() {
        // a stroke that goes out and back over itself, crossing a square
        let pts = vec![(0.0, 5.0), (10.0, 5.0), (2.0, 5.0)];
        let sq = vec![(4.0, 0.0), (6.0, 0.0), (6.0, 10.0), (4.0, 10.0), (4.0, 0.0)];
        let mut g = Geom::polygon(&sq).unwrap();
        let exact = clip_paths(&[Path::open(pts.clone())], &mut g).unwrap();
        let len = |v: &[Path]| v.iter().map(|p| p.length()).sum::<f64>();
        let fm = FastMask::new(vec![vec![sq]]);
        let (dissolved, _, _) = clip_fast(&[Path::open(pts.clone())], &fm, false, false).unwrap();
        let (kept, _, _) = clip_fast(&[Path::open(pts)], &fm, true, false).unwrap();
        assert_eq!(len(&dissolved), len(&exact)); // 4 + 4: the retrace drawn once
        assert_eq!(len(&exact), 8.0);
        assert_eq!(len(&kept), 14.0); // 4 + 4 out, 2 + 4 back: drawn twice
    }

    #[test]
    fn resolver_can_move_between_threads() {
        fn send<T: Send>() {}
        send::<Resolver>();
    }

    #[test]
    fn occlusion_fast_lazy_and_cancel() {
        // two occluders stacked over one receiver: the lazy Fast masks clip
        // it as the union does; a set cancel flag stops the resolve
        let pj: Value = serde_json::from_str(r#"{"layers": [
            {"id": "bot", "source": {"type": "svg"}},
            {"id": "mid", "source": {"type": "svg"}, "occluder": true},
            {"id": "top", "source": {"type": "svg"}, "occluder": true}], "groups": []}"#).unwrap();
        let p = Project::from_json(&pj).unwrap();
        let mut src = HashMap::new();
        src.insert("bot".to_string(), vec![Path::open(vec![(0.0, 5.0), (20.0, 5.0)])]);
        let sq = |x0: f64, x1: f64| vec![(x0, 0.0), (x1, 0.0), (x1, 10.0), (x0, 10.0), (x0, 0.0)];
        src.insert("mid".to_string(), vec![Path::new(sq(4.0, 8.0), true)]);
        src.insert("top".to_string(), vec![Path::new(sq(6.0, 12.0), true)]);
        let fast = ResolveOptions::fast();
        let Resolve::Done(r) = resolve_project_with(&p, &src, &HashMap::new(), false, &fast).unwrap() else { panic!() };
        let bot = &r.iter().find(|(id, _)| id == "bot").unwrap().1;
        let len: f64 = bot.iter().map(|q| q.length()).sum();
        assert_eq!(bot.len(), 2);
        assert!((len - 12.0).abs() < 1e-9, "{len}");
        let c = Cancel::default();
        c.set(true);
        let opts = ResolveOptions { cancel: Some(c), ..ResolveOptions::default() };
        assert_eq!(resolve_project_with(&p, &src, &HashMap::new(), false, &opts).err().as_deref(), Some(CANCELLED));
    }

    #[test]
    fn mul_turns_negative_zero_positive() {
        let t = Affine { e: -0.0, ..Affine::default() };
        assert!(mul(&Affine::default(), &t).e.is_sign_positive());
    }

    #[test]
    fn occluder_clips_receiver() {
        let pj: Value = serde_json::from_str(r#"{"layers": [
            {"id": "bot", "source": {"type": "svg"}},
            {"id": "top", "source": {"type": "svg"}, "occluder": true}], "groups": []}"#).unwrap();
        let p = Project::from_json(&pj).unwrap();
        let mut src = HashMap::new();
        src.insert("bot".to_string(), vec![Path::open(vec![(0.0, 5.0), (10.0, 5.0)])]);
        let sq = vec![(4.0, 0.0), (6.0, 0.0), (6.0, 10.0), (4.0, 10.0), (4.0, 0.0)];
        src.insert("top".to_string(), vec![Path::new(sq, true)]);
        let Resolve::Done(r) = resolve_project(&p, &src, &HashMap::new(), false).unwrap() else { panic!() };
        assert_eq!(r[0].0, "top");
        assert_eq!(r[1].1.len(), 2);
    }
}
