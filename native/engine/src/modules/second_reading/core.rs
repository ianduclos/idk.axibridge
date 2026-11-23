//! `sources/_second_reading.py`: passages, the shared geometry helpers, and the
//! encounters engine (choose / reconsider / make_action). The helpers are the
//! same functions `_second_reading_first.py` defines (identical code), so the
//! first engine uses these too.

use crate::geom::{Path, Pt};
use crate::pyfloat::{self, dist, hypot};
use crate::pyrandom::PyRandom;

use super::encounters::{encounters, yield_at};
use super::experiment;
use super::responses::{bridge, depart, insist, surround, transfer};

pub const MAX_MACHINE_POINTS: usize = 384;

/// `turn_rng(seed, turn, branch)`: `random.Random(int.from_bytes(blake2b(
/// f"{seed}:{turn}:{branch}", digest_size=16), "big"))`.
pub fn turn_rng(seed: i64, turn: i64, branch: i64) -> PyRandom {
    let digest = crate::blake2b::blake2b(format!("{seed}:{turn}:{branch}").as_bytes(), 16);
    PyRandom::from_be_bytes(&digest)
}

#[inline(always)]
pub fn add(a: Pt, b: Pt) -> Pt {
    (a.0 + b.0, a.1 + b.1)
}

#[inline(always)]
pub fn mul(a: Pt, k: f64) -> Pt {
    (a.0 * k, a.1 * k)
}

#[inline(always)]
pub fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

pub fn unit(v: Pt) -> Pt {
    let d = hypot(v.0, v.1);
    if d > 1e-10 { (v.0 / d, v.1 / d) } else { (1.0, 0.0) }
}

#[inline(always)]
pub fn normal(v: Pt) -> Pt {
    (-v.1, v.0)
}

/// `cubic(a, b, c, d, count)`: `(1-t)**3*a + 3*(1-t)**2*t*b + 3*(1-t)*t*t*c + t**3*d`.
pub fn cubic(a: Pt, b: Pt, c: Pt, d: Pt, count: usize) -> Vec<Pt> {
    let pw = pyfloat::pow;
    let den = (count - 1) as f64;
    (0..count)
        .map(|i| {
            let t = i as f64 / den;
            let u = 1.0 - t;
            let f = |a: f64, b: f64, c: f64, d: f64| {
                pw(u, 3.0) * a + 3.0 * pw(u, 2.0) * t * b + 3.0 * u * t * t * c + pw(t, 3.0) * d
            };
            (f(a.0, b.0, c.0, d.0), f(a.1, b.1, c.1, d.1))
        })
        .collect()
}

/// `resample(points, count)`: bounded arc-length resampling.
pub fn resample(points: &[Pt], count: usize) -> Vec<Pt> {
    if points.len() <= count {
        return points.to_vec();
    }
    let lengths: Vec<f64> = points.windows(2).map(|w| dist(w[0], w[1])).collect();
    let total = pyfloat::sum(lengths.iter().copied());
    if total <= 1e-10 {
        return vec![points[0], points[points.len() - 1]];
    }
    let mut out = Vec::with_capacity(count);
    out.push(points[0]);
    let (mut index, mut walked) = (0usize, 0.0f64);
    for i in 1..count - 1 {
        let distance = total * i as f64 / (count - 1) as f64;
        while index < lengths.len() - 1 && walked + lengths[index] < distance {
            walked += lengths[index];
            index += 1;
        }
        let t = (distance - walked) / pyfloat::max(lengths[index], 1e-10);
        out.push(add(points[index], mul(sub(points[index + 1], points[index]), t)));
    }
    out.push(points[points.len() - 1]);
    out
}

fn segment_clip(a: Pt, b: Pt, width: f64, height: f64) -> Option<(Pt, Pt)> {
    let (dx, dy) = sub(b, a);
    let (mut lo, mut hi) = (0.0f64, 1.0f64);
    for (p, q) in [(-dx, a.0), (dx, width - a.0), (-dy, a.1), (dy, height - a.1)] {
        if p.abs() < 1e-12 {
            if q < 0.0 {
                return None;
            }
        } else if p < 0.0 {
            lo = pyfloat::max(lo, q / p);
        } else {
            hi = pyfloat::min(hi, q / p);
        }
        if lo > hi {
            return None;
        }
    }
    let at = |t: f64| {
        let (x, y) = add(a, mul((dx, dy), t));
        (pyfloat::max(0.0, pyfloat::min(width, x)), pyfloat::max(0.0, pyfloat::min(height, y)))
    };
    Some((at(lo), at(hi)))
}

