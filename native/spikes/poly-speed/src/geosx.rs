//! GEOS, called differently: in parallel (one GEOS context per thread, via
//! the engine's thread-local handle) and with fewer / smarter calls. Each
//! function reproduces the engine's code path first, then changes ONE thing.

use axibridge_engine::compose;
use axibridge_engine::geom::poly::{self, Buffer, Cap, Geom, GeomLike, GeomOps, Join, LINESTRING, MULTILINESTRING,
                                   MULTIPOLYGON, POLYGON};
use axibridge_engine::geom::{is_closed, Path, Pt};
use rayon::prelude::*;

extern "C" {
    fn GEOSGeom_clone_r(h: poly::H, g: poly::CG) -> poly::G;
    fn GEOSGeom_createCollection_r(h: poly::H, t: i32, geoms: *mut poly::G, n: u32) -> poly::G;
}

/// a geometry moved between threads (never used by two at once)
pub struct SG(pub Geom);
unsafe impl Send for SG {}
unsafe impl Sync for SG {}
/// a read-only geometry shared by threads (only cloned from)
#[derive(Clone, Copy)]
pub struct SP(pub poly::CG);
unsafe impl Send for SP {}
unsafe impl Sync for SP {}

pub fn clone_here(p: SP) -> Geom {
    Geom::own(unsafe { GEOSGeom_clone_r(poly::h(), p.0) }, "clone").unwrap()
}
pub fn multi(t: i32, gs: Vec<Geom>) -> Geom {
    let mut raw: Vec<poly::G> = gs.into_iter().map(|g| { let r = g.g; std::mem::forget(g); r }).collect();
    Geom::own(unsafe { GEOSGeom_createCollection_r(poly::h(), t, raw.as_mut_ptr(), raw.len() as u32) }, "multi").unwrap()
}

pub fn rings_of(g: &impl GeomLike) -> Vec<Vec<Pt>> {
    let mut out = Vec::new();
    if g.is_empty() {
        return out;
    }
    for p in g.parts() {
        if p.type_id() != POLYGON || p.is_empty() {
            continue;
        }
        out.push(p.exterior().coords());
        for r in p.interiors() {
            out.push(r.coords());
        }
    }
    out
}
pub fn polys_of(g: &impl GeomLike) -> Vec<(Vec<Pt>, Vec<Vec<Pt>>)> {
    if g.is_empty() {
        return vec![];
    }
    g.parts().into_iter().filter(|p| p.type_id() == POLYGON && !p.is_empty())
        .map(|p| (p.exterior().coords(), p.interiors().iter().map(|r| r.coords()).collect())).collect()
}

fn bbox(pts: &[Pt]) -> (f64, f64, f64, f64) {
    let (mut lx, mut ly, mut hx, mut hy) = (pts[0].0, pts[0].1, pts[0].0, pts[0].1);
    for &(x, y) in &pts[1..] {
        lx = lx.min(x);
        ly = ly.min(y);
        hx = hx.max(x);
        hy = hy.max(y);
    }
    (lx, ly, hx, hy)
}
fn overlap(a: (f64, f64, f64, f64), b: (f64, f64, f64, f64)) -> bool {
    !(a.2 < b.0 || a.0 > b.2 || a.3 < b.1 || a.1 > b.3)
}

fn pieces_into(diff: &Geom, src: &Path, out: &mut Vec<Path>) {
    for p in diff.parts() {
        if p.type_id() != LINESTRING {
            continue;
        }
        let c = p.coords();
        if c.len() < 2 {
            continue;
        }
        let d = compose::dedupe(&c);
        if d.len() < 2 {
            continue;
        }
        let filled = src.filled && is_closed(&d);
        out.push(Path::new(d, filled));
    }
}

// ------------------------------------------------------------------ clipping

/// `clip_paths` split across the current rayon pool; each job clones and
/// prepares its own copy of the mask in its own GEOS context. Same calls per
/// path, so the output is the baseline's, in order.
pub fn clip_par(paths: &[Path], mask: &Geom) -> Vec<Path> {
    let _ = mask.bounds();
    let sp = SP(mask.g);
    let chunk = (paths.len() / (rayon::current_num_threads() * 4)).max(1);
    paths.par_chunks(chunk)
        .map_init(|| SG({ let mut m = clone_here(sp); m.prepare(); m }), |m, c| compose::clip_paths(c, &mut m.0).unwrap())
        .collect::<Vec<_>>().concat()
}

