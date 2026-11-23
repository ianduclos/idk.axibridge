//! `sources/_second_reading_encounters.py`: bounded local encounters, through
//! GEOS as shapely calls it (`intersection`, `project`, `distance`), and
//! `shapely.ops.substring` (pure Python in shapely, ported as written).

use crate::geom::poly::{Geom, GeomLike, GeomOps, MULTIPOINT, POINT};
use crate::geom::{Path, Pt};
use crate::pyfloat;

use super::core::{tail, Passage};

#[derive(Clone, Copy, Debug)]
pub struct Encounter {
    pub other_id: i64,
    pub point: Pt,
    pub fraction: f64,
}

/// Inspect at most twelve passages; keep at most eight contacts.
pub fn encounters(points: &[Pt], memory: &[Passage], excluded: &[i64]) -> Vec<Encounter> {
    // `LineString(points)` raises below two points; never reached (every path has two).
    let Ok(line) = Geom::line_string(points) else { return vec![] };
    let line_len = line.length();
    if line_len < 1.0 {
        return vec![];
    }
    let (a, b, c, d) = line.bounds();
    let mut out: Vec<Encounter> = Vec::new();
    for passage in tail(memory, 12).iter().rev() {
        if excluded.contains(&passage.id) {
            continue;
        }
        let (x, y, z, w) = passage.bbox;
        if c < x || z < a || d < y || w < b {
            continue;
        }
        let Ok(other) = Geom::line_string(&passage.spine().points) else { continue };
        let Ok(contact) = line.intersection(&other) else { continue };
        let candidates: Vec<Geom> = match contact.type_id() {
            POINT => vec![contact.to_owned_geom()],
            MULTIPOINT => contact.parts().iter().map(|g| g.to_owned_geom()).collect(),
            _ => vec![],
        };
        let other_len = other.length();
        for point in candidates {
            let at = line.project(&point).unwrap_or(f64::NAN);
            let there = other.project(&point).unwrap_or(f64::NAN);
            if !(0.6 < at && at < line_len - 0.6 && 0.6 < there && there < other_len - 0.6) {
                continue;
            }
            if out.iter().any(|e| point.distance(&Geom::point(e.point.0, e.point.1)).map_or(false, |dd| dd < 1.2)) {
                continue;
            }
            let pc = point.coords()[0];
            out.push(Encounter { other_id: passage.id, point: pc, fraction: at / line_len });
            if out.len() == 8 {
                return out;
            }
        }
    }
    out
}

/// `shapely.ops.substring(line, start, end)` for `0 <= start < end <= length`
/// (the only calls `yield_at` makes), as shapely 2.1 writes it.
fn substring(line: &Geom, coords: &[Pt], start: f64, end: f64) -> Result<Vec<Pt>, String> {
    let length = line.length();
    if start == end {
        return Ok(line.interpolate(start)?.coords());
    }
    if start >= length && end >= length {
        return Ok(line.interpolate(length)?.coords());
    }
    let start_point = line.interpolate(start)?.coords();
    let end_point = line.interpolate(end)?.coords();
    let start = pyfloat::max(start, 0.0);
    let mut out = vec![start_point[0]];
    let mut current = 0.0f64;
    for w in coords.windows(2) {
        let (p1, p2) = (w[0], w[1]);
        if start < current && current < end {
            out.push(p1);
        } else if current >= end {
            break;
        }
        current += pyfloat::pow(pyfloat::pow(p2.0 - p1.0, 2.0) + pyfloat::pow(p2.1 - p1.1, 2.0), 0.5);
    }
    out.push(end_point[0]);
    Ok(out)
}

/// Lift the new line around one encounter. The old line is never rewritten.
pub fn yield_at(path: &Path, contact: &Encounter, gap: f64) -> Vec<Path> {
    let Ok(line) = Geom::line_string(&path.points) else { return vec![] };
    let length = line.length();
    let at = length * contact.fraction;
    let mut out = Vec::new();
    // `max(0, at - gap/2)` keeps the int 0 when not exceeded; as a float it is the same 0.0.
    for (start, stop) in [(0.0, pyfloat::max(0.0, at - gap / 2.0)), (pyfloat::min(length, at + gap / 2.0), length)] {
        if stop - start > 0.1 {
            if let Ok(part) = substring(&line, &path.points, start, stop) {
                out.push(Path::open(part));
            }
        }
    }
    out
}