/// `clip_paths(paths, width, height)`: Liang-Barsky per segment, runs rejoined.
pub fn clip_paths(paths: &[Path], width: f64, height: f64) -> Vec<Path> {
    let mut out = Vec::new();
    for path in paths {
        let mut current: Vec<Pt> = Vec::new();
        for w in path.points.windows(2) {
            let Some((start, end)) = segment_clip(w[0], w[1], width, height) else {
                if current.len() > 1 {
                    out.push(Path::open(std::mem::take(&mut current)));
                }
                current.clear();
                continue;
            };
            if !current.is_empty() && dist(*current.last().unwrap(), start) > 1e-8 {
                if current.len() > 1 {
                    out.push(Path::open(std::mem::take(&mut current)));
                }
                current.clear();
            }
            if current.is_empty() {
                current.push(start);
            }
            if dist(*current.last().unwrap(), end) > 1e-9 {
                current.push(end);
            }
        }
        if current.len() > 1 {
            out.push(Path::open(current));
        }
    }
    out
}

/// Python `max(paths, key=lambda p: p.length())`: the first longest.
pub fn longest(paths: &[Path]) -> &Path {
    let mut best = &paths[0];
    let mut best_len = best.length();
    for p in &paths[1..] {
        let l = p.length();
        if l > best_len {
            best = p;
            best_len = l;
        }
    }
    best
}

/// Python `min(seq)` / `max(seq)` over floats: the first extreme.
pub fn list_min(xs: impl IntoIterator<Item = f64>) -> f64 {
    let mut it = xs.into_iter();
    let mut m = it.next().expect("min() arg is an empty sequence");
    for x in it {
        if x < m {
            m = x;
        }
    }
    m
}

pub fn list_max(xs: impl IntoIterator<Item = f64>) -> f64 {
    let mut it = xs.into_iter();
    let mut m = it.next().expect("max() arg is an empty sequence");
    for x in it {
        if x > m {
            m = x;
        }
    }
    m
}

/// The encounters engine's `Passage` (a superset of the first engine's: the
/// run loop describes every passage with this one).
#[derive(Clone, Debug)]
pub struct Passage {
    pub id: i64,
    pub paths: Vec<Path>,
    pub construction: &'static str,
    pub action: &'static str,
    pub targets: Vec<i64>,
    pub ancestry: Vec<i64>,
    pub bbox: (f64, f64, f64, f64),
    pub centre: Pt,
    pub direction: Pt,
    pub length: f64,
    pub endpoints: Vec<Pt>,
    pub openness: f64,
    pub span: f64,
}

impl Passage {
    pub fn spine(&self) -> &Path {
        longest(&self.paths)
    }
}

pub fn describe(id: i64, paths: Vec<Path>, construction: &'static str, action: &'static str,
                targets: Vec<i64>, ancestry: Vec<i64>) -> Result<Passage, String> {
    if paths.is_empty() {
        // `xs, ys = zip(*points)` on nothing
        return Err("ValueError: not enough values to unpack (expected 2, got 0)".into());
    }
    let pts = || paths.iter().flat_map(|p| p.points.iter());
    let bbox = (list_min(pts().map(|p| p.0)), list_min(pts().map(|p| p.1)),
                list_max(pts().map(|p| p.0)), list_max(pts().map(|p| p.1)));
    let spine = longest(&paths);
    let sp = &spine.points;
    let mut direction = sub(sp[sp.len() - 1], sp[0]);
    if hypot(direction.0, direction.1) < 1e-8 {
        let mut best = (sp[0], sp.get(1).copied().ok_or("ValueError: max() arg is an empty sequence")?);
        let mut best_d = dist(best.0, best.1);
        for w in sp.windows(2).skip(1) {
            let d = dist(w[0], w[1]);
            if d > best_d {
                best = (w[0], w[1]);
                best_d = d;
            }
        }
        direction = sub(best.1, best.0);
    }
    let spine_len = spine.length();
    let openness = dist(sp[0], sp[sp.len() - 1]) / pyfloat::max(0.1, spine_len);
    let length = pyfloat::sum(paths.iter().map(|p| p.length()));
    let endpoints = paths.iter().flat_map(|p| [p.points[0], p.points[p.points.len() - 1]]).collect();
    Ok(Passage {
        id,
        construction,
        action,
        targets,
        ancestry,
        bbox,
        centre: ((bbox.0 + bbox.2) / 2.0, (bbox.1 + bbox.3) / 2.0),
        direction: unit(direction),
        length,
        endpoints,
        openness,
        span: hypot(bbox.2 - bbox.0, bbox.3 - bbox.1),
        paths,
    })
}