pub struct Parts {
    boxes: Vec<(f64, f64, f64, f64)>,
    geoms: Vec<SP>,
}
pub fn parts(mask: &Geom) -> Parts {
    let ps = mask.parts();
    Parts { boxes: ps.iter().map(|p| p.bounds()).collect(), geoms: ps.iter().map(|p| SP(p.raw())).collect() }
}

/// per path, subtract only the mask's polygons whose box meets the path's box
/// (a MultiPolygon of clones), instead of the whole mask
pub fn clip_subset_one(p: &Path, pr: &Parts, out: &mut Vec<Path>) {
    let pts = &p.points;
    let b = bbox(pts);
    let hits: Vec<usize> = (0..pr.boxes.len()).filter(|&i| overlap(b, pr.boxes[i])).collect();
    if hits.is_empty() {
        out.push(p.clone());
        return;
    }
    let sub = if hits.len() == 1 { clone_here(pr.geoms[hits[0]]) }
              else { multi(MULTIPOLYGON, hits.iter().map(|&i| clone_here(pr.geoms[i])).collect()) };
    if pts.len() == 1 {
        if !sub.covers(&Geom::point(pts[0].0, pts[0].1)).unwrap() {
            out.push(p.clone());
        }
        return;
    }
    let line = Geom::line_string(pts).unwrap();
    if !sub.intersects(&line).unwrap() {
        out.push(p.clone());
        return;
    }
    pieces_into(&line.difference(&sub).unwrap(), p, out);
}
pub fn clip_subset(paths: &[Path], mask: &Geom) -> Vec<Path> {
    let pr = parts(mask);
    let chunk = (paths.len() / (rayon::current_num_threads() * 4)).max(1);
    paths.par_chunks(chunk).map(|c| {
        let mut out = Vec::new();
        for p in c {
            clip_subset_one(p, &pr, &mut out);
        }
        out
    }).collect::<Vec<_>>().concat()
}

/// one difference call: every path the mask touches as ONE MultiLineString
/// (GEOS nodes them together, so pieces split at mutual crossings; the
/// `filled` flag cannot be carried per piece: closed survivors marked filled)
pub fn clip_batch(paths: &[Path], mask: &mut Geom) -> Vec<Path> {
    mask.prepare();
    let mb = mask.bounds();
    let mut out = Vec::new();
    let mut lines = Vec::new();
    for p in paths {
        let b = bbox(&p.points);
        if !overlap(b, mb) {
            out.push(p.clone());
            continue;
        }
        if p.points.len() == 1 {
            if !mask.covers(&Geom::point(p.points[0].0, p.points[0].1)).unwrap() {
                out.push(p.clone());
            }
            continue;
        }
        let l = Geom::line_string(&p.points).unwrap();
        if !mask.intersects(&l).unwrap() {
            out.push(p.clone());
        } else {
            lines.push(l);
        }
    }
    if !lines.is_empty() {
        let ml = multi(MULTILINESTRING, lines);
        let d = ml.difference(&*mask).unwrap();
        let src = Path::new(vec![(0.0, 0.0)], true);
        pieces_into(&d, &src, &mut out);
    }
    out
}

// ------------------------------------------------------------------ masks

pub struct MaskOpts {
    /// bbox reject before each `covers` (identical by construction)
    pub prefilter: bool,
    /// fold maximal same-parity runs with one unary_union each (set-equal)
    pub runs: bool,
    /// final union as a parallel tree of unary_unions (set-equal)
    pub tree: bool,
}

enum Item {
    Fill(SG, (f64, f64, f64, f64)),
    Stroke(SG),
    Skip,
}

pub fn tree_union(gs: Vec<SG>) -> Geom {
    if gs.len() <= 64 {
        return poly::unary_union(gs.iter().map(|g| &g.0)).unwrap();
    }
    let chunk = (gs.len() / (rayon::current_num_threads() * 2)).max(32);
    let mid: Vec<SG> = gs.par_chunks(chunk).map(|c| SG(poly::unary_union(c.iter().map(|g| &g.0)).unwrap())).collect();
    poly::unary_union(mid.iter().map(|g| &g.0)).unwrap()
}

