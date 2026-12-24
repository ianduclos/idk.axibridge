//! Finishes: a surface kept on drawn shapes (docs/design/2026-12-23-finishes-bench.md). The shapes stay layers of
//! their own; the finish is a group of one layer per ink, light to dark (the order they are plotted), drawn by the
//! engine's `finish` module and frozen like any generated layer.
//!
//! * [`shapes`]: the closed outlines of some layers as they stand on the paper now;
//! * [`Document::keep_finish_group`]: a new group, or the members of a kept one changed in place (`replace`), and the
//!   shape layers hidden with it when asked: one undo step;
//! * [`kept`]: what a kept group was made with, read back from its members, so the bench can open it again.
//!
//! Every member's params hold the whole recipe, which ink it is, the shape layers' ids and the outlines it was drawn on,
//! so a member still knows how it was made when the group is taken apart or the shapes are gone. Python has no such
//! source: a member is exported to the web app as a baked layer (`export.rs`).
//!
//! A child module of `ops`, so it reaches the document's state and history as the other operations do.

use super::*;
use axibridge_engine::compose::{build_mask, Resolver, ResolveOptions};
use axibridge_engine::context::Exactness;
use axibridge_engine::finish::{self, Drawn, Finish, Params, INKS, MODULE};
use axibridge_engine::geom::{fast, poly, rpoly, Pt};

/// Ends this close close an outline: a freehand loop's last point is rarely exactly its first, mm.
const CLOSES: f64 = 0.5;
/// How the ids of the pens a finish makes for a document alone begin.
const OWN_PEN: &str = "finish-";
/// The closed outlines of some layers on the paper: the rings of one region (even-odd, holes kept, overlapping shapes
/// joined), how many open lines were left out, and the layers that gave a shape (one with only open lines is no source:
/// Keep leaves it alone).
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Shapes {
    pub outlines: Vec<Vec<Pt>>,
    pub shapes: usize,
    pub open: usize,
    pub sources: Vec<String>,
}

/// The finish's name, which its group takes.
pub fn name_of(recipe: &Value) -> &'static str {
    Finish::of(recipe).unwrap_or(Finish::Grown).name()
}

/// One layer's region: a line inside another is a hole, inside that an island, and lines that only overlap are joined
/// (the rule of the compositor's own masks). A line that crosses itself counts even-odd.
fn region(paths: &[Path], open: &mut usize) -> Result<Option<poly::Geom>, String> {
    let mut closed: Vec<Path> = Vec::new();
    for p in paths {
        let (Some(a), Some(b)) = (p.points.first(), p.points.last()) else { continue };
        if p.points.len() < 4 || (a.0 - b.0).hypot(a.1 - b.1) > CLOSES {
            *open += 1;
            continue;
        }
        let mut pts = p.points.clone();
        if a != b {
            pts.push(*a);
        }
        if fast::self_contact(&pts, true).1 {
            let rings = rpoly::even_odd(&[rpoly::contour(&pts)]);
            closed.extend(rings.iter().flatten().map(|r| Path::new(rpoly::ring(r), true)));
        } else {
            closed.push(Path::new(pts, true));
        }
    }
    closed.retain(|p| p.is_closed());
    if closed.is_empty() {
        return Ok(None);
    }
    build_mask(&closed, 0.01, 0.0)
}

