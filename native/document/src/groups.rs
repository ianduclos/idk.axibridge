//! `groups.py` and `group_session.py`, ported literally (DOCUMENT.md B3: "group operations").
//! The plotting order stays `layers`; groups are a hierarchy over consecutive layers.

use std::collections::{HashMap, HashSet};

use serde_json::{json, Value};

use crate::affine::{inverse, mul, Affine};
use crate::model::{
    affine_field, affine_map, get_bool, get_str, id_of, set_affine, set_affine_map, source_type, transform, tween_ref_ids,
    tween_refs, Obj, State,
};

/// A selection target: `{"kind": "layer" | "group", "id"}`.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct Target {
    pub kind: String,
    pub id: String,
}

impl Target {
    pub fn layer(id: &str) -> Target {
        Target { kind: "layer".into(), id: id.into() }
    }
    pub fn group(id: &str) -> Target {
        Target { kind: "group".into(), id: id.into() }
    }
    pub fn to_json(&self) -> Value {
        json!({ "kind": self.kind, "id": self.id })
    }
    pub fn from_json(v: &Value) -> Result<Target, String> {
        let kind = v.get("kind").and_then(Value::as_str).unwrap_or("").to_string();
        let id = v.get("id").and_then(Value::as_str).ok_or("target: id required")?.to_string();
        Ok(Target { kind, id })
    }
}

/// `group(project, gid)`
pub fn group<'a>(p: &'a State, gid: &str) -> Result<&'a Obj, String> {
    p.group_index(gid).map(|i| &*p.groups[i]).ok_or_else(|| format!("unknown group: {gid}"))
}

/// `chain(project, gid)`: the groups from the outermost down to `gid`.
pub fn chain(p: &State, gid: Option<&str>) -> Result<Vec<String>, String> {
    let mut out: Vec<String> = Vec::new();
    let mut at = gid.filter(|g| !g.is_empty()).map(String::from);
    while let Some(g) = at {
        if out.contains(&g) {
            return Err("group cycle".into());
        }
        let parent = get_str(group(p, &g)?, "parent_id").filter(|g| !g.is_empty()).map(String::from);
        out.push(g);
        at = parent;
    }
    out.reverse();
    Ok(out)
}

/// `world(project, gid)`
pub fn world(p: &State, gid: Option<&str>) -> Result<Affine, String> {
    let mut result = Affine::IDENTITY;
    for g in chain(p, gid)? {
        result = mul(&result, &transform(group(p, &g)?));
    }
    Ok(result)
}

pub fn group_id(l: &Obj) -> Option<&str> {
    get_str(l, "group_id").filter(|g| !g.is_empty())
}

/// `descendants(project, gid)`: indices of the layers under `gid`.
pub fn descendants(p: &State, gid: &str) -> Result<Vec<usize>, String> {
    let mut out = Vec::new();
    for (i, l) in p.layers.iter().enumerate() {
        if chain(p, group_id(l))?.iter().any(|g| g == gid) {
            out.push(i);
        }
    }
    Ok(out)
}

/// `target_layers(project, t)`: indices.
pub fn target_layers(p: &State, t: &Target) -> Result<Vec<usize>, String> {
    if t.kind == "group" {
        group(p, &t.id)?;
        return descendants(p, &t.id);
    }
    let l = p.layer(&t.id)?;
    if get_str(l, "animation_owner_id").is_some() {
        return Err("select the complete animation family".into());
    }
    let id = id_of(l).to_string();
    Ok(p.layers
        .iter()
        .enumerate()
        .filter(|(_, k)| id_of(k) == id || get_str(k, "animation_owner_id") == Some(id.as_str()))
        .map(|(i, _)| i)
        .collect())
}

/// `parent(project, t)`
pub fn parent(p: &State, t: &Target) -> Result<Option<String>, String> {
    if t.kind == "group" {
        Ok(get_str(group(p, &t.id)?, "parent_id").map(String::from))
    } else {
        Ok(get_str(p.layer(&t.id)?, "group_id").map(String::from))
    }
}

/// `normalize(project, targets)`
pub fn normalize(p: &State, targets: &[Target]) -> Result<Vec<Target>, String> {
    let mut out: Vec<Target> = Vec::new();
    let mut seen = HashSet::new();
    for t in targets {
        if t.kind != "layer" && t.kind != "group" {
            return Err("invalid selection kind".into());
        }
        parent(p, t)?;
        if seen.insert(t.clone()) {
            out.push(t.clone());
        }
    }
    let selected: HashSet<String> = out.iter().filter(|t| t.kind == "group").map(|t| t.id.clone()).collect();
    let mut kept = Vec::new();
    for t in out {
        let pid = parent(p, &t)?;
        if !chain(p, pid.as_deref())?.iter().any(|g| selected.contains(g)) {
            kept.push(t);
        }
    }
    for t in &kept {
        target_layers(p, t)?;
    }
    Ok(kept)
}