/// `compose.build_mask` with its per-path work and the `covers` depth loop in
/// parallel (identical), plus the opt-in changes of [`MaskOpts`]
pub fn build_mask(shaped: &[Path], d: f64, margin: f64, o: &MaskOpts) -> Option<Geom> {
    let half = d.max(0.01) / 2.0;
    let dflt = Buffer::METHOD;
    let items: Vec<Item> = shaped.par_iter().map(|p| {
        let pts = &p.points;
        if p.filled && p.is_closed() {
            let mut g = Geom::polygon(pts).unwrap();
            if !g.is_valid().unwrap() {
                g = g.buffer(0.0, &dflt).unwrap();
            }
            if g.is_empty() { Item::Skip } else { let b = g.bounds(); Item::Fill(SG(g), b) }
        } else if pts.len() >= 2 {
            Item::Stroke(SG(Geom::line_string(pts).unwrap().buffer(half, &dflt).unwrap()))
        } else if let Some(&(x, y)) = pts.first() {
            Item::Stroke(SG(Geom::point(x, y).buffer(half, &dflt).unwrap()))
        } else {
            Item::Skip
        }
    }).collect();
    let mut fills: Vec<(SG, (f64, f64, f64, f64))> = Vec::new();
    let mut strokes: Vec<SG> = Vec::new();
    for it in items {
        match it {
            Item::Fill(g, b) => fills.push((g, b)),
            Item::Stroke(g) => strokes.push(g),
            Item::Skip => {}
        }
    }
    let mut geoms: Vec<SG> = Vec::new();
    if !fills.is_empty() {
        let areas: Vec<f64> = fills.iter().map(|g| g.0 .0.area()).collect();
        let mut order: Vec<usize> = (0..fills.len()).collect();
        order.sort_by(|&i, &j| areas[j].partial_cmp(&areas[i]).unwrap_or(std::cmp::Ordering::Equal));
        let fp: Vec<SP> = fills.iter().map(|g| SP(g.0 .0.g)).collect();
        let boxes: Vec<_> = fills.iter().map(|g| g.1).collect();
        let depth: Vec<usize> = (0..order.len()).into_par_iter().map(|k| {
            let i = order[k];
            let me = clone_here(fp[i]);
            let pt = me.representative_point().unwrap();
            let (px, py) = { let c = pt.coords(); c[0] };
            let mut n = 0;
            for &j in &order[..k] {
                let b = boxes[j];
                if o.prefilter && (px < b.0 || px > b.2 || py < b.1 || py > b.3) {
                    continue;
                }
                let other = clone_here(fp[j]);
                if other.covers(&pt).unwrap() {
                    n += 1;
                }
            }
            n
        }).collect();
        let mut mask: Option<Geom> = None;
        if o.runs {
            let mut k = 0;
            while k < order.len() {
                let par = depth[k] % 2;
                let mut e = k;
                while e < order.len() && depth[e] % 2 == par {
                    e += 1;
                }
                let run = poly::unary_union(order[k..e].iter().map(|&i| &fills[i].0 .0)).unwrap();
                mask = if par == 0 {
                    Some(match mask { None => run, Some(m) => m.union(&run).unwrap() })
                } else {
                    mask.map(|m| m.difference(&run).unwrap())
                };
                k = e;
            }
        } else {
            for (k, &i) in order.iter().enumerate() {
                if depth[k] % 2 == 0 {
                    mask = Some(match mask { None => fills[i].0 .0.clone(), Some(m) => m.union(&fills[i].0 .0).unwrap() });
                } else if let Some(m) = mask.take() {
                    mask = Some(m.difference(&fills[i].0 .0).unwrap());
                }
            }
        }
        if let Some(m) = mask {
            if !m.is_empty() {
                geoms.push(SG(m));
            }
        }
    }
    geoms.extend(strokes);
    if geoms.is_empty() {
        return None;
    }
    let mut mask = if o.tree { tree_union(geoms) } else { poly::unary_union(geoms.iter().map(|g| &g.0)).unwrap() };
    if margin != 0.0 {
        mask = mask.buffer(margin, &dflt).unwrap();
    }
    if mask.is_empty() { None } else { Some(mask) }
}

// ------------------------------------------------------------------ invert

pub struct InvOpts {
    pub prefilter: bool,
    pub tree: bool,
    /// buffer all strokes as ONE MultiLineString (GEOS unions internally)
    pub multibuf: bool,
}