/// The outlines of the layers `ids` as they resolve on the paper: their transforms (their groups' too) and effects,
/// hidden or not, and nothing of the other layers (no masking, no regions). Ids no longer there are left out.
pub fn shapes(state: &State, pens: &[Value], ids: &[String]) -> Result<Shapes, String> {
    let sources: Vec<String> = ids.iter().filter(|id| state.layer_index(id).is_some()).cloned().collect();
    if sources.is_empty() {
        return Ok(Shapes::default());
    }
    let mut p = state.clone();
    let tween = sources.iter().any(|id| p.layer(id).is_ok_and(|l| source_type(l) == "tween"));
    for i in 0..p.layers.len() {
        let id = id_of(&p.layers[i]).to_string();
        let wanted = sources.contains(&id);
        if !wanted && !tween {
            p.geometry.remove(&id);
        }
        let l = p.layer_mut(i);
        for (k, v) in [("visible", wanted), ("inherited_visible", wanted), ("draw", true), ("region", false), ("occluder", false), ("receives_occlusion", false)] {
            l.insert(k.into(), json!(v));
        }
    }
    for g in &mut p.groups {
        let g = Arc::make_mut(g);
        g.insert("visible".into(), json!(true));
        g.insert("inherited_visible".into(), json!(true));
    }
    let mut resolver = Resolver::new(ResolveOptions::fast())?;
    resolver.opts.exactness = Exactness::Exact;
    let drawing = crate::resolve::resolve(&p, pens, &[], &mut resolver, None)?.map_err(|what| format!("these shapes need modules the Rust engine lacks: {}", what.join(", ")))?;
    let mut open = 0;
    let mut regions = Vec::new();
    let mut gave: HashSet<&str> = HashSet::new();
    for (id, paths) in drawing.layers.iter().filter(|(id, _)| sources.contains(id)) {
        if let Some(r) = region(paths, &mut open)? {
            regions.push(r);
            gave.insert(id);
        }
    }
    let sources: Vec<String> = sources.iter().filter(|id| gave.contains(id.as_str())).cloned().collect();
    let whole = fast::shapes_of(&poly::unary_union(&regions)?);
    // Rounded to a thousandth of a millimetre: what a member stores is what it was drawn on.
    let round = |q: &Pt| ((q.0 * 1000.0).round() / 1000.0, (q.1 * 1000.0).round() / 1000.0);
    let outlines = whole.iter().flatten().map(|r| r.iter().map(round).collect()).collect();
    Ok(Shapes { outlines, shapes: whole.len(), open, sources })
}

pub fn outlines_json(outlines: &[Vec<Pt>]) -> Value {
    json!(outlines)
}

/// Rings from JSON (`[[[x, y], ...], ...]`).
pub fn outlines_of(v: &Value) -> Result<Vec<Vec<Pt>>, String> {
    let point = |p: &Value| Some((p.get(0)?.as_f64()?, p.get(1)?.as_f64()?));
    v.as_array()
        .and_then(|rings| rings.iter().map(|r| r.as_array()?.iter().map(point).collect::<Option<Vec<Pt>>>()).collect())
        .ok_or_else(|| "`outlines`: a list of rings of [x, y] is required".into())
}

/// What a kept group was made with: its recipe (each ink on the pen its layer has now), its shape layers, and the
/// outlines it was drawn on.
#[derive(Clone, Debug, PartialEq)]
pub struct Kept {
    pub group: Option<String>,
    pub recipe: Value,
    pub sources: Vec<String>,
    pub outlines: Vec<Vec<Pt>>,
}

pub fn is_member(l: &Obj) -> bool {
    source_type(l) == "generator" && crate::model::generator(l) == Some(MODULE)
}

fn ink_of(l: &Obj) -> Option<usize> {
    let params = source(l).get("params")?;
    params.get("ink")?.as_u64().map(|i| i as usize).filter(|i| *i < INKS)
}

/// The members of the group `gid` made by a finish, as positions in `layers`.
fn members(state: &State, gid: &str) -> Vec<usize> {
    (0..state.layers.len()).filter(|i| group_id(&state.layers[*i]) == Some(gid) && is_member(&state.layers[*i])).collect()
}

