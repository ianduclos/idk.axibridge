//! `_fm_threading.thread_boundary`: join per-level contour groups into long
//! serpentine strokes by walking along the frame between one level's exit and
//! the nearest unused fragment's start. Same algorithm and the same choices
//! (strict `<` on distance, fragments in pool order, forward end before the
//! reversed one, clockwise before counter-clockwise); only the walk distance is
//! computed before its corner points, which are built for the winner alone.

use crate::geom::Pt;

fn snap(v: f64, hi: f64, tol: f64) -> f64 {
    if v.abs() <= tol {
        0.0
    } else if (v - hi).abs() <= tol {
        hi
    } else {
        v
    }
}

struct Frag {
    points: Vec<Pt>,
    start_on: bool,
    end_on: bool,
    used: bool,
    /// perimeter coordinates of the two ends (None off the frame)
    pc: [Option<f64>; 2],
}

/// Python float `%` with a positive divisor.
fn pymod(a: f64, m: f64) -> f64 {
    let r = a % m;
    if r < 0.0 { r + m } else { r }
}

pub fn thread_boundary(levels: Vec<Vec<Vec<Pt>>>, w: usize, h: usize, max_join: f64, tol: f64,
                       prefer_axis: Option<char>) -> Vec<Vec<Pt>> {
    let frame_w = w as f64 - 1.0;
    let frame_h = h as f64 - 1.0;
    if frame_w <= 0.0 || frame_h <= 0.0 {
        return levels.into_iter().flatten().collect();
    }
    let perim_len = 2.0 * frame_w + 2.0 * frame_h;
    let corners: [Pt; 4] = [(0.0, 0.0), (frame_w, 0.0), (frame_w, frame_h), (0.0, frame_h)];
    let corner_coords = [0.0, frame_w, frame_w + frame_h, 2.0 * frame_w + frame_h];
    let snap_pt = |(x, y): Pt| (snap(x, frame_w, tol), snap(y, frame_h, tol));
    let on_frame = |(x, y): Pt| x == 0.0 || x == frame_w || y == 0.0 || y == frame_h;
    let perim_coord = |(x, y): Pt| -> Option<f64> {
        if y == 0.0 && x < frame_w {
            Some(x)
        } else if x == frame_w && y < frame_h {
            Some(frame_w + y)
        } else if y == frame_h && x > 0.0 {
            Some(frame_w + frame_h + (frame_w - x))
        } else if x == 0.0 {
            Some(2.0 * frame_w + frame_h + (frame_h - y))
        } else {
            None
        }
    };
    let dist = |a: f64, b: f64, forward: bool| if forward { pymod(b - a, perim_len) } else { pymod(a - b, perim_len) };
    let walk_pts = |a: f64, b_pt: Pt, b: f64, forward: bool| -> Vec<Pt> {
        let total = dist(a, b, forward);
        let mut hits: Vec<(f64, Pt)> = Vec::new();
        for (cp, &cc) in corners.iter().zip(&corner_coords) {
            let rel = if forward { pymod(cc - a, perim_len) } else { pymod(a - cc, perim_len) };
            if 1e-9 < rel && rel < total - 1e-9 {
                hits.push((rel, *cp));
            }
        }
        hits.sort_by(|x, y| x.0.total_cmp(&y.0));
        let mut pts: Vec<Pt> = hits.into_iter().map(|(_, p)| p).collect();
        pts.push(b_pt);
        pts
    };

    let mut output: Vec<Vec<Pt>> = Vec::new();
    let mut pool: Vec<Frag> = Vec::new();
    for line in levels.into_iter().flatten() {
        if line.len() < 2 {
            continue;
        }
        let closed = line.len() >= 3 && line[0] == line[line.len() - 1];
        if closed {
            output.push(line);
            continue;
        }
        let mut pts = line;
        let last = pts.len() - 1;
        pts[0] = snap_pt(pts[0]);
        pts[last] = snap_pt(pts[last]);
        let start_on = on_frame(pts[0]);
        let end_on = on_frame(pts[last]);
        if !start_on && !end_on {
            output.push(pts);
            continue;
        }
        let pc = [
            if start_on { perim_coord(pts[0]) } else { None },
            if end_on { perim_coord(pts[last]) } else { None },
        ];
        pool.push(Frag { points: pts, start_on, end_on, used: false, pc });
    }
    if pool.is_empty() {
        return output;
    }

    let mut next_unused = 0usize;
    let mut current: Option<Vec<Pt>> = None;
    let mut current_end: Option<Pt> = None;
    loop {
        let Some(cur) = current.as_mut() else {
            // start_trail
            while next_unused < pool.len() && pool[next_unused].used {
                next_unused += 1;
            }
            if next_unused >= pool.len() {
                break;
            }
            let frag = &mut pool[next_unused];
            frag.used = true;
            let mut pts = frag.points.clone();
            let mut end_on = frag.end_on;
            let (a, b) = (pts[0], pts[pts.len() - 1]);
            let flip = match prefer_axis {
                Some('x') => a.0 > b.0,
                Some('y') => a.1 > b.1,
                _ => false,
            };
            if flip {
                pts.reverse();
                end_on = frag.start_on;
            }
            if end_on {
                current_end = Some(pts[pts.len() - 1]);
                current = Some(pts);
            } else {
                output.push(pts);
            }
            continue;
        };
        let end_pt = current_end.unwrap();
        let Some(a) = perim_coord(end_pt) else {
            output.push(current.take().unwrap());
            continue;
        };
        // best_continuation
        let mut best: Option<(f64, usize, bool, bool)> = None;
        for (i, frag) in pool.iter().enumerate().skip(next_unused) {
            if frag.used {
                continue;
            }
            for (reversed, valid) in [(false, frag.start_on), (true, frag.end_on)] {
                if !valid {
                    continue;
                }
                let Some(b) = frag.pc[reversed as usize] else { continue };
                for forward in [true, false] {
                    let d = dist(a, b, forward);
                    if d <= max_join && best.is_none_or(|bb| d < bb.0) {
                        best = Some((d, i, reversed, forward));
                    }
                }
            }
        }
        let Some((_, i, reversed, forward)) = best else {
            output.push(current.take().unwrap());
            continue;
        };
        let frag = &mut pool[i];
        frag.used = true;
        let mut frag_pts = frag.points.clone();
        if reversed {
            frag_pts.reverse();
        }
        let b = frag.pc[reversed as usize].unwrap();
        let far_on = if reversed { frag.start_on } else { frag.end_on };
        let wp = walk_pts(a, frag_pts[0], b, forward);
        for pt in wp.into_iter().chain(frag_pts.iter().copied()) {
            if cur.last() == Some(&pt) {
                continue;
            }
            cur.push(pt);
        }
        if far_on {
            current_end = Some(frag_pts[frag_pts.len() - 1]);
        } else {
            output.push(current.take().unwrap());
        }
    }
    if let Some(cur) = current {
        if !cur.is_empty() {
            output.push(cur);
        }
    }
    output
}