/// `effects/invert.py` (= the engine port) with per-path work and the
/// contains-depth loop in parallel, plus [`InvOpts`]
pub fn invert(paths: &[Path], margin: f64, sw: f64, page: (f64, f64, f64, f64), o: &InvOpts) -> Vec<Vec<Pt>> {
    let (px, py, pw, ph) = page;
    if pw - 2.0 * margin <= 0.0 || ph - 2.0 * margin <= 0.0 {
        return vec![];
    }
    let boundary = Geom::rect(px + margin, py + margin, px + pw - margin, py + ph - margin);
    let style = Buffer { quad_segs: 8, cap: Cap::Round, join: Join::Round, ..Buffer::METHOD };
    let items: Vec<Item> = paths.par_iter().map(|p| {
        if p.points.len() < 2 {
            return Item::Skip;
        }
        if p.filled && p.points.len() >= 4 {
            let mut g = Geom::polygon(&p.points).unwrap();
            if !g.is_valid().unwrap() {
                g = g.buffer(0.0, &Buffer::METHOD).unwrap();
            }
            if g.is_empty() { Item::Skip } else { let b = g.bounds(); Item::Fill(SG(g), b) }
        } else {
            let l = Geom::line_string(&p.points).unwrap();
            if o.multibuf { Item::Stroke(SG(l)) } else { Item::Stroke(SG(l.buffer(sw / 2.0, &style).unwrap())) }
        }
    }).collect();
    let mut fills = Vec::new();
    let mut strokes = Vec::new();
    for it in items {
        match it {
            Item::Fill(g, b) => fills.push((g, b)),
            Item::Stroke(g) => strokes.push(g),
            Item::Skip => {}
        }
    }
    let mut mass: Option<Geom> = None;
    if !fills.is_empty() {
        let fp: Vec<SP> = fills.iter().map(|g| SP(g.0 .0.g)).collect();
        let boxes: Vec<_> = fills.iter().map(|g| g.1).collect();
        let odd: Vec<bool> = (0..fills.len()).into_par_iter().map(|i| {
            let me = clone_here(fp[i]);
            let mut d = 0;
            for j in 0..fills.len() {
                if i == j {
                    continue;
                }
                let (a, b) = (boxes[j], boxes[i]);
                // contains needs the box to contain the box
                if o.prefilter && !(a.0 <= b.0 && a.1 <= b.1 && a.2 >= b.2 && a.3 >= b.3) {
                    continue;
                }
                if clone_here(fp[j]).contains(&me).unwrap() {
                    d += 1;
                }
            }
            d % 2 == 1
        }).collect();
        let even: Vec<&Geom> = fills.iter().zip(&odd).filter(|(_, o)| !**o).map(|(g, _)| &g.0 .0).collect();
        let oddg: Vec<&Geom> = fills.iter().zip(&odd).filter(|(_, o)| **o).map(|(g, _)| &g.0 .0).collect();
        mass = if even.is_empty() { None } else { Some(poly::unary_union(even).unwrap()) };
        if !oddg.is_empty() {
            if let Some(m) = mass {
                mass = Some(m.difference(&poly::unary_union(oddg).unwrap()).unwrap());
            }
        }
    }
    if !strokes.is_empty() {
        let band = if o.multibuf {
            multi(MULTILINESTRING, strokes.into_iter().map(|g| g.0).collect()).buffer(sw / 2.0, &style).unwrap()
        } else if o.tree {
            tree_union(strokes)
        } else {
            poly::unary_union(strokes.iter().map(|g| &g.0)).unwrap()
        };
        mass = Some(match mass { None => band, Some(m) => m.union(&band).unwrap() });
    }
    let region = match mass { None => boundary, Some(m) => boundary.difference(&m).unwrap() };
    let mut out = Vec::new();
    for part in region.parts() {
        if part.type_id() != POLYGON || part.is_empty() {
            continue;
        }
        let mut all = vec![part.exterior()];
        all.extend(part.interiors());
        for r in all {
            let c = r.coords();
            if c.len() < 4 || r.length() < 0.05 {
                continue;
            }
            out.push(c);
        }
    }
    out
}

// ------------------------------------------------------------------ fat_tube