/// The finish the layer `id` belongs to; `None` when it is not one's member.
pub fn kept(state: &State, id: &str) -> Option<Kept> {
    let l = state.layer(id).ok().filter(|l| is_member(l))?;
    let params = source(l).get("params")?.as_object()?;
    let gid = group_id(l).map(String::from);
    let mut recipe = params.clone();
    for k in ["ink", "sources", "outlines"] {
        recipe.remove(k);
    }
    // A pen given to a member since (the inspector, the Pens rows) is the ink's pen now.
    for i in gid.as_deref().map(|g| members(state, g)).unwrap_or_default() {
        let l = &state.layers[i];
        // (Its own colour kept on a pen of the document's alone is no pen he chose.)
        if let (Some(ink), Some(pen)) = (ink_of(l), get_str(l, "pen_id").filter(|p| !p.starts_with(OWN_PEN))) {
            if let Some(ink) = recipe.get_mut("inks").and_then(|v| v.get_mut(ink)).and_then(Value::as_object_mut) {
                ink.insert("pen_id".into(), json!(pen));
            }
        }
    }
    let sources = params.get("sources").and_then(Value::as_array).into_iter().flatten().filter_map(Value::as_str).map(String::from).collect();
    Some(Kept { group: gid, recipe: Value::Object(recipe), sources, outlines: outlines_of(params.get("outlines")?).ok()? })
}

/// A member drawn again from its own params.
pub fn redraw(params: &Value, bed: (f64, f64)) -> Result<Vec<Path>, String> {
    let ink = params.get("ink").and_then(Value::as_u64).filter(|i| (*i as usize) < INKS).ok_or("a finish layer names its ink, 0 to 3")? as usize;
    let mut drawn = finish::run(&outlines_of(params.get("outlines").unwrap_or(&Value::Null))?, bed, 0.0, params)?;
    // (A layer whose ink its finish no longer has draws nothing.)
    Ok(drawn.inks.get_mut(ink).map(std::mem::take).unwrap_or_default().into_iter().map(Path::open).collect())
}

/// The recipe with each ink's colour and width taken from its pen, where it has one this document knows: a pen's real
/// width is what the finish counts with.
pub fn on_pens(recipe: &Value, pen: &dyn Fn(&str) -> Option<Value>) -> Params {
    let mut p = Params::from_json(recipe);
    for ink in &mut p.inks {
        match ink.pen_id.as_deref().and_then(pen) {
            Some(found) => {
                if let Some(c) = found.get("color").and_then(Value::as_str).filter(|c| pens::is_hex(c)) {
                    ink.color = c.to_ascii_uppercase();
                }
                if let Some(w) = found.get("line_diameter_mm").and_then(Value::as_f64) {
                    ink.width = w.clamp(finish::WIDTHS.0, finish::WIDTHS.1);
                }
            }
            None => ink.pen_id = None,
        }
    }
    p
}

impl Document {
    /// The pen an ink is kept on: its own; else one of the library or the document with its colour and width; else a pen
    /// of the document's alone (`pens_used`), which the machine's library never hears of.
    fn finish_pen(&self, p: &mut State, ink: &finish::Ink) -> Result<String, String> {
        if let Some(id) = ink.pen_id.as_deref().filter(|id| self.pen(id).is_some()) {
            self.snapshot_pen(p, Some(id));
            return Ok(id.to_string());
        }
        let used: Vec<Value> = p.meta.get("pens_used").and_then(Value::as_object).into_iter().flatten().map(|(_, v)| v.clone()).collect();
        let same = |v: &&Value| {
            v.get("color").and_then(Value::as_str).is_some_and(|c| c.eq_ignore_ascii_case(&ink.color))
                && v.get("line_diameter_mm").and_then(Value::as_f64).is_some_and(|w| (w - ink.width).abs() < 0.005)
                && v.get("opacity").and_then(Value::as_f64).unwrap_or(1.0) == 1.0
        };
        if let Some(found) = self.pens.iter().chain(&used).find(same) {
            let id = pens::id(found).to_string();
            self.snapshot_pen(p, Some(&id));
            return Ok(id);
        }
        let id = format!("{OWN_PEN}{}-{:03}", ink.color[1..].to_ascii_lowercase(), (ink.width * 100.0).round() as i64);
        let pen = pens::completed(&json!({"id": id, "name": format!("{} {} mm", ink.color, ink.width), "color": ink.color, "line_diameter_mm": ink.width}))?;
        let meta = Arc::make_mut(&mut p.meta);
        if let Some(used) = meta.entry("pens_used").or_insert_with(|| json!({})).as_object_mut() {
            used.insert(id.clone(), pen);
        }
        Ok(id)
    }