/// `siblings(project, pid)`
pub fn siblings(p: &State, pid: Option<&str>) -> Result<Vec<Target>, String> {
    let pid = pid.filter(|g| !g.is_empty());
    let mut out = Vec::new();
    let mut seen = HashSet::new();
    for l in &p.layers {
        if get_str(l, "animation_owner_id").is_some() {
            continue;
        }
        let cs = chain(p, group_id(l))?;
        let remaining: Vec<String> = match pid {
            Some(pid) => match cs.iter().position(|g| g == pid) {
                Some(at) => cs[at + 1..].to_vec(),
                None => continue,
            },
            None => cs,
        };
        let t = match remaining.first() {
            Some(g) => Target::group(g),
            None => Target::layer(id_of(l)),
        };
        if seen.insert(t.clone()) {
            out.push(t);
        }
    }
    Ok(out)
}

/// `validate_hierarchy(project)`
pub fn validate_hierarchy(p: &State) -> Result<(), String> {
    let gids: Vec<&str> = p.groups.iter().map(|g| id_of(g)).collect();
    let lids: Vec<&str> = p.layers.iter().map(|l| id_of(l)).collect();
    let gs: HashSet<&str> = gids.iter().copied().collect();
    let ls: HashSet<&str> = lids.iter().copied().collect();
    if ls.len() != lids.len() || gs.len() != gids.len() || !gs.is_disjoint(&ls) {
        return Err("duplicate hierarchy id".into());
    }
    for g in &p.groups {
        let gid = id_of(g);
        chain(p, Some(gid))?;
        inverse(&transform(g))?;
        let ids = descendants(p, gid)?;
        let consecutive = !ids.is_empty() && ids.iter().enumerate().all(|(k, &i)| i == ids[0] + k);
        if !consecutive {
            return Err("groups must contain consecutive complete siblings".into());
        }
    }
    for l in &p.layers {
        chain(p, group_id(l))?;
        if let Some(owner) = get_str(l, "animation_owner_id") {
            if get_str(l, "group_id") != get_str(p.layer(owner)?, "group_id") {
                return Err("split animation family".into());
            }
        }
    }
    Ok(())
}

/// The refs `tween_frames` reads (`keys or [a, b]`), each required to name a layer.
fn frame_refs(l: &Obj) -> Vec<Value> {
    tween_refs(l)
}

/// `tween_frames(project, layer)`: (input frame, reference id -> frame), in reference order.
pub fn tween_frames(p: &State, layer: &Obj) -> Result<(Affine, Vec<(String, Affine)>), String> {
    let own = chain(p, group_id(layer))?;
    let refs: Vec<String> = frame_refs(layer)
        .iter()
        .map(|v| v.as_str().map(String::from).ok_or_else(|| "unknown layer: None".to_string()))
        .collect::<Result<_, _>>()?;
    let mut plain = own.is_empty()
        && affine_field(layer, "tween_input_transform") == Affine::IDENTITY
        && affine_map(layer, "tween_reference_transforms").is_empty();
    if plain {
        for r in &refs {
            if group_id(p.layer(r)?).is_some() {
                plain = false;
            }
        }
    }
    if plain {
        let mut out = Vec::new();
        for r in &refs {
            push_unique(&mut out, r, transform(p.layer(r)?));
        }
        return Ok((Affine::IDENTITY, out));
    }
    let lt = transform(layer);
    let input = mul(&mul(&inverse(&lt)?, &mul(&world(p, group_id(layer))?, &lt)), &affine_field(layer, "tween_input_transform"));
    let extra = affine_map(layer, "tween_reference_transforms");
    let mut result = Vec::new();
    for rid in &refs {
        let r = p.layer(rid)?;
        let mut shared: Vec<String> = Vec::new();
        for (a, b) in own.iter().zip(chain(p, group_id(r))?.iter()) {
            if a != b {
                break;
            }
            shared.push(a.clone());
        }
        let shared_tf = world(p, shared.last().map(String::as_str))?;
        let base = if source_type(r) == "tween" { transform(r) } else { mul(&world(p, group_id(r))?, &transform(r)) };
        let own_extra = extra.iter().find(|(k, _)| k == rid).map(|(_, a)| *a).unwrap_or_default();
        push_unique(&mut result, rid, mul(&own_extra, &mul(&inverse(&shared_tf)?, &base)));
    }
    Ok((input, result))
}

