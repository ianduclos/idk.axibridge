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
//! No caching (the Python caches are pure accelerators: their output is
//! byte-identical to the uncached path ported here). GEOS calls go through
//! [`crate::geom::poly`], issued in the same order with the same arguments,
//! including shapely 2's in-place `prepare` state, which [`clip_paths`]
//! leaves on the mask exactly as Python does.
//!
//! Input: the project as `Project.model_dump(mode="json")` (= the saved
//! `project.json` structure), pen line diameters by pen id, and the source
//! geometry per layer id (what `Session.resolved()` hands `resolve_project`).
//! A layer that would need something not ported makes the whole resolve
//! return [`Resolve::Unsupported`] with the blocking module ids.

use std::collections::{BTreeSet, HashMap};

use serde_json::Value;

use crate::context::EffectContext;
use crate::geom::poly::{self, Buffer, Geom, GeomLike, GeomOps, LINESTRING};
use crate::geom::{is_closed, Path, Pt};
use crate::pyfloat;

pub const BED_WIDTH: f64 = 300.0;
pub const BED_HEIGHT: f64 = 218.0;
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
    fn from_json(v: Option<&Value>) -> Result<Affine, String> {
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
            _ => (0.0, 0.0, BED_WIDTH, BED_HEIGHT),
        };
        Ok(Project { layers, groups, page })
    }

    fn group(&self, gid: &str) -> Result<&LayerGroup, String> {
        self.groups.iter().find(|g| g.id == gid).ok_or_else(|| format!("unknown group: {gid}"))
    }

    /// `groups.chain`: root first.
    fn chain(&self, gid: Option<&str>) -> Result<Vec<&LayerGroup>, String> {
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
    fn placed(&self) -> Result<Vec<(Affine, bool)>, String> {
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
    let _t0 = std::time::Instant::now();
    let r = apply_effect_stack_inner(paths, steps, ctx);
    spike::rec_effect(&ctx.layer_id, _t0.elapsed().as_secs_f64());
    r
}
fn apply_effect_stack_inner(paths: Vec<Path>, steps: &[EffectStep], ctx: &EffectContext) -> Result<Vec<Path>, String> {
    let mut paths = paths;
    for st in steps {
        if !st.enabled {
            continue;
        }
        let prev = crate::geom::poly::prof::set_stage(match st.effect.as_str() {
            "invert" => "eff:invert", "offset_fill" => "eff:offset_fill", "fat_tube" => "eff:fat_tube",
            "brush" => "eff:brush", "shape" => "eff:shape", _ => "eff:other" });
        let r = crate::registry::run_effect(&st.effect, &st.params, &paths, ctx);
        crate::geom::poly::prof::set_stage(prev);
        paths = r
            .map_err(|e| format!("effect {}: {e}", st.effect))?;
    }
    Ok(paths)
}

/// `compose.build_mask`: filled closed paths as even-odd polygons, every
/// other path as a round band at the pen's half width, unioned, then
/// buffered by the signed margin. `None` when empty.
pub fn build_mask(shaped: &[Path], line_diameter_mm: f64, margin_mm: f64) -> Result<Option<Geom>, String> {
    spike::rec_mask(shaped, line_diameter_mm, margin_mm);
    let mut fill_polys: Vec<Geom> = Vec::new();
    let mut stroke_geoms: Vec<Geom> = Vec::new();
    let half = pyfloat::max(line_diameter_mm, 0.01) / 2.0;
    // `.buffer(d)` METHOD calls: quad_segs=16 (not shapely.buffer's 8)
    let dflt = Buffer::METHOD;
    for p in shaped {
        let pts = &p.points;
        if p.filled && p.is_closed() {
            let mut poly = Geom::polygon(pts)?;
            if !poly.is_valid()? {
                poly = poly.buffer(0.0, &dflt)?;
            }
            if !poly.is_empty() {
                fill_polys.push(poly);
            }
        } else if pts.len() >= 2 {
            stroke_geoms.push(Geom::line_string(pts)?.buffer(half, &dflt)?);
        } else if let Some(&(x, y)) = pts.first() {
            stroke_geoms.push(Geom::point(x, y).buffer(half, &dflt)?);
        }
    }
    let mut geoms: Vec<Geom> = Vec::new();
    if !fill_polys.is_empty() {
        // sorted(key=area, reverse=True): stable, equal areas keep input order
        let areas: Vec<f64> = fill_polys.iter().map(|g| g.area()).collect();
        let mut order: Vec<usize> = (0..fill_polys.len()).collect();
        order.sort_by(|&i, &j| areas[j].partial_cmp(&areas[i]).unwrap_or(std::cmp::Ordering::Equal));
        let mut fill_mask: Option<Geom> = None;
        for (k, &i) in order.iter().enumerate() {
            let pt = fill_polys[i].representative_point()?;
            let mut depth = 0usize;
            for &j in &order[..k] {
                if fill_polys[j].covers(&pt)? {
                    depth += 1;
                }
            }
            if depth % 2 == 0 {
                fill_mask = Some(match fill_mask {
                    None => fill_polys[i].clone(),
                    Some(m) => m.union(&fill_polys[i])?,
                });
            } else if let Some(m) = fill_mask.take() {
                fill_mask = Some(m.difference(&fill_polys[i])?);
            }
        }
        if let Some(m) = fill_mask {
            if !m.is_empty() {
                geoms.push(m);
            }
        }
    }
    geoms.extend(stroke_geoms);
    if geoms.is_empty() {
        return Ok(None);
    }
    let mut mask = poly::unary_union(&geoms)?;
    if margin_mm != 0.0 {
        mask = mask.buffer(margin_mm, &dflt)?;
    }
    Ok(if mask.is_empty() { None } else { Some(mask) })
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

/// `compose.clip_paths`: subtract a mask from pen-down geometry. Prepares the
/// mask in place (as `shapely.prepare` does). The vectorised Python's two
/// rejects (bounds, prepared `intersects`) are pure filters and are kept;
/// `_dedupe` runs on every piece (where Python skips it, it is the identity).
pub fn clip_paths(shaped: &[Path], mask: &mut Geom) -> Result<Vec<Path>, String> {
    spike::rec_clip(shaped, mask);
    if mask.is_empty() {
        return Ok(shaped.to_vec());
    }
    mask.prepare();
    let (mnx, mny, mxx, mxy) = mask.bounds();
    let mut out = Vec::new();
    for p in shaped {
        let pts = &p.points;
        if pts.is_empty() {
            return Err("clip_paths: a path has no points".into());
        }
        let (mut lx, mut ly, mut hx, mut hy) = (pts[0].0, pts[0].1, pts[0].0, pts[0].1);
        for &(x, y) in &pts[1..] {
            // np.minimum / np.maximum (no NaN in real geometry)
            if x < lx { lx = x; }
            if y < ly { ly = y; }
            if x > hx { hx = x; }
            if y > hy { hy = y; }
        }
        let in_box = !(hx < mnx || lx > mxx || hy < mny || ly > mxy);
        if !in_box {
            out.push(p.clone());
            continue;
        }
        if pts.len() == 1 {
            if !mask.covers(&Geom::point(pts[0].0, pts[0].1))? {
                out.push(p.clone());
            }
            continue;
        }
        let line = Geom::line_string(pts)?;
        if !mask.intersects(&line)? {
            out.push(p.clone());
            continue;
        }
        let diff = line.difference(&*mask)?;
        for piece in line_pieces(&diff) {
            let d = dedupe(&piece);
            if d.len() < 2 {
                continue;
            }
            let filled = p.filled && is_closed(&d);
            out.push(Path::new(d, filled));
        }
    }
    Ok(out)
}

/// `compose.clip_paths_inside`: keep only the pieces inside the mask.
pub fn clip_paths_inside(shaped: &[Path], mask: &Geom) -> Result<Vec<Path>, String> {
    let mut out = Vec::new();
    for p in shaped {
        if p.points.len() == 1 {
            if mask.covers(&Geom::point(p.points[0].0, p.points[0].1))? {
                out.push(p.clone());
            }
            continue;
        }
        let hit = Geom::line_string(&p.points)?.intersection(mask)?;
        if hit.is_empty() {
            continue;
        }
        for piece in line_pieces(&hit) {
            let d = dedupe(&piece);
            if d.len() < 2 {
                continue;
            }
            let filled = p.filled && is_closed(&d);
            out.push(Path::new(d, filled));
        }
    }
    Ok(out)
}

/// `compose.region_stitch_paths` (the 'continuous' region boundary).
pub fn region_stitch_paths(shaped: &[Path], mask: &Geom, steps: &[EffectStep], ctx: &EffectContext)
                           -> Result<Vec<Path>, String> {
    let effected = |pts: &[Pt], filled: bool| -> Result<Vec<Pt>, String> {
        let piece = Path::new(pts.to_vec(), filled && is_closed(pts));
        Ok(apply_effect_stack(vec![piece], steps, ctx)?.into_iter().flat_map(|f| f.points).collect())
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
/// enabled effect of a visible layer, and visible tween layers.
pub fn unsupported(project: &Project, sources_given: bool) -> Result<Vec<String>, String> {
    let placed = project.placed()?;
    let effects: BTreeSet<&str> = crate::registry::effects().iter().map(|m| m.id).collect();
    let sources: BTreeSet<&str> = crate::registry::sources().iter().map(|m| m.id).collect();
    let mut missing = BTreeSet::new();
    for (l, &(_, vis)) in project.layers.iter().zip(&placed) {
        if l.animation_owner_id.is_some() || !vis {
            continue;
        }
        match l.source_type.as_str() {
            "tween" => { missing.insert("tween".to_string()); }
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
            if s.enabled && !effects.contains(s.effect.as_str()) {
                missing.insert(s.effect.clone());
            }
        }
    }
    Ok(missing.into_iter().collect())
}

struct Channel {
    mask: Geom,
}

/// `compose.resolve_project(project, source_geometry, pens)` without caches.
/// `diameters`: pen id -> line diameter (mm), `Session.pens()`. With
/// `sources_given`, generator layers resolve from the supplied geometry even
/// when their generator is not ported (compositor-only parity).
pub fn resolve_project(project: &Project, source: &HashMap<String, Vec<Path>>, diameters: &HashMap<String, f64>,
                       sources_given: bool) -> Result<Resolve, String> {
    let missing = unsupported(project, sources_given)?;
    if !missing.is_empty() {
        return Ok(Resolve::Unsupported(missing));
    }
    let placed = project.placed()?;
    let page = project.page;
    let no_source: Vec<Path> = Vec::new();
    let diameter = |l: &CanvasLayer| -> f64 {
        diameters.get(l.pen_id.as_deref().unwrap_or("")).copied().unwrap_or(DEFAULT_LINE_DIAMETER_MM)
    };
    let ctx_for = |l: &CanvasLayer, tf: &Affine| EffectContext {
        layer_id: l.id.clone(),
        translation: (tf.e, tf.f),
        seed: layer_effect_seed(l),
        page: Some(page),
        line_diameter_mm: diameter(l),
    };

    let _st = crate::geom::poly::prof::set_stage("effects");
    // 1. shape every visible layer (regions are a payload for those below)
    let mut shaped: HashMap<&str, Vec<Path>> = HashMap::new();
    for (l, (tf, vis)) in project.layers.iter().zip(&placed) {
        if l.animation_owner_id.is_some() || !vis || l.region {
            continue;
        }
        let src = source.get(&l.id).unwrap_or(&no_source);
        let out = apply_effect_stack(transform_paths(src, tf), &l.effects, &ctx_for(l, tf))?;
        shaped.insert(&l.id, out);
    }

    crate::geom::poly::prof::set_stage("region");
    // 1.5 regions, bottom -> top
    for (r_idx, (region, (tf, vis))) in project.layers.iter().zip(&placed).enumerate() {
        if !(*vis && region.region) {
            continue;
        }
        let src = source.get(&region.id).unwrap_or(&no_source);
        crate::geom::poly::prof::set_stage("region.mask");
        let Some(mut mask) = build_mask(&transform_paths(src, tf), diameter(region), 0.0)? else { continue };
        crate::geom::poly::prof::set_stage("region");
        let ctx = ctx_for(region, tf);
        for below in &project.layers[..r_idx] {
            let Some(cur) = shaped.get(below.id.as_str()) else { continue };
            spike::set_layer(&below.id);
            if region.region_continuous {
                let next = region_stitch_paths(cur, &mask, &region.effects, &ctx)?;
                shaped.insert(&below.id, next);
                continue;
            }
            crate::geom::poly::prof::set_stage("region");
            let inside = clip_paths_inside(cur, &mask)?;
            if inside.is_empty() {
                continue;
            }
            let mut next = clip_paths(cur, &mut mask)?;
            crate::geom::poly::prof::set_stage("effects");
            next.extend(apply_effect_stack(inside, &region.effects, &ctx)?);
            crate::geom::poly::prof::set_stage("region");
            shaped.insert(&below.id, next);
        }
    }

    crate::geom::poly::prof::set_stage("occlusion");
    // 2. occlusion, top -> bottom, per channel
    let mut resolved: Vec<(String, Vec<Path>)> = Vec::new();
    let mut global: Option<Channel> = None;
    let mut groups: Vec<(String, Channel)> = Vec::new();
    for (l, (_, vis)) in project.layers.iter().zip(&placed).rev() {
        if l.animation_owner_id.is_some() || !vis {
            continue;
        }
        if l.region {
            resolved.push((l.id.clone(), Vec::new()));
            continue;
        }
        spike::set_layer(&l.id);
        let s = &shaped[l.id.as_str()];
        let mut parts: Vec<&Geom> = Vec::new();
        if let Some(g) = &global {
            parts.push(&g.mask);
        }
        for g in &l.receives_groups {
            if let Some((_, ch)) = groups.iter().find(|(k, _)| k == g) {
                parts.push(&ch.mask);
            }
        }
        let clipped = if l.receives_occlusion && !parts.is_empty() {
            crate::geom::poly::prof::set_stage("occ.merge");
            spike::rec_merge(&parts);
            let mut m = poly::unary_union(parts)?;
            crate::geom::poly::prof::set_stage("occ.clip");
            clip_paths(s, &mut m)?
        } else {
            s.clone()
        };
        resolved.push((l.id.clone(), if l.draw { clipped } else { Vec::new() }));
        if l.occluder {
            crate::geom::poly::prof::set_stage("occ.mask");
            if let Some(m) = build_mask(s, diameter(l), l.occlusion_margin_mm)? {
                crate::geom::poly::prof::set_stage("occ.merge");
                let targets: Vec<Option<&String>> =
                    if l.occlude_groups.is_empty() { vec![None] } else { l.occlude_groups.iter().map(Some).collect() };
                for g in targets {
                    let prev = match g {
                        None => global.as_ref(),
                        Some(k) => groups.iter().find(|(n, _)| n == k).map(|(_, c)| c),
                    };
                    let merged = match prev {
                        None => m.clone(),
                        Some(p) => { spike::rec_merge(&[&p.mask, &m]); poly::unary_union([&p.mask, &m])? }
                    };
                    match g {
                        None => global = Some(Channel { mask: merged }),
                        Some(k) => match groups.iter_mut().find(|(n, _)| n == k) {
                            Some(slot) => slot.1 = Channel { mask: merged },
                            None => groups.push((k.clone(), Channel { mask: merged })),
                        },
                    }
                }
            }
        }
    }
    crate::geom::poly::prof::set_stage("-");
    Ok(Resolve::Done(resolved))
}

#[cfg(test)]
mod tests {
    use super::*;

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

/// spike (poly-speed): record the compositor's polygon inputs as it builds them
pub mod spike {
    use super::*;
    use std::cell::RefCell;
    pub struct Rec {
        pub on: bool,
        pub masks: Vec<(String, Vec<Path>, f64, f64)>,
        pub clips: Vec<(String, Vec<Path>, Geom)>,
        pub effects: Vec<(String, f64)>,
        pub layer: String,
        pub merges: Vec<Vec<Geom>>,
    }
    thread_local! { pub static REC: RefCell<Rec> = RefCell::new(Rec { on: false, masks: vec![], clips: vec![], effects: vec![], layer: String::new(), merges: vec![] }); }
    pub fn rec_mask(p: &[Path], d: f64, m: f64) {
        REC.with(|r| { let mut r = r.borrow_mut(); if r.on {
            let st = crate::geom::poly::prof::STAGE.with(|c| c.get()).to_string();
            let k = format!("{st}|{}", r.layer); r.masks.push((k, p.to_vec(), d, m)); } });
    }
    pub fn rec_effect(id: &str, t: f64) {
        REC.with(|r| { let mut r = r.borrow_mut(); if r.on { r.effects.push((id.to_string(), t)); } });
    }
    pub fn rec_merge(gs: &[&Geom]) {
        REC.with(|r| { let mut r = r.borrow_mut(); if r.on { r.merges.push(gs.iter().map(|g| (*g).clone()).collect()); } });
    }
    pub fn set_layer(id: &str) {
        REC.with(|r| r.borrow_mut().layer = id.to_string());
    }
    pub fn rec_clip(p: &[Path], g: &Geom) {
        REC.with(|r| { let mut r = r.borrow_mut(); if r.on {
            let st = crate::geom::poly::prof::STAGE.with(|c| c.get()).to_string();
            let k = format!("{st}|{}", r.layer); r.clips.push((k, p.to_vec(), g.clone())); } });
    }
}