/// The opening of the encounters reading: two followed gestures, the second articulated.
pub fn opening(width: f64, height: f64, rng: &mut PyRandom) -> Result<Vec<Passage>, String> {
    use super::gestures::{articulated, opening_gesture, sampled};
    let mut out = Vec::new();
    for (i, scale) in [0.44, 0.23].into_iter().enumerate() {
        let cx = width * rng.uniform(0.28, 0.72);
        let cy = height * rng.uniform(0.3, 0.7);
        let angle = rng.uniform(-std::f64::consts::PI, std::f64::consts::PI);
        let length = pyfloat::min(width, height) * scale;
        let mut paths = opening_gesture((cx, cy), angle, length, rng, false);
        let construction = if i == 0 { "organic" } else { "articulated" };
        if construction == "articulated" {
            let first = paths.first().ok_or("IndexError: list index out of range")?;
            paths = articulated(&sampled(&first.points, 6), &[2]);
        }
        let mut clipped = clip_paths(&paths, width, height);
        clipped.truncate(1);
        out.push(describe(i as i64, clipped, construction, "opening", vec![], vec![])?);
    }
    Ok(out)
}

/// `echo(target, offset, scale)`: one affine for the whole passage.
pub fn echo(target: &Passage, offset: Pt, scale: f64) -> Vec<Path> {
    let c = target.centre;
    target.paths.iter().take(6)
        .map(|path| Path::open(resample(&path.points, 64).into_iter()
            .map(|p| add(add(c, mul(sub(p, c), scale)), offset)).collect()))
        .collect()
}

pub fn extend(target: &Passage, distance: f64, bend: f64) -> Vec<Path> {
    let path = target.spine();
    let n = path.points.len();
    let a = path.points[n - 1];
    let tangent = unit(sub(a, path.points[n - 2]));
    let across = normal(tangent);
    let b = add(a, mul(tangent, distance * 0.32));
    let c = add(add(a, mul(tangent, distance * 0.62)), mul(across, distance * bend));
    let d = add(add(a, mul(tangent, distance)), mul(across, distance * bend * 0.55));
    vec![Path::open(if target.construction == "angular" { vec![a, b, c, d] } else { cubic(a, b, c, d, 64) })]
}

/// `traverse(first, second, bend)`; `separation` is 0.5 here and 4.0 in the first engine.
pub fn traverse(first: &Passage, second: &Passage, bend: f64, separation: f64) -> Vec<Path> {
    let pairs: Vec<(Pt, Pt)> = first.endpoints.iter()
        .flat_map(|&a| second.endpoints.iter().map(move |&b| (a, b))).collect();
    let separated: Vec<(Pt, Pt)> = pairs.iter().copied().filter(|&(a, b)| dist(a, b) >= separation).collect();
    let pool = if separated.is_empty() { &pairs } else { &separated };
    let mut best = pool[0];
    let mut best_d = dist(best.0, best.1);
    for &ab in &pool[1..] {
        let d = dist(ab.0, ab.1);
        if d < best_d {
            best = ab;
            best_d = d;
        }
    }
    let (a, d) = best;
    let delta = sub(d, a);
    let across = normal(delta);
    let b = add(add(a, mul(delta, 0.27)), mul(across, bend));
    let c = add(add(a, mul(delta, 0.72)), mul(across, -bend * 0.5));
    vec![Path::open(if first.construction == "angular" { vec![a, b, c, d] } else { cubic(a, b, c, d, 64) })]
}

