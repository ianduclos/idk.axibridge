//! `axibridge/marching.py`: marching squares on a padded lattice.
//!
//! The Python keys edges by `("h"|"v", i, j)` tuples in dicts. Only one dict's
//! order reaches the output: `seg`, whose keys are walked in insertion order to
//! start loops. Here edges are dense indices, `seg` keeps that insertion order
//! in a list, and each edge's neighbour list keeps its append order (an edge
//! is shared by at most two cells, each linking it once, so two slots).

use crate::geom::Pt;

const NONE: u32 = u32::MAX;

pub fn trace_contours(field: &[Vec<f64>], t: f64, cell: f64) -> Vec<Vec<Pt>> {
    let ny = field.len();
    let nx = field[0].len();
    // edge ids: h(i, j) = j * nx + i ; v(i, j) = nx * ny + j * nx + i
    let n_edges = 2 * nx * ny;
    let hk = |i: usize, j: usize| (j * nx + i) as u32;
    let vk = |i: usize, j: usize| (nx * ny + j * nx + i) as u32;
    let mut pts: Vec<Pt> = vec![(0.0, 0.0); n_edges];
    let mut has_pt = vec![false; n_edges];
    let mut nbr: Vec<[u32; 2]> = vec![[NONE, NONE]; n_edges];
    let mut order: Vec<u32> = Vec::new();

    let cross = |a: (usize, usize), b: (usize, usize), fa: f64, fb: f64| -> Pt {
        let frac = if fb == fa { 0.5 } else { (t - fa) / (fb - fa) };
        let (a0, a1) = (a.0 as f64, a.1 as f64);
        let (d0, d1) = ((b.0 as i64 - a.0 as i64) as f64, (b.1 as i64 - a.1 as i64) as f64);
        ((a0 + d0 * frac) * cell, (a1 + d1 * frac) * cell)
    };
    let link1 = |e: u32, other: u32, nbr: &mut Vec<[u32; 2]>, order: &mut Vec<u32>| {
        let s = &mut nbr[e as usize];
        if s[0] == NONE {
            order.push(e);
            s[0] = other;
        } else {
            debug_assert_eq!(s[1], NONE);
            s[1] = other;
        }
    };
    let link = |e1: u32, e2: u32, nbr: &mut Vec<[u32; 2]>, order: &mut Vec<u32>| {
        link1(e1, e2, nbr, order);
        link1(e2, e1, nbr, order);
    };

    for j in 0..ny - 1 {
        let (row0, row1) = (&field[j], &field[j + 1]);
        for i in 0..nx - 1 {
            let (tl, tr, br, bl) = (row0[i], row0[i + 1], row1[i + 1], row1[i]);
            let case = (tl < t) as u8 | ((tr < t) as u8) << 1 | ((br < t) as u8) << 2 | ((bl < t) as u8) << 3;
            if case == 0 || case == 15 {
                continue;
            }
            let (top, right, bottom, left) = (hk(i, j), vk(i + 1, j), hk(i, j + 1), vk(i, j));
            if !has_pt[top as usize] && matches!(case, 1 | 2 | 5 | 6 | 9 | 10 | 13 | 14) {
                pts[top as usize] = cross((i, j), (i + 1, j), tl, tr);
                has_pt[top as usize] = true;
            }
            if !has_pt[right as usize] && matches!(case, 2 | 3 | 4 | 5 | 10 | 11 | 12 | 13) {
                pts[right as usize] = cross((i + 1, j), (i + 1, j + 1), tr, br);
                has_pt[right as usize] = true;
            }
            if !has_pt[bottom as usize] && matches!(case, 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11) {
                pts[bottom as usize] = cross((i, j + 1), (i + 1, j + 1), bl, br);
                has_pt[bottom as usize] = true;
            }
            if !has_pt[left as usize] && matches!(case, 1 | 3 | 5 | 7 | 8 | 10 | 12 | 14) {
                pts[left as usize] = cross((i, j), (i, j + 1), tl, bl);
                has_pt[left as usize] = true;
            }
            if case == 5 || case == 10 {
                let centre_dark = (tl + tr + br + bl) / 4.0 < t;
                if (case == 5) == centre_dark {
                    link(top, right, &mut nbr, &mut order);
                    link(bottom, left, &mut nbr, &mut order);
                } else {
                    link(top, left, &mut nbr, &mut order);
                    link(bottom, right, &mut nbr, &mut order);
                }
            } else {
                let (a, b) = match case {
                    1 => (left, top),
                    2 => (top, right),
                    3 => (left, right),
                    4 => (right, bottom),
                    6 => (top, bottom),
                    7 => (left, bottom),
                    8 => (bottom, left),
                    9 => (bottom, top),
                    11 => (bottom, right),
                    12 => (right, left),
                    13 => (right, top),
                    _ => (top, left), // 14
                };
                link(a, b, &mut nbr, &mut order);
            }
        }
    }

    let mut loops = Vec::new();
    let mut used = vec![false; n_edges];
    for &start in &order {
        if used[start as usize] {
            continue;
        }
        let mut keys = vec![start];
        used[start as usize] = true;
        let (mut prev, mut cur) = (NONE, start);
        loop {
            let nxt = nbr[cur as usize].iter().copied().find(|&k| k != NONE && k != prev && !used[k as usize]);
            let Some(nxt) = nxt else { break };
            keys.push(nxt);
            used[nxt as usize] = true;
            prev = cur;
            cur = nxt;
        }
        let last = *keys.last().unwrap();
        if keys.len() >= 3 && nbr[last as usize].contains(&keys[0]) {
            let mut lp: Vec<Pt> = keys.iter().map(|&k| pts[k as usize]).collect();
            lp.push(lp[0]);
            loops.push(lp);
        }
    }
    loops
}

/// `shoelace(loop)`: `abs(sum(...)) / 2` with CPython's compensated `sum`.
pub fn shoelace(lp: &[Pt]) -> f64 {
    crate::pyfloat::sum(lp.windows(2).map(|w| w[0].0 * w[1].1 - w[1].0 * w[0].1)).abs() / 2.0
}