    /// Keeps the finish `recipe` on the shapes of the layers `sources`: a new group on top, or, with `replace`, the
    /// kept group changed in place (its members keep their ids, places, effects and transforms; an ink whose layer was
    /// deleted comes back, and one the finish no longer has goes; a name nobody changed follows the finish). `outlines` are the ones shown when it is kept; without them they are read from the layers
    /// now. `hide` hides the shape layers in the same step.
    pub fn keep_finish_group(&mut self, recipe: &Value, sources: &[String], outlines: Option<Vec<Vec<Pt>>>, hide: bool, replace: Option<&str>) -> Result<Applied, String> {
        let outlines = match outlines {
            Some(o) => o,
            None => shapes(&self.state, &self.pens, sources)?.outlines,
        };
        if outlines.is_empty() {
            return Err("no closed shape to finish: select layers with closed lines".into());
        }
        let old = match replace {
            None => Vec::new(),
            Some(gid) => {
                group(&self.state, gid)?;
                let old = members(&self.state, gid);
                if old.is_empty() {
                    return Err("that group holds no finish to replace".into());
                }
                old
            }
        };
        let params = on_pens(recipe, &|id| self.pen(id));
        let mut full = params.to_json();
        let Drawn { inks } = finish::run(&outlines, self.state.bed(), 0.0, &full)?;
        if inks.iter().all(Vec::is_empty) {
            return Err("the finish drew nothing here: the shapes are off the bed or thinner than the pens".into());
        }
        let mut p = self.state.clone();
        let mut pens = Vec::new();
        for ink in &params.inks {
            pens.push(self.finish_pen(&mut p, ink)?);
        }
        if let Some(id) = recipe.get("preset") {
            full["preset"] = id.clone();
        }
        full["sources"] = json!(sources);
        full["outlines"] = outlines_json(&outlines);
        let gid = match replace {
            Some(gid) => gid.to_string(),
            None => {
                let gid = self.new_id();
                p.groups.push(Arc::new(complete_group(&json!({"id": gid, "name": name_of(recipe)}), None)?));
                gid
            }
        };
        let names = params.ink_names();
        // What the group and its members were called when they were kept, to tell a name somebody gave.
        let before = old.first().and_then(|i| source(&self.state.layers[*i]).get("params").cloned()).unwrap_or(Value::Null);
        let names_before = Params::from_json(&before).ink_names();
        if replace.is_some() && name_of(&before) != name_of(recipe) {
            if let Some(g) = p.groups.iter_mut().find(|g| id_of(g) == gid && get_str(g, "name") == Some(name_of(&before))) {
                Arc::make_mut(g).insert("name".into(), json!(name_of(recipe)));
            }
        }
        let mut ids = Vec::new();
        // Where the next member goes: after the one before it, or with a new group on top.
        let mut at = old.first().copied().unwrap_or(p.layers.len());
        let like = old.first().map(|i| self.state.layers[*i].clone());
        for (k, marks) in inks.into_iter().enumerate() {
            let mut own = full.clone();
            own["ink"] = json!(k);
            let paths: Vec<Path> = marks.into_iter().map(Path::open).collect();
            let theirs: Vec<usize> = (0..p.layers.len()).filter(|i| group_id(&p.layers[*i]) == Some(gid.as_str()) && is_member(&p.layers[*i]) && ink_of(&p.layers[*i]) == Some(k)).collect();
            for i in &theirs {
                let l = p.layer_mut(*i);
                l.get_mut("source").and_then(Value::as_object_mut).ok_or("source")?.insert("params".into(), own.clone());
                l.insert("pen_id".into(), json!(pens[k]));
                if get_str(l, "name") == names_before.get(k).copied() {
                    l.insert("name".into(), json!(names[k]));
                }
                let id = id_of(l).to_string();
                p.geometry.insert(id.clone(), Block::generated(paths.clone(), MODULE));
                ids.push(id);
                at = *i + 1;
            }
            if theirs.is_empty() {
                let id = loop {
                    let id = self.new_id();
                    if p.layer_index(&id).is_none() && p.group_index(&id).is_none() {
                        break id;
                    }
                };
                let mut layer = complete_layer(
                    &json!({"id": id, "name": names[k], "group_id": gid, "pen_id": pens[k],
                            "source": {"type": "generator", "generator": MODULE, "params": own}}),
                    None,
                )?;
                if let Some(t) = like.as_ref().and_then(|l| l.get("transform")) {
                    layer.insert("transform".into(), t.clone());
                }
                p.layers.insert(at, Arc::new(layer));
                p.geometry.insert(id.clone(), Block::generated(paths, MODULE));
                ids.push(id);
                at += 1;
            }
        }
        // An ink this finish does not have (One drop has three): its layer goes.
        let over: Vec<String> = p.layers.iter().filter(|l| group_id(l) == Some(gid.as_str()) && is_member(l) && ink_of(l).is_none_or(|k| k >= names.len())).map(|l| id_of(l).to_string()).collect();
        p.layers.retain(|l| !over.iter().any(|id| id == id_of(l)));
        over.iter().for_each(|id| {
            p.geometry.remove(id);
        });
        if hide {
            for id in sources {
                let Some(i) = p.layer_index(id).filter(|i| get_bool(&p.layers[*i], "visible", true)) else { continue };
                p.layer_mut(i).insert("visible".into(), json!(false));
            }
        }
        self.commit_hierarchy(p)?;
        let what = if replace.is_some() { "replaced the finish" } else { "kept as a group" };
        let answer = json!({"group": Value::Object((**self.state.groups.iter().find(|g| id_of(g) == gid).ok_or("group vanished")?).clone()), "ids": ids});
        Ok(Applied { what, select: Some(vec![gid]), answer })
    }