pub fn fat_tube(paths: &[Path], width: f64, solid: bool, smooth: i32, tree: bool) -> Vec<Vec<Pt>> {
    let r = width / 2.0;
    let style = Buffer { quad_segs: smooth, cap: Cap::Round, join: Join::Round, ..Buffer::METHOD };
    let mut shapes: Vec<SG> = paths.par_iter().filter(|p| !p.points.is_empty()).map(|p| {
        let pts = &p.points;
        SG(if pts.len() == 1 || pts.iter().all(|q| *q == pts[0]) {
            Geom::point(pts[0].0, pts[0].1).buffer(r, &style).unwrap()
        } else {
            Geom::line_string(pts).unwrap().buffer(r, &style).unwrap()
        })
    }).filter(|g| !g.0.is_empty()).collect();
    if solid && !shapes.is_empty() {
        shapes = vec![SG(if tree { tree_union(shapes) } else { poly::unary_union(shapes.iter().map(|g| &g.0)).unwrap() })];
    }
    let per: Vec<Vec<Vec<Pt>>> = shapes.par_iter().map(|s| rings_of(&s.0)).collect();
    per.concat()
}

// ------------------------------------------------------------------ offset_fill

pub struct OfParams {
    pub spacing: f64,
    pub max_rings: i64,
    pub join: Join,
    pub round_center: f64,
    pub outline: bool,
    pub medial_tail: bool,
    pub simplify: f64,
    pub smooth: i64,
    /// spike option: fold the symmetric differences as a balanced tree
    /// (XOR is associative and commutative: the same set)
    pub tree_xor: bool,
}

pub fn of_params(v: &serde_json::Value) -> OfParams {
    let f = |k: &str, d: f64| v.get(k).and_then(|x| x.as_f64()).unwrap_or(d);
    OfParams {
        spacing: f("spacing", 2.0),
        max_rings: f("max_rings", 24.0) as i64,
        join: match v.get("join_style").and_then(|x| x.as_str()).unwrap_or("mitre") {
            "round" => Join::Round,
            "bevel" => Join::Bevel,
            _ => Join::Mitre,
        },
        round_center: f("round_center", 0.0),
        outline: v.get("outline").and_then(|x| x.as_bool()).unwrap_or(true),
        medial_tail: v.get("medial_tail").and_then(|x| x.as_bool()).unwrap_or(true),
        simplify: f("simplify", 0.05),
        smooth: f("smooth", 8.0) as i64,
        tree_xor: false,
    }
}

fn erode(g: &impl GeomOps, d: f64, p: &OfParams) -> Geom {
    g.buffer(-d, &Buffer { quad_segs: p.smooth as i32, cap: Cap::Round, join: p.join, mitre_limit: 3.0, single_sided: false })
        .unwrap()
}
fn polygons(g: &Geom) -> Vec<Geom> {
    if g.is_empty() {
        return vec![];
    }
    g.parts().into_iter().filter(|p| p.type_id() == POLYGON && !p.is_empty()).map(|p| p.to_owned_geom()).collect()
}
fn level(region: &Geom, depth: f64, p: &OfParams) -> Vec<Geom> {
    if p.round_center <= 0.0 {
        return polygons(&erode(region, depth, p));
    }
    let mut r = p.round_center * depth;
    while r > 0.05 {
        let e = erode(region, depth + r, p);
        if !e.is_empty() {
            let open = Buffer { quad_segs: p.smooth as i32, join: Join::Round, ..Buffer::METHOD };
            return polygons(&e.buffer(r, &open).unwrap());
        }
        r /= 2.0;
    }
    polygons(&erode(region, depth, p))
}
/// a ring list through GEOS's own simplify (shared by every variant, so a
/// comparison isolates the offsetting)
pub fn simplified_rings(rings: Vec<Vec<Pt>>, tol: f64) -> Vec<Vec<Pt>> {
    let mut out = Vec::new();
    for r in rings {
        if r.len() < 4 {
            continue;
        }
        let ring = match Geom::linear_ring(&r) { Ok(g) => g, Err(_) => continue };
        let (pts, len) = if tol > 0.0 { let l = ring.simplify(tol).unwrap(); (l.coords(), l.length()) }
                         else { (ring.coords(), ring.length()) };
        if pts.len() < 4 || len < 0.05 {
            continue;
        }
        let mut pts = pts;
        if pts[0] != pts[pts.len() - 1] {
            pts.push(pts[0]);
        }
        out.push(pts);
    }
    out
}
fn rings(poly: &Geom, p: &OfParams) -> Vec<Vec<Pt>> {
    let mut out = Vec::new();
    let mut all = vec![poly.exterior()];
    all.extend(poly.interiors());
    for ring in all {
        let (pts, len) = if p.simplify > 0.0 {
            let l = ring.simplify(p.simplify).unwrap();
            (l.coords(), l.length())
        } else {
            (ring.coords(), ring.length())
        };
        if pts.len() < 4 || len < 0.05 {
            continue;
        }
        let mut pts = pts;
        if pts[0] != pts[pts.len() - 1] {
            pts.push(pts[0]);
        }
        out.push(pts);
    }
    out
}
fn medial_tail(poly: &Geom, p: &OfParams) -> Vec<Vec<Pt>> {
    let (mut lo, mut hi) = (0.0f64, p.spacing);
    let mut best: Option<Geom> = None;
    for _ in 0..6 {
        let mid = (lo + hi) / 2.0;
        let found = polygons(&erode(poly, mid, p));
        if found.is_empty() {
            hi = mid;
        } else {
            let mut bi = 0;
            let mut ba = found[0].area();
            for (i, g) in found.iter().enumerate().skip(1) {
                let a = g.area();
                if a > ba {
                    ba = a;
                    bi = i;
                }
            }
            best = Some(found.into_iter().nth(bi).unwrap());
            lo = mid;
        }
    }
    match best {
        Some(b) if lo >= 0.5 * p.spacing => rings(&b, p),
        _ => vec![],
    }
}