/// A Python dict assignment: an existing key keeps its place and takes the new value.
fn push_unique(out: &mut Vec<(String, Affine)>, k: &str, v: Affine) {
    match out.iter_mut().find(|(id, _)| id == k) {
        Some(slot) => slot.1 = v,
        None => out.push((k.to_string(), v)),
    }
}

/// `layer_effect_seed`: the field, else `sha256(id)[:4]`.
pub fn layer_effect_seed(l: &Obj) -> i64 {
    match l.get("effect_seed").and_then(Value::as_i64) {
        Some(s) => s,
        None => {
            let d = axibridge_engine::sha256::sha256(id_of(l).as_bytes());
            u32::from_be_bytes([d[0], d[1], d[2], d[3]]) as i64
        }
    }
}

/// What `_frames_before` keeps per tween: input frame, reference frames, baselines.
pub type Frames = Vec<(String, Affine, Vec<(String, Affine)>, Vec<(String, Affine)>)>;

/// `GroupSessionMixin._frames_before`
pub fn frames_before(p: &State) -> Result<Frames, String> {
    let mut out = Vec::new();
    for l in &p.layers {
        if source_type(l) != "tween" {
            continue;
        }
        let (input, refs) = tween_frames(p, l)?;
        let stored = affine_map(l, "tween_reference_baselines");
        let mut baselines = Vec::new();
        for rid in tween_ref_ids(l) {
            let b = match stored.iter().find(|(k, _)| *k == rid) {
                Some((_, a)) => *a,
                None => transform(p.layer(&rid)?),
            };
            push_unique(&mut baselines, &rid, b);
        }
        out.push((id_of(l).to_string(), input, refs, baselines));
    }
    Ok(out)
}

/// `GroupSessionMixin._preserve_frames`
pub fn preserve_frames(p: &mut State, frames: &Frames) -> Result<(), String> {
    for (lid, old_input, old_refs, baselines) in frames {
        let i = p.layer_index(lid).ok_or_else(|| format!("unknown layer: '{lid}'"))?;
        {
            let l = p.layer_mut(i);
            set_affine(l, "tween_input_transform", &Affine::IDENTITY);
            set_affine_map(l, "tween_reference_transforms", &[]);
            set_affine_map(l, "tween_reference_baselines", baselines);
        }
        let (new_input, new_refs) = tween_frames(p, &p.layers[i].clone())?;
        let input = mul(&inverse(&new_input)?, old_input);
        let mut refs = Vec::new();
        for (rid, r) in old_refs {
            let n = new_refs.iter().find(|(k, _)| k == rid).map(|(_, a)| *a).ok_or_else(|| format!("'{rid}'"))?;
            push_unique(&mut refs, rid, mul(r, &inverse(&n)?));
        }
        let l = p.layer_mut(i);
        set_affine(l, "tween_input_transform", &input);
        set_affine_map(l, "tween_reference_transforms", &refs);
    }
    Ok(())
}

/// `Project.normalize_animation_order`: owned keys under their master, in reverse key order.
pub fn normalize_animation_order(p: &mut State) {
    let by_id: HashMap<String, usize> = p.layers.iter().enumerate().map(|(i, l)| (id_of(l).to_string(), i)).collect();
    let mut order = Vec::with_capacity(p.layers.len());
    for (i, l) in p.layers.iter().enumerate() {
        if get_str(l, "animation_owner_id").is_some() {
            continue;
        }
        if source_type(l) == "tween" {
            let refs = tween_refs(l);
            for k in refs.iter().rev() {
                if let Some(&ki) = k.as_str().and_then(|k| by_id.get(k)) {
                    if get_str(&p.layers[ki], "animation_owner_id") == Some(id_of(l)) {
                        order.push(ki);
                    }
                }
            }
        }
        order.push(i);
    }
    p.layers = order.into_iter().map(|i| p.layers[i].clone()).collect();
}

/// Groups that still hold a layer (`[g for g in groups if descendants(p, g.id)]`).
pub fn prune_empty_groups(p: &mut State) -> Result<(), String> {
    let mut keep = Vec::new();
    for g in &p.groups {
        if !descendants(p, id_of(g))?.is_empty() {
            keep.push(g.clone());
        }
    }
    p.groups = keep;
    Ok(())
}

/// `visible(project, layer)`: the layer's eye and every group above it.
pub fn visible(p: &State, l: &Obj) -> Result<bool, String> {
    if !(get_bool(l, "visible", true) && get_bool(l, "inherited_visible", true)) {
        return Ok(false);
    }
    for g in chain(p, group_id(l))? {
        let g = group(p, &g)?;
        if !(get_bool(g, "visible", true) && get_bool(g, "inherited_visible", true)) {
            return Ok(false);
        }
    }
    Ok(true)
}