    /// `regenerate` for a finish's member: drawn again from its stored outlines, with `params` over its own.
    pub(super) fn regenerate_finish(&mut self, id: &str, params: Option<Obj>, coalesce: Coalesce) -> Result<Applied, String> {
        let at = self.state.layer_index(id).ok_or_else(|| format!("unknown layer: '{id}'"))?;
        let mut full = source(&self.state.layers[at]).get("params").and_then(Value::as_object).cloned().unwrap_or_default();
        full.extend(params.unwrap_or_default());
        let full = Value::Object(full);
        let paths = redraw(&full, self.state.bed())?;
        let mut p = self.state.clone();
        p.layer_mut(at).get_mut("source").and_then(Value::as_object_mut).ok_or("source")?.insert("params".into(), full);
        p.geometry.insert(id.to_string(), Block::generated(paths, MODULE));
        let answer = Value::Object((*p.layers[at]).clone());
        self.commit(p, coalesce.key(id));
        Ok(Applied { what: "regenerated", select: None, answer })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    use axibridge_engine::geom::poly::GeomLike as _;

    fn rect(doc: &mut Document, x: f64, y: f64, w: f64, h: f64) -> String {
        let c = |x: f64, y: f64| json!({"x": x, "y": y, "in_handle": null, "out_handle": null});
        let params = json!({"subpaths": [{"anchors": [c(x, y), c(x + w, y), c(x + w, y + h), c(x, y + h)], "closed": true}], "flatten_tol": 0.05});
        doc.add_generator_layer("pen", params.as_object().unwrap()).unwrap().select.unwrap()[0].clone()
    }

    fn document() -> Document {
        Document::new(State::from_python_json(&json!({"name": "finish", "view": "landscape"})).unwrap())
    }

    fn area(s: &Shapes) -> f64 {
        s.outlines.iter().map(|r| r.windows(2).map(|w| w[0].0 * w[1].1 - w[1].0 * w[0].1).sum::<f64>() / 2.0).sum::<f64>().abs()
    }

    fn visible(doc: &Document, id: &str) -> bool {
        get_bool(doc.state().layer(id).unwrap(), "visible", true)
    }

    fn recipe() -> Value {
        json!({"preset": "e11", "depth": 12, "mark": 0.5})
    }

    #[test]
    fn shapes_join_keep_holes_and_leave_open_lines_out() {
        let mut doc = document();
        let a = rect(&mut doc, 20.0, 20.0, 60.0, 60.0);
        let b = rect(&mut doc, 60.0, 40.0, 60.0, 20.0);
        let line = json!({"subpaths": [{"anchors": [{"x": 0.0, "y": 0.0}, {"x": 50.0, "y": 9.0}], "closed": false}]});
        let open = doc.add_generator_layer("pen", line.as_object().unwrap()).unwrap().select.unwrap()[0].clone();
        let s = shapes(doc.state(), &[], &[a.clone(), b, open, "gone".into()]).unwrap();
        assert_eq!((s.shapes, s.outlines.len(), s.open, s.sources.len()), (1, 1, 1, 2));
        assert!((area(&s) - (3600.0 + 1200.0 - 400.0)).abs() < 0.1, "{}", area(&s));
        // Hidden, moved, and masked by nothing: the shape as it stands on the paper.
        doc.patch_layer(&a, json!({"visible": false, "transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 5, "f": 0}}).as_object().unwrap()).unwrap();
        let s = shapes(doc.state(), &[], &[a]).unwrap();
        assert_eq!(s.outlines[0].iter().map(|p| p.0).fold(f64::INFINITY, f64::min), 25.0);
        // One layer: a line inside another is a hole; a line that crosses itself counts even-odd.
        let sq = |x: f64, s: f64| Path::open(vec![(x, x), (x + s, x), (x + s, x + s), (x, x + s), (x, x)]);
        let holes = region(&[sq(0.0, 30.0), sq(10.0, 5.0)], &mut 0).unwrap().unwrap();
        assert!((holes.area() - 875.0).abs() < 1e-6);
        let bow = region(&[Path::open(vec![(0.0, 0.0), (10.0, 10.0), (10.0, 0.0), (0.0, 10.0), (0.0, 0.2)])], &mut 0).unwrap().unwrap();
        assert!((bow.area() - 50.0).abs() < 1.0, "{}", bow.area());
    }

    #[test]
    fn keep_hide_undo_and_replace_are_one_step_each() {
        let mut doc = document();
        let a = rect(&mut doc, 20.0, 20.0, 60.0, 60.0);
        let rev = doc.rev();
        let kept_as = doc.keep_finish_group(&recipe(), &[a.clone()], None, true, None).unwrap();
        assert_eq!(doc.rev(), rev + 1);
        let gid = kept_as.select.unwrap()[0].clone();
        assert_eq!(doc.state().groups[0]["name"], "Grown in");
        let ids: Vec<String> = doc.state().layers.iter().skip(1).map(|l| id_of(l).to_string()).collect();
        assert_eq!(ids.len(), 4);
        assert!(!visible(&doc, &a));
        // The pens are the document's own; no library pen was asked for.
        let used = doc.state().meta["pens_used"].as_object().unwrap().clone();
        assert_eq!(used.len(), 4);
        assert_eq!(used["finish-dcd8d2-150"]["line_diameter_mm"], 1.5);
        assert!(doc.state().layers[1..].iter().all(|l| !doc.state().geometry[id_of(l)].paths.is_empty()));
        doc.undo().unwrap();
        assert_eq!(doc.state().layers.len(), 1);
        assert!(visible(&doc, &a) && doc.state().groups.is_empty());
        doc.redo().unwrap();
        assert!(!visible(&doc, &a));

        // The shape moves; a member gets a pen and an effect, another is deleted; the group is replaced in place.
        doc.patch_layer(&a, json!({"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 100, "f": 0}}).as_object().unwrap()).unwrap();
        doc.set_library(vec![pens::completed(&json!({"id": "fine", "name": "Fine", "color": "#205ea6", "line_diameter_mm": 0.4})).unwrap()]);
        doc.assign_pen(&[ids[3].clone()], Some("fine")).unwrap();
        doc.delete_layers(&[ids[1].clone()], true).unwrap();
        let k = kept(doc.state(), &ids[3]).unwrap();
        assert_eq!((k.group.as_deref(), k.sources.as_slice()), (Some(gid.as_str()), &[a.clone()][..]));
        assert_eq!(k.recipe["inks"][3]["pen_id"], "fine");
        assert!(k.recipe["inks"][0]["pen_id"].is_null(), "the preset's own ink is no chosen pen");
        let now = shapes(doc.state(), &[], &k.sources).unwrap();
        assert_ne!(now.outlines, k.outlines);
        let rev = doc.rev();
        doc.keep_finish_group(&k.recipe, &k.sources, Some(now.outlines), true, Some(&gid)).unwrap();
        assert_eq!(doc.rev(), rev + 1);
        let after: Vec<String> = doc.state().layers.iter().skip(1).map(|l| id_of(l).to_string()).collect();
        assert_eq!((after.len(), &after[0], &after[2], &after[3]), (4, &ids[0], &ids[2], &ids[3]));
        assert_eq!(get_str(doc.state().layer(&ids[3]).unwrap(), "pen_id"), Some("fine"));
        let edge = kept(doc.state(), &ids[3]).unwrap();
        assert_eq!((edge.recipe["inks"][3]["width"].as_f64(), edge.recipe["inks"][3]["color"].as_str()), (Some(0.4), Some("#205EA6")));
        assert!(doc.state().geometry[&ids[0]].paths.iter().flat_map(|p| &p.points).all(|q| q.0 > 119.0));
        assert_eq!(doc.state().groups.len(), 1);
    }

    #[test]
    fn a_member_redraws_from_what_it_stores_and_refusals_change_nothing() {
        let mut doc = document();
        let a = rect(&mut doc, 20.0, 20.0, 60.0, 60.0);
        let rev = doc.rev();
        assert!(doc.keep_finish_group(&recipe(), &["gone".into()], None, true, None).is_err());
        assert!(doc.keep_finish_group(&recipe(), &[a.clone()], None, true, Some("nope")).is_err());
        assert_eq!(doc.rev(), rev);
        doc.keep_finish_group(&recipe(), &[a.clone()], None, false, None).unwrap();
        assert!(visible(&doc, &a));
        let id = id_of(&doc.state().layers[2]).to_string();
        let was = doc.state().geometry[&id].paths.clone();
        doc.delete_layers(&[a.clone()], true).unwrap();
        doc.regenerate(&id, None, Coalesce::No).unwrap();
        assert!(doc.state().geometry[&id].paths == was);
        doc.regenerate(&id, json!({"depth": 20}).as_object().cloned(), Coalesce::No).unwrap();
        assert!(doc.state().geometry[&id].paths != was);
        // The shapes gone: the stored outlines are still there.
        let k = kept(doc.state(), &id).unwrap();
        assert!(shapes(doc.state(), &[], &k.sources).unwrap().outlines.is_empty() && !k.outlines.is_empty());
    }

    /// Every new finish: kept, undone, redone, replaced on a moved shape, and its members drawn again as stored.
    #[test]
    fn mould_and_worn_surface_keep_reopen_and_update_like_the_first() {
        for (preset, group, names) in [
            ("damp", "Mould", vec!["Ground", "Front", "Growth", "Rings"]),
            ("drop", "Mould", vec!["Ground", "Halo", "Core"]),
            ("scraped", "Worn surface", vec!["Ground", "Second", "Third", "Top"]),
            ("pelt", "Worn surface", vec!["Ground", "Second", "Third", "Top"]),
        ] {
            let mut doc = document();
            let a = rect(&mut doc, 20.0, 20.0, 60.0, 60.0);
            let recipe = json!({"preset": preset, "mark": 0.4, "patches": 0.4, "spread": 30, "slide": [50, 50], "spots": [[40, 40, 0, 0]]});
            let gid = doc.keep_finish_group(&recipe, &[a.clone()], None, true, None).unwrap().select.unwrap()[0].clone();
            let of = |doc: &Document| -> Vec<String> { doc.state().layers.iter().skip(1).map(|l| get_str(l, "name").unwrap().to_string()).collect() };
            assert_eq!((doc.state().groups[0]["name"].as_str(), of(&doc)), (Some(group), names.iter().map(|n| (*n).to_string()).collect()), "{preset}");
            let state = doc.state().clone();
            let ids: Vec<String> = state.layers.iter().skip(1).map(|l| id_of(l).to_string()).collect();
            assert!(ids.iter().any(|id| !state.geometry[id].paths.is_empty()));
            doc.undo().unwrap();
            assert_eq!((doc.state().layers.len(), doc.state().groups.len(), visible(&doc, &a)), (1, 0, true));
            doc.redo().unwrap();
            assert_eq!(of(&doc).len(), names.len());
            // Drawn again from what a member stores: the same lines.
            let was = doc.state().geometry[&ids[0]].paths.clone();
            doc.regenerate(&ids[0], None, Coalesce::No).unwrap();
            assert!(doc.state().geometry[&ids[0]].paths == was, "{preset}");
            doc.patch_layer(&a, json!({"transform": {"a": 1, "b": 0, "c": 0, "d": 1, "e": 90, "f": 0}}).as_object().unwrap()).unwrap();
            let k = kept(doc.state(), &ids[0]).unwrap();
            let now = shapes(doc.state(), &[], &k.sources).unwrap();
            let rev = doc.rev();
            doc.keep_finish_group(&k.recipe, &k.sources, Some(now.outlines), true, Some(&gid)).unwrap();
            assert_eq!((doc.rev(), doc.state().layers.len()), (rev + 1, 1 + names.len()));
            assert!(ids.iter().flat_map(|id| &doc.state().geometry[id].paths).flat_map(|p| &p.points).all(|q| q.0 > 109.0), "{preset}: marks where the shape was");
        }
    }

    /// A kept group given another finish takes its name and its number of layers; names somebody gave stay.
    #[test]
    fn a_group_changes_its_finish_in_place() {
        let mut doc = document();
        let a = rect(&mut doc, 20.0, 20.0, 60.0, 60.0);
        // As a group kept before there was a second finish stored it: no word of which one it is but its own.
        let gid = doc.keep_finish_group(&recipe(), &[a.clone()], None, true, None).unwrap().select.unwrap()[0].clone();
        let ids: Vec<String> = doc.state().layers.iter().skip(1).map(|l| id_of(l).to_string()).collect();
        doc.patch_layer(&ids[0], json!({"name": "My paper"}).as_object().unwrap()).unwrap();
        let drop = json!({"finish": "mould", "preset": "drop", "mark": 0.4, "spread": 30});
        doc.keep_finish_group(&drop, &[a.clone()], None, true, Some(&gid)).unwrap();
        let names = |doc: &Document| -> Vec<String> { doc.state().layers.iter().skip(1).map(|l| get_str(l, "name").unwrap().to_string()).collect() };
        assert_eq!((doc.state().groups[0]["name"].as_str(), names(&doc)), (Some("Mould"), vec!["My paper".to_string(), "Halo".into(), "Core".into()]));
        assert!(!doc.state().geometry.contains_key(&ids[3]));
        let k = kept(doc.state(), &ids[1]).unwrap();
        assert_eq!((k.recipe["finish"].as_str(), k.recipe["inks"].as_array().map(Vec::len)), (Some("mould"), Some(3)));
        doc.keep_finish_group(&json!({"preset": "scraped", "mark": 0.4}), &[a], None, true, Some(&gid)).unwrap();
        assert_eq!((doc.state().groups[0]["name"].as_str(), names(&doc)), (Some("Worn surface"), vec!["My paper".to_string(), "Second".into(), "Third".into(), "Top".into()]));
        doc.undo().unwrap();
        doc.undo().unwrap();
        assert_eq!((doc.state().groups[0]["name"].as_str(), names(&doc)[3].as_str()), (Some("Grown in"), "Edge"));
    }
}
