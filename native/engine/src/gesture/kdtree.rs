//! scipy's `cKDTree` (scipy 1.18.1, the defaults: `leafsize=16`, `balanced_tree=True`,
//! `compact_nodes=True`) as far as its ORDER matters: the build's index permutation (`tree.indices`)
//! and `query_ball_point` for one point.
//!
//! The build, measured against `tree.indices` (1,000 of 1,000 random clouds identical, heavy ties,
//! duplicates and constant columns included; `parity/gesture.py --kdtree`):
//! - a node of more than 16 points recomputes its bounding box (compact) and splits on the first
//!   dimension of largest spread (strict `>`); a box of zero spread is a leaf;
//! - the median: libc++'s `std::nth_element` at `(end - start) / 2` with a plain `<` on the split
//!   coordinate (no index tie-break), then scipy's own partition `< split` (Hoare, swapping);
//! - when no point is below the split (ties at the median), the split is nudged to
//!   `nextafter(split, +inf)` and the partition repeated; if that still leaves one side empty, the
//!   sliding-midpoint rule moves the extreme point across.
//!
//! `query_ball_point(x, r)` for a single point is not sorted: its traversal is in order (lesser
//! child, then greater; a leaf's points in index order), so its result is `tree.indices` filtered to
//! the points within r. The squared distance is scipy's FMA-contracted `fma(dy, dy, dx * dx)`
//! (PORTING rule 35), compared with `r * r`.

use crate::geom::Pt;

pub struct KdOrder {
    pub pts: Vec<Pt>,
    /// `tree.indices`
    pub idx: Vec<usize>,
}

fn coord(p: Pt, d: usize) -> f64 {
    if d == 0 { p.0 } else { p.1 }
}

/// libc++'s `std::__nth_element` with `less`.
fn nth_element(a: &mut [usize], nth: usize, less: &dyn Fn(usize, usize) -> bool) {
    let sort3 = |a: &mut [usize], x: usize, y: usize, z: usize| -> u32 {
        if !less(a[y], a[x]) {
            if !less(a[z], a[y]) {
                return 0;
            }
            a.swap(y, z);
            if less(a[y], a[x]) {
                a.swap(x, y);
                return 2;
            }
            return 1;
        }
        if less(a[z], a[y]) {
            a.swap(x, z);
            return 1;
        }
        a.swap(x, y);
        if less(a[z], a[y]) {
            a.swap(y, z);
            return 2;
        }
        1
    };
    let selection_sort = |a: &mut [usize], f: usize, l: usize| {
        let mut i = f;
        while i + 1 < l {
            let mut j = i;
            for k in i + 1..l {
                if less(a[k], a[j]) {
                    j = k;
                }
            }
            if j != i {
                a.swap(i, j);
            }
            i += 1;
        }
    };
    let (mut first, mut last) = (0usize, a.len());
    let limit = 7;
    loop {
        if nth == last {
            return;
        }
        let len = last - first;
        if len <= 1 {
            return;
        }
        if len == 2 {
            if less(a[last - 1], a[first]) {
                a.swap(first, last - 1);
            }
            return;
        }
        if len == 3 {
            sort3(a, first, first + 1, last - 1);
            return;
        }
        if len <= limit {
            selection_sort(a, first, last);
            return;
        }
        let mut m = first + len / 2;
        let lm1 = last - 1;
        let mut n_swaps = sort3(a, first, m, lm1);
        let mut i = first;
        let mut j = lm1;
        let mut restart = false;
        if !less(a[i], a[m]) {
            loop {
                j -= 1;
                if i == j {
                    i += 1;
                    j = last - 1;
                    if !less(a[first], a[j]) {
                        loop {
                            if i == j {
                                return;
                            }
                            if less(a[first], a[i]) {
                                a.swap(i, j);
                                n_swaps += 1;
                                i += 1;
                                break;
                            }
                            i += 1;
                        }
                    }
                    if i == j {
                        return;
                    }
                    loop {
                        while !less(a[first], a[i]) {
                            i += 1;
                        }
                        j -= 1;
                        while less(a[first], a[j]) {
                            j -= 1;
                        }
                        if i >= j {
                            break;
                        }
                        a.swap(i, j);
                        n_swaps += 1;
                        i += 1;
                    }
                    if nth < i {
                        return;
                    }
                    first = i;
                    restart = true;
                    break;
                }
                if less(a[j], a[m]) {
                    a.swap(i, j);
                    n_swaps += 1;
                    break;
                }
            }
        }
        if restart {
            continue;
        }
        i += 1;
        if i < j {
            loop {
                while less(a[i], a[m]) {
                    i += 1;
                }
                j -= 1;
                while !less(a[j], a[m]) {
                    j -= 1;
                }
                if i >= j {
                    break;
                }
                a.swap(i, j);
                n_swaps += 1;
                if m == i {
                    m = j;
                }
                i += 1;
            }
        }
        if i != m && less(a[m], a[i]) {
            a.swap(i, m);
            n_swaps += 1;
        }
        if nth == i {
            return;
        }
        if n_swaps == 0 {
            let sorted = if nth < i {
                let (mut jj, mut mm) = (first, first);
                loop {
                    jj += 1;
                    if jj == i {
                        break true;
                    }
                    if less(a[jj], a[mm]) {
                        break false;
                    }
                    mm = jj;
                }
            } else {
                let (mut jj, mut mm) = (i, i);
                loop {
                    jj += 1;
                    if jj == last {
                        break true;
                    }
                    if less(a[jj], a[mm]) {
                        break false;
                    }
                    mm = jj;
                }
            };
            if sorted {
                return;
            }
        }
        if nth < i {
            last = i;
        } else {
            first = i + 1;
        }
    }
}