pub fn concentrate(target: &Passage, position: f64, width: f64, spacing: f64, side: i64) -> Vec<Path> {
    let pts = &target.spine().points;
    let lengths: Vec<f64> = pts.windows(2).map(|w| dist(w[0], w[1])).collect();
    let total = pyfloat::sum(lengths.iter().copied());
    let at = |f: f64| {
        let mut remaining = pyfloat::min(1.0, pyfloat::max(0.0, f)) * total;
        for (j, &length) in lengths.iter().enumerate() {
            if remaining <= length && length > 0.0 {
                return add(pts[j], mul(sub(pts[j + 1], pts[j]), remaining / length));
            }
            remaining -= length;
        }
        pts[pts.len() - 1]
    };
    let start = pyfloat::max(0.0, pyfloat::min(1.0 - width, position - width / 2.0));
    let interval: Vec<Pt> = (0..48).map(|i| at(start + width * i as f64 / 47.0)).collect();
    (1..5)
        .map(|k| {
            Path::open(interval.iter().enumerate().map(|(i, &p)| {
                let tangent = unit(sub(interval[(i + 1).min(47)], interval[i.saturating_sub(1)]));
                add(p, mul(normal(tangent), side as f64 * spacing * k as f64))
            }).collect())
        })
        .collect()
}

/// Both engines' `Commitment` (the first engine's lacks `context_ids` and
/// `response`, which read as `()` / `None` there, as `getattr` defaults do).
#[derive(Clone, Debug)]
pub struct Commitment {
    pub action: &'static str,
    pub target_ids: Vec<i64>,
    pub remaining: i64,
    pub side: i64,
    pub iteration: i64,
    pub context_ids: Vec<i64>,
    pub response: Option<&'static str>,
}

impl Commitment {
    pub fn new(action: &'static str, target_ids: Vec<i64>, remaining: i64, side: i64) -> Self {
        Commitment { action, target_ids, remaining, side, iteration: 0, context_ids: vec![], response: None }
    }
}

pub fn by_id(memory: &[Passage], id: i64) -> &Passage {
    memory.iter().find(|p| p.id == id).expect("a target passage exists")
}

/// `memory[-n:]`
pub fn tail(memory: &[Passage], n: usize) -> &[Passage] {
    &memory[memory.len().saturating_sub(n)..]
}

const ACTIONS: [&str; 5] = ["extend", "echo", "traverse", "surround", "concentrate"];

fn action_for(target: &Passage, memory: &[Passage], rng: &mut PyRandom, previous: Option<&str>) -> &'static str {
    let (openness, span) = (target.openness, target.span);
    let mut weights = [1.0 + openness * 2.0, 1.5, 1.5, 1.0 + (1.0 - openness) * 2.0, if span > 25.0 { 0.5 } else { 0.1 }];
    let recent = tail(memory, 6);
    for (i, action) in ACTIONS.iter().enumerate() {
        if Some(*action) == previous {
            weights[i] *= 0.06;
        }
        let replies = recent.iter().filter(|p| p.action == *action && p.targets.contains(&target.id)).count();
        weights[i] /= (1 + replies * 3) as f64;
    }
    ACTIONS[rng.choices_weighted_index(&weights)]
}

fn assign_pair(c: &mut Commitment, memory: &[Passage]) {
    let target = by_id(memory, c.target_ids[0]);
    c.target_ids = vec![target.id];
    if c.action == "traverse" {
        let candidates: Vec<&Passage> = tail(memory, 12).iter().filter(|p| p.id != target.id).collect();
        if candidates.is_empty() {
            c.action = "extend";
        } else {
            c.target_ids.push(farthest(&candidates, target).id);
        }
    }
}

/// `max(candidates, key=lambda p: math.dist(p.centre, target.centre))`
pub fn farthest<'a>(candidates: &[&'a Passage], target: &Passage) -> &'a Passage {
    let mut best = candidates[0];
    let mut best_d = dist(best.centre, target.centre);
    for &p in &candidates[1..] {
        let d = dist(p.centre, target.centre);
        if d > best_d {
            best = p;
            best_d = d;
        }
    }
    best
}