/// `offset_fill` with its levels computed in parallel (each level is an
/// erosion of the same region, independent of the others), then assembled in
/// the module's order: same calls per level, so the same output
pub fn offset_fill(paths: &[Path], p: &OfParams) -> Vec<Path> {
    let mut out = Vec::new();
    let mut shapes = Vec::new();
    for path in paths {
        let pts = &path.points;
        if !(path.filled && is_closed(pts)) {
            out.push(path.clone());
            continue;
        }
        if p.outline {
            out.push(path.clone());
        }
        let mut g = Geom::polygon(pts).unwrap();
        if !g.is_valid().unwrap() {
            g = g.buffer(0.0, &Buffer::METHOD).unwrap();
        }
        if !g.is_empty() {
            shapes.push(g);
        }
    }
    if shapes.is_empty() {
        return out;
    }
    let region = if p.tree_xor {
        let mut v: Vec<SG> = shapes.into_iter().map(SG).collect();
        while v.len() > 1 {
            v = v.par_chunks(2).map(|c| SG(if c.len() == 2 { c[0].0.symmetric_difference(&c[1].0).unwrap() }
                                           else { c[0].0.clone() })).collect();
        }
        v.pop().unwrap().0
    } else {
        let mut it = shapes.into_iter();
        let mut region = it.next().unwrap();
        for g in it {
            region = region.symmetric_difference(&g).unwrap();
        }
        region
    };
    let lvl0 = polygons(&region);
    if lvl0.is_empty() {
        return out;
    }
    let region = poly::unary_union(&lvl0).unwrap();
    let sp = SP(region.g);
    let nt = rayon::current_num_threads() as i64;
    // levels[k-1] = level k, computed in batches until one comes back empty
    let mut levels: Vec<Vec<SG>> = Vec::new();
    let mut k0 = 1;
    'outer: while k0 <= p.max_rings {
        let k1 = (k0 + nt - 1).min(p.max_rings);
        let batch: Vec<Vec<SG>> = (k0..=k1).into_par_iter()
            .map(|k| { let r = clone_here(sp); level(&r, k as f64 * p.spacing, p).into_iter().map(SG).collect() })
            .collect();
        for b in batch {
            let empty = b.is_empty();
            levels.push(b);
            if empty {
                break 'outer;
            }
        }
        k0 = k1 + 1;
    }
    let mut lvl: Vec<SG> = lvl0.into_iter().map(SG).collect();
    for deeper in levels {
        if p.medial_tail {
            let tails: Vec<Vec<Vec<Pt>>> = lvl.par_iter().map(|g| {
                let gp = SP(g.0.g);
                let g = clone_here(gp);
                for d in &deeper {
                    if clone_here(SP(d.0.g)).intersects(&g).unwrap() {
                        return vec![];
                    }
                }
                medial_tail(&g, p)
            }).collect();
            for t in tails {
                for r in t {
                    out.push(Path::open(r));
                }
            }
        }
        if deeper.is_empty() {
            break;
        }
        let rs: Vec<Vec<Vec<Pt>>> = deeper.par_iter().map(|g| rings(&clone_here(SP(g.0.g)), p)).collect();
        for r in rs.into_iter().flatten() {
            out.push(Path::open(r));
        }
        lvl = deeper;
    }
    out
}