impl KdOrder {
    pub fn new(pts: Vec<Pt>) -> KdOrder {
        let mut idx: Vec<usize> = (0..pts.len()).collect();
        let mut stack = vec![(0usize, pts.len())];
        while let Some((s, e)) = stack.pop() {
            if e - s <= 16 {
                continue;
            }
            let (mut mx, mut mn) = ([f64::NEG_INFINITY; 2], [f64::INFINITY; 2]);
            for (k, &i) in idx[s..e].iter().enumerate() {
                let p = pts[i];
                for (d, v) in [p.0, p.1].into_iter().enumerate() {
                    if k == 0 {
                        mx[d] = v;
                        mn[d] = v;
                    } else {
                        mx[d] = if mx[d] > v { mx[d] } else { v };
                        mn[d] = if mn[d] < v { mn[d] } else { v };
                    }
                }
            }
            let (mut d, mut size) = (0usize, 0.0);
            for k in 0..2 {
                if mx[k] - mn[k] > size {
                    d = k;
                    size = mx[k] - mn[k];
                }
            }
            if mx[d] == mn[d] {
                continue;
            }
            let c = |i: usize| coord(pts[i], d);
            let half = (e - s) / 2;
            nth_element(&mut idx[s..e], half, &|x, y| c(x) < c(y));
            let mut split = c(idx[s + half]);
            let partition = |idx: &mut [usize], split: f64| -> usize {
                let (mut p, mut q) = (s as i64, e as i64 - 1);
                while p <= q {
                    if c(idx[p as usize]) < split {
                        p += 1;
                    } else if c(idx[q as usize]) >= split {
                        q -= 1;
                    } else {
                        idx.swap(p as usize, q as usize);
                        p += 1;
                        q -= 1;
                    }
                }
                p as usize
            };
            let mut p = partition(&mut idx, split);
            if p == s {
                split = split.next_up();
                p = partition(&mut idx, split);
            }
            if p == s {
                let mut j = s;
                let mut v = c(idx[j]);
                for i in s + 1..e {
                    if c(idx[i]) < v {
                        j = i;
                        v = c(idx[j]);
                    }
                }
                idx.swap(s, j);
                p = s + 1;
            } else if p == e {
                let mut j = e - 1;
                let mut v = c(idx[j]);
                for i in s..e - 1 {
                    if c(idx[i]) > v {
                        j = i;
                        v = c(idx[j]);
                    }
                }
                idx.swap(e - 1, j);
                p = e - 1;
            }
            // recursion order does not change the permutation (the ranges are disjoint)
            stack.push((p, e));
            stack.push((s, p));
        }
        KdOrder { pts, idx }
    }

    /// `query_ball_point(x, r)` for one point: the hits in the tree's order.
    pub fn ball(&self, x: Pt, r: f64) -> Vec<usize> {
        let rr = r * r;
        self.idx.iter().copied().filter(|&i| {
            let (dx, dy) = (self.pts[i].0 - x.0, self.pts[i].1 - x.1);
            dy.mul_add(dy, dx * dx) <= rr
        }).collect()
    }
}