/// `pool = memory[-12:]`, or the last four plus eight sampled from the rest (indices into memory).
pub fn pool(memory: &[Passage], rng: &mut PyRandom) -> Vec<usize> {
    let n = memory.len();
    if n > 12 {
        let mut v: Vec<usize> = (n - 4..n).collect();
        v.extend(rng.sample_indices(n - 4, 8));
        v
    } else {
        (n.saturating_sub(12)..n).collect()
    }
}

pub fn choose(memory: &[Passage], recurrence: f64, persistence: f64, rng: &mut PyRandom) -> Commitment {
    let pool = pool(memory, rng);
    let last = memory.len() - 1;
    let mut target = last;
    if rng.random() < recurrence {
        let mut older: Vec<usize> = pool.iter().copied().filter(|&i| memory[i].id != memory[last].id).collect();
        if older.is_empty() {
            older = pool.clone();
        }
        let recent = tail(memory, 8);
        let weights: Vec<f64> = older.iter()
            .map(|&i| 1.0 / (1 + recent.iter().filter(|q| q.targets.contains(&memory[i].id)).count()) as f64)
            .collect();
        target = older[rng.choices_weighted_index(&weights)];
    }
    let action = action_for(&memory[target], memory, rng, None);
    let remaining = 2 + pyfloat::int(persistence * 3.0 + 0.5);
    let side = [-1, 1][rng.choice_index(2)];
    let mut c = Commitment::new(action, vec![memory[target].id], remaining, side);
    assign_pair(&mut c, memory);
    c
}

pub fn reconsider(c: &mut Commitment, memory: &[Passage], rng: &mut PyRandom) {
    let target = by_id(memory, c.target_ids[0]);
    c.action = action_for(target, memory, rng, Some(c.action));
    assign_pair(c, memory);
}

/// The encounters engine's `make_action`; `boundary` = `Some(mode)` for
/// `experiment.contain(paths, w, h, mode)`, `None` for `clip_paths`.
pub fn make_action(c: &mut Commitment, memory: &[Passage], reach: f64, width: f64, height: f64,
                   rng: &mut PyRandom, consider_context: bool, boundary: Option<&str>)
                   -> (Vec<Path>, &'static str) {
    let target = by_id(memory, c.target_ids[0]);
    let action = c.action;
    c.context_ids = vec![];
    c.response = None;
    // Context decisions use a copy of the stream (`setstate(rng.getstate())`).
    let mut context_rng = rng.clone();
    let mut paths = match action {
        "echo" => transfer(target, reach, c.side, rng),
        "extend" => depart(target, pyfloat::min(width, height) * (0.16 + 0.4 * reach), c.side, rng),
        "traverse" => bridge(target, by_id(memory, c.target_ids[1]), reach, c.side, rng),
        "concentrate" => {
            let contacts = if consider_context { encounters(&target.spine().points, memory, &[target.id]) } else { vec![] };
            if !contacts.is_empty() && context_rng.random() < 0.8 {
                let contact = &contacts[context_rng.choice_index(contacts.len())];
                let p = insist(target, rng, Some(contact.fraction));
                c.context_ids = vec![contact.other_id];
                c.response = Some("accent encounter");
                p
            } else {
                insist(target, rng, None)
            }
        }
        _ => surround(target, reach, c.side, rng),
    };
    if consider_context && (action == "surround" || action == "traverse") && context_rng.random() < 0.65 {
        let contacts = encounters(&paths[0].points, memory, &[]);
        if !contacts.is_empty() {
            let contact = contacts[context_rng.choice_index(contacts.len())];
            let gap = context_rng.uniform(2.2, 4.5);
            let mut v = yield_at(&paths[0], &contact, gap);
            v.extend(paths.drain(..).skip(1));
            paths = v;
            c.context_ids = vec![contact.other_id];
            c.response = Some("yield at crossing");
        }
    }
    let mut clipped = match boundary {
        Some(mode) => experiment::contain(&paths, width, height, mode),
        None => clip_paths(&paths, width, height),
    };
    clipped.truncate(6);
    let per_path = MAX_MACHINE_POINTS / clipped.len().max(1);
    (clipped.iter().map(|p| Path::open(resample(&p.points, per_path))).collect(), target.construction)
}
