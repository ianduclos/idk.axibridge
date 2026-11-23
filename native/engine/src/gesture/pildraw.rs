//! Pillow 12.3.0's `ImageDraw` on an 8-bit `L` image, ported from `src/libImaging/Draw.c` and
//! `ImageDraw.py`: wide lines (`ImagingDrawWideLine` through `polygon_generic`), Bresenham lines,
//! filled ellipses (`ellipseNew`'s quarter iterator) and filled pie slices (`pieNew`'s clip tree),
//! plus `ImageDraw.line(..., joint="curve")`. The kit's pen-lift coverage mask is drawn with these
//! (`_research/penrender._coverage_mask`), and a connector is allowed only where every sampled
//! pixel is ink, so the mask has to be Pillow's pixel for pixel.
//!
//! Coordinates cross into C as `(int)` of a double (truncation); angles as `float`. Float
//! arithmetic follows the C types (`float` where Draw.c declares float). Measured against the
//! installed wheel: see `parity/gesture.py --pildraw`.

use crate::geom::Pt;

pub struct Canvas {
    pub w: i32,
    pub h: i32,
    pub px: Vec<u8>,
}

#[derive(Clone, Copy)]
struct Edge {
    x0: i32,
    y0: i32,
    xmin: i32,
    ymin: i32,
    xmax: i32,
    ymax: i32,
    dx: f32,
}

fn add_edge(x0: i32, y0: i32, x1: i32, y1: i32) -> Edge {
    let (xmin, xmax) = if x0 <= x1 { (x0, x1) } else { (x1, x0) };
    let (ymin, ymax) = if y0 <= y1 { (y0, y1) } else { (y1, y0) };
    let dx = if y0 == y1 { 0.0 } else { (x1 - x0) as f32 / (y1 - y0) as f32 };
    Edge { x0, y0, xmin, ymin, xmax, ymax, dx }
}

/// `ROUND_UP` of a float: `floor(f + 0.5F)` with the sum in float.
fn round_up_f(f: f32) -> i32 {
    if f >= 0.0 { (f + 0.5f32).floor() as i32 } else { -((f.abs() + 0.5f32).floor() as i32) }
}

/// `ROUND_DOWN` of a float.
fn round_down_f(f: f32) -> i32 {
    if f >= 0.0 { (f - 0.5f32).ceil() as i32 } else { -((f.abs() - 0.5f32).ceil() as i32) }
}

/// `ROUND_UP` / `ROUND_DOWN` of a double (`0.5F` promoted).
fn round_up_d(f: f64) -> i32 {
    if f >= 0.0 { (f + 0.5).floor() as i32 } else { -((f.abs() + 0.5).floor() as i32) }
}

fn round_down_d(f: f64) -> i32 {
    if f >= 0.0 { (f - 0.5).ceil() as i32 } else { -((f.abs() - 0.5).ceil() as i32) }
}

/// The scanline x of an edge: `(y - e->y0) * e->dx + e->x0` in float. The wheel's clang may
/// contract it into an `fmaf`; [`FUSED_EDGE_X`] records which form matched.
#[inline]
fn edge_x(e: &Edge, y: i32) -> f32 {
    let t = (y - e.y0) as f32;
    if FUSED_EDGE_X.load(std::sync::atomic::Ordering::Relaxed) { t.mul_add(e.dx, e.x0 as f32) } else { t * e.dx + e.x0 as f32 }
}

/// Which form of the edge x the wheel computes (measured; settable for the measurement).
pub static FUSED_EDGE_X: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(true);

/// C's `roundf` (half away from zero).
fn roundf(x: f32) -> f32 {
    x.round()
}

impl Canvas {
    pub fn new(w: i32, h: i32) -> Canvas {
        Canvas { w, h, px: vec![0; (w.max(0) as usize) * (h.max(0) as usize)] }
    }

    fn point(&mut self, x: i32, y: i32, ink: u8) {
        if x >= 0 && x < self.w && y >= 0 && y < self.h {
            self.px[(y * self.w + x) as usize] = ink;
        }
    }

    fn hline(&mut self, mut x0: i32, y0: i32, mut x1: i32, ink: u8) {
        if y0 >= 0 && y0 < self.h {
            if x0 < 0 {
                x0 = 0;
            } else if x0 >= self.w {
                return;
            }
            if x1 < 0 {
                return;
            } else if x1 >= self.w {
                x1 = self.w - 1;
            }
            if x0 <= x1 {
                let row = (y0 * self.w) as usize;
                self.px[row + x0 as usize..=row + x1 as usize].fill(ink);
            }
        }
    }

    /// `line8`: Bresenham, the last point not drawn.
    fn line8(&mut self, mut x0: i32, mut y0: i32, x1: i32, y1: i32, ink: u8) {
        let (mut dx, xs) = if x1 - x0 < 0 { (x0 - x1, -1) } else { (x1 - x0, 1) };
        let (mut dy, ys) = if y1 - y0 < 0 { (y0 - y1, -1) } else { (y1 - y0, 1) };
        if dx == 0 {
            for _ in 0..dy {
                self.point(x0, y0, ink);
                y0 += ys;
            }
        } else if dy == 0 {
            for _ in 0..dx {
                self.point(x0, y0, ink);
                x0 += xs;
            }
        } else if dx > dy {
            let n = dx;
            dy += dy;
            let mut e = dy - dx;
            dx += dx;
            for _ in 0..n {
                self.point(x0, y0, ink);
                if e >= 0 {
                    y0 += ys;
                    e -= dx;
                }
                e += dy;
                x0 += xs;
            }
        } else {
            let n = dy;
            dx += dx;
            let mut e = dx - dy;
            dy += dy;
            for _ in 0..n {
                self.point(x0, y0, ink);
                if e >= 0 {
                    x0 += xs;
                    e -= dy;
                }
                e += dx;
                y0 += ys;
            }
        }
    }

    /// `polygon_generic` without alpha (the `hline8` branch).
    fn polygon(&mut self, e: &[Edge], ink: u8) {
        let mut ymin = self.h - 1;
        let mut ymax = 0;
        let mut table: Vec<&Edge> = Vec::with_capacity(e.len());
        for ed in e {
            if ymin > ed.ymin {
                ymin = ed.ymin;
            }
            if ymax < ed.ymax {
                ymax = ed.ymax;
            }
            if ed.ymin == ed.ymax {
                self.hline(ed.xmin, ed.ymin, ed.xmax, ink);
                continue;
            }
            table.push(ed);
        }
        if ymin < 0 {
            ymin = 0;
        }
        if ymax > self.h {
            ymax = self.h;
        }
        let mut xx: Vec<f32> = Vec::with_capacity(table.len() * 2);
        while ymin <= ymax {
            xx.clear();
            for (i, cur) in table.iter().enumerate() {
                if ymin >= cur.ymin && ymin <= cur.ymax {
                    xx.push(edge_x(cur, ymin));
                    if ymin == cur.ymax && ymin < ymax {
                        let v = *xx.last().unwrap();
                        xx.push(v);
                    } else if (ymin == cur.ymin || ymin == cur.ymax) && cur.dx != 0.0 {
                        for other in &table[..i] {
                            if (ymin != other.ymin && ymin != other.ymax) || other.dx == 0.0 {
                                continue;
                            }
                            let last = *xx.last().unwrap();
                            if roundf(last) == roundf(edge_x(other, ymin)) {
                                let offset = if ymin == cur.ymax { -1 } else { 1 };
                                let adj = edge_x(cur, ymin + offset);
                                if ymin + offset >= other.ymin && ymin + offset <= other.ymax {
                                    let adj_o = edge_x(other, ymin + offset);
                                    let j = xx.len() - 1;
                                    if xx[j] > adj + 1.0 && xx[j] > adj_o + 1.0 {
                                        xx[j] = roundf((adj as f64).max(adj_o as f64) as f32) + 1.0;
                                    } else if xx[j] < adj - 1.0 && xx[j] < adj_o - 1.0 {
                                        xx[j] = roundf((adj as f64).min(adj_o as f64) as f32) - 1.0;
                                    }
                                    break;
                                }
                            }
                        }
                    }
                }
            }
            xx.sort_by(|a, b| a.partial_cmp(b).unwrap());
            let mut i = 1;
            while i < xx.len() {
                self.hline(round_up_f(xx[i - 1]), ymin, round_down_f(xx[i]), ink);
                i += 2;
            }
            ymin += 1;
        }
    }

    /// `ImagingDrawWideLine`.
    fn wide_line(&mut self, x0: i32, y0: i32, x1: i32, y1: i32, ink: u8, width: i32) {
        let (dx, dy) = (x1 - x0, y1 - y0);
        if dx == 0 && dy == 0 {
            self.point(x0, y0, ink);
            return;
        }
        let big = libm_hypot(dx as f64, dy as f64);
        let small = (width - 1) as f64 / 2.0;
        let ratio_max = round_up_d(small) as f64 / big;
        let ratio_min = round_down_d(small) as f64 / big;
        let dxmin = round_down_d(ratio_min * dy as f64);
        let dxmax = round_down_d(ratio_max * dy as f64);
        let dymin = round_down_d(ratio_min * dx as f64);
        let dymax = round_down_d(ratio_max * dx as f64);
        let v = [(x0 - dxmin, y0 + dymax), (x1 - dxmin, y1 + dymax), (x1 + dxmax, y1 - dymin), (x0 + dxmax, y0 - dymin)];
        let e = [
            add_edge(v[0].0, v[0].1, v[1].0, v[1].1),
            add_edge(v[1].0, v[1].1, v[2].0, v[2].1),
            add_edge(v[2].0, v[2].1, v[3].0, v[3].1),
            add_edge(v[3].0, v[3].1, v[0].0, v[0].1),
        ];
        self.polygon(&e, ink);
    }

    /// `draw.draw_lines(xy, ink, width)`.
    fn draw_lines(&mut self, xy: &[Pt], ink: u8, width: i32) {
        let c = |v: f64| v as i32;
        if width == 1 {
            for s in xy.windows(2) {
                self.line8(c(s[0].0), c(s[0].1), c(s[1].0), c(s[1].1), ink);
            }
            if xy.len() >= 2 {
                let p = xy[xy.len() - 1];
                self.point(c(p.0), c(p.1), ink);
            }
        } else {
            for s in xy.windows(2) {
                self.wide_line(c(s[0].0), c(s[0].1), c(s[1].0), c(s[1].1), ink, width);
            }
        }
    }

    /// `ImageDraw.line(xy, fill=ink, width=width, joint=joint)`.
    pub fn line(&mut self, xy: &[Pt], ink: u8, width: i32, curve: bool) {
        if width == 0 {
            return;
        }
        self.draw_lines(xy, ink, width);
        if !(curve && width > 4) {
            return;
        }
        let wf = width as f64;
        for i in 1..xy.len().saturating_sub(1) {
            let point = xy[i];
            let ang = |s: Pt, e: Pt| crate::pyfloat::fmod(degrees(libm_atan2(e.0 - s.0, s.1 - e.1)), 360.0);
            let a0 = ang(xy[i - 1], point);
            let a1 = ang(point, xy[i + 1]);
            if a0 == a1 {
                continue;
            }
            let flipped = (a1 > a0 && a1 - 180.0 > a0) || (a1 < a0 && a1 + 180.0 > a0);
            let coords = [(point.0 - wf / 2.0 + 1.0, point.1 - wf / 2.0 + 1.0),
                          (point.0 + wf / 2.0 - 1.0, point.1 + wf / 2.0 - 1.0)];
            let (start, end) = if flipped { (a1 + 90.0, a0 + 90.0) } else { (a0 - 90.0, a1 - 90.0) };
            self.pieslice_filled(coords, (start - 90.0) as f32, (end - 90.0) as f32, ink);
            if width > 8 {
                let at = |c: Pt, angle: f64| -> Pt {
                    let angle = angle - 90.0;
                    let distance = wf / 2.0 - 1.0;
                    let f = |p: f64, pd: f64| p + if pd > 0.0 { pd.floor() } else { pd.ceil() };
                    let r = radians(angle);
                    (f(c.0, distance * libm_cos(r)), f(c.1, distance * libm_sin(r)))
                };
                let gap = if flipped {
                    [at(point, a0 + 90.0), point, at(point, a1 + 90.0)]
                } else {
                    [at(point, a0 - 90.0), point, at(point, a1 - 90.0)]
                };
                self.line(&gap, ink, 3, false);
            }
        }
    }

    /// `ImageDraw.ellipse(xy, fill=ink)`: `ellipseNew(..., fill=1, width=1)`.
    pub fn ellipse_filled(&mut self, xy: [Pt; 2], ink: u8) {
        let (x0, y0, x1, y1) = (xy[0].0 as i32, xy[0].1 as i32, xy[1].0 as i32, xy[1].1 as i32);
        self.ellipse_new(x0, y0, x1, y1, ink, true, 1);
    }

    fn ellipse_new(&mut self, x0: i32, y0: i32, x1: i32, y1: i32, ink: u8, fill: bool, width: i32) {
        let (a, b) = (x1 - x0, y1 - y0);
        if a < 0 || b < 0 {
            return;
        }
        let width = if fill { a + b } else { width };
        let mut st = EllipseState::new(a, b, width);
        while let Some((xa, y, xb)) = st.next() {
            self.hline(x0 + (xa + a) / 2, y0 + (y + b) / 2, x0 + (xb + a) / 2, ink);
        }
    }

    /// `ImageDraw.pieslice(xy, start, end, fill=ink)`: `ImagingDrawPieslice(..., fill=1)`.
    fn pieslice_filled(&mut self, xy: [Pt; 2], start: f32, end: f32, ink: u8) {
        let (x0, y0, x1, y1) = (xy[0].0 as i32, xy[0].1 as i32, xy[1].0 as i32, xy[1].1 as i32);
        // _draw_pieslice raises for reversed corners; ImageDraw.line never passes them (width > 4)
        let (start, end) = normalize_angles(start, end);
        if start + 360.0 == end {
            self.ellipse_new(x0, y0, x1, y1, ink, true, 0);
            return;
        }
        if start == end {
            return;
        }
        let (a, b) = (x1 - x0, y1 - y0);
        if a < 0 || b < 0 {
            return;
        }
        let mut st = pie_init(a, b, x1 + y1 - x0 - y0, start, end);
        while let Some((xa, y, xb)) = st.next() {
            self.hline(x0 + (xa + a) / 2, y0 + (y + b) / 2, x0 + (xb + a) / 2, ink);
        }
    }
}

// ---------------------------------------------------------------------------
// the ellipse iterators
// ---------------------------------------------------------------------------

struct Quarter {
    cx: i32,
    cy: i32,
    ex: i32,
    ey: i32,
    a2: i64,
    b2: i64,
    a2b2: i64,
    finished: bool,
}

impl Quarter {
    fn new(a: i32, b: i32) -> Quarter {
        if a < 0 || b < 0 {
            return Quarter { cx: 0, cy: 0, ex: 0, ey: 0, a2: 0, b2: 0, a2b2: 0, finished: true };
        }
        let (a2, b2) = (a as i64 * a as i64, b as i64 * b as i64);
        Quarter { cx: a, cy: b % 2, ex: a % 2, ey: b, a2, b2, a2b2: a2 * b2, finished: false }
    }

    fn delta(&self, x: i64, y: i64) -> i64 {
        (self.a2 * y * y + self.b2 * x * x - self.a2b2).abs()
    }

    fn next(&mut self) -> Option<(i32, i32)> {
        if self.finished {
            return None;
        }
        let ret = (self.cx, self.cy);
        if self.cx == self.ex && self.cy == self.ey {
            self.finished = true;
        } else {
            let mut nx = self.cx;
            let mut ny = self.cy + 2;
            let mut nd = self.delta(nx as i64, ny as i64);
            if nx > 1 {
                let d = self.delta((self.cx - 2) as i64, (self.cy + 2) as i64);
                if nd > d {
                    nx = self.cx - 2;
                    ny = self.cy + 2;
                    nd = d;
                }
                let d = self.delta((self.cx - 2) as i64, self.cy as i64);
                if nd > d {
                    nx = self.cx - 2;
                    ny = self.cy;
                }
            }
            self.cx = nx;
            self.cy = ny;
        }
        Some(ret)
    }
}

struct EllipseState {
    o: Quarter,
    i: Quarter,
    py: i32,
    pl: i32,
    pr: i32,
    buf: Vec<(i32, i32, i32)>,
    finished: bool,
    leftmost: i32,
}

impl EllipseState {
    fn new(a: i32, b: i32, w: i32) -> EllipseState {
        let leftmost = a % 2;
        let mut o = Quarter::new(a, b);
        let mut s = EllipseState { o: Quarter::new(-1, -1), i: Quarter::new(-1, -1), py: 0, pl: 0, pr: 0, buf: Vec::new(),
                                   finished: true, leftmost };
        if w < 1 {
            s.o = o;
            return s;
        }
        match o.next() {
            None => {
                s.o = o;
            }
            Some((x, y)) => {
                s.pr = x;
                s.py = y;
                s.o = o;
                s.finished = false;
                s.i = Quarter::new(a - 2 * (w - 1), b - 2 * (w - 1));
                s.pl = leftmost;
            }
        }
        s
    }

    /// `ellipse_next`: pops the buffer from its end, as the C does with `--bufcnt`.
    fn next(&mut self) -> Option<(i32, i32, i32)> {
        if self.buf.is_empty() {
            if self.finished {
                return None;
            }
            let y = self.py;
            let mut l = self.pl;
            let r = self.pr;
            let got = loop {
                match self.o.next() {
                    Some((_, cy)) if cy <= y => continue,
                    other => break other,
                }
            };
            match got {
                None => self.finished = true,
                Some((cx, cy)) => {
                    self.pr = cx;
                    self.py = cy;
                }
            }
            let last = loop {
                match self.i.next() {
                    Some((cx, cy)) if cy <= y => l = cx,
                    other => break other,
                }
            };
            self.pl = match last { None => self.leftmost, Some((cx, _)) => cx };
            if (l > 0 || l < r) && y > 0 {
                self.buf.push((if l == 0 { 2 } else { l }, y, r));
            }
            if y > 0 {
                self.buf.push((-r, y, -l));
            }
            if l > 0 || l < r {
                self.buf.push((if l == 0 { 2 } else { l }, -y, r));
            }
            self.buf.push((-r, -y, -l));
        }
        self.buf.pop()
    }
}

// ---------------------------------------------------------------------------
// clip trees (pie slices)
// ---------------------------------------------------------------------------

#[derive(Clone)]
enum Clip {
    And(Box<Clip>, Box<Clip>),
    Or(Box<Clip>, Box<Clip>),
    Half(f64, f64, f64),
}

/// `clip_tree_do_clip` -> the kept spans as (x, type) events.
fn do_clip(root: &Clip, mut x0: i32, y: i32, mut x1: i32) -> Vec<(i32, i8)> {
    match root {
        Clip::Half(a, b, c) => {
            let eps = 1e-9;
            let (a, b, c) = (*a, *b, *c);
            if a.abs() < eps {
                if b * y as f64 + c < -eps {
                    x0 = 1;
                    x1 = 0;
                }
            } else {
                let ix = -(b * y as f64 + c) / a;
                if a * x0 as f64 + b * y as f64 + c < eps {
                    x0 = c_lround(f64::max(x0 as f64, ix));
                }
                if a * x1 as f64 + b * y as f64 + c < eps {
                    x1 = c_lround(f64::min(x1 as f64, ix));
                }
            }
            if x0 <= x1 { vec![(x0, 1), (x1, -1)] } else { vec![] }
        }
        Clip::And(l, r) | Clip::Or(l, r) => {
            let and = matches!(root, Clip::And(..));
            let l1 = do_clip(l, x0, y, x1);
            let l2 = do_clip(r, x0, y, x1);
            let (mut i1, mut i2) = (0, 0);
            let (mut k1, mut k2) = (0i32, 0i32);
            let mut out: Vec<(i32, i8)> = Vec::new();
            while i1 < l1.len() || i2 < l2.len() {
                let t = if i2 >= l2.len() || (i1 < l1.len() && (l1[i1].0 < l2[i2].0 || (l1[i1].0 == l2[i2].0 && l1[i1].1 > l2[i2].1))) {
                    let t = l1[i1];
                    k1 += t.1 as i32;
                    i1 += 1;
                    t
                } else {
                    let t = l2[i2];
                    k2 += t.1 as i32;
                    i2 += 1;
                    t
                };
                let tail = out.last().map(|e| e.1);
                let keep = if !and {
                    (t.1 == 1 && (tail.is_none() || tail == Some(-1))) || (t.1 == -1 && k1 == 0 && k2 == 0)
                } else {
                    (t.1 == 1 && (tail.is_none() || tail == Some(-1)) && k1 > 0 && k2 > 0)
                        || (t.1 == -1 && tail == Some(1) && (k1 == 0 || k2 == 0))
                };
                if keep {
                    out.push(t);
                }
            }
            out
        }
    }
}

struct ClipEllipse {
    st: EllipseState,
    root: Clip,
    head: std::collections::VecDeque<(i32, i8)>,
    y: i32,
}

impl ClipEllipse {
    fn next(&mut self) -> Option<(i32, i32, i32)> {
        while self.head.is_empty() {
            let (x0, y, x1) = self.st.next()?;
            self.head = do_clip(&self.root, x0, y, x1).into();
            self.y = y;
        }
        let a = self.head.pop_front().unwrap();
        let b = self.head.pop_front().expect("clip events come in pairs");
        Some((a.0, self.y, b.0))
    }
}

/// `normalize_angles` (float in, float out; the fmods in double).
fn normalize_angles(al: f32, ar: f32) -> (f32, f32) {
    if ar - al >= 360.0 {
        return (0.0, 360.0);
    }
    let inner = if al < 0.0 { 360.0 - ((-al) as f64 % 360.0) } else { al as f64 };
    let al2 = (inner % 360.0) as f32;
    let inner = if ar < al2 { 360.0 - ((al2 - ar) as f64 % 360.0) } else { (ar - al2) as f64 };
    let ar2 = (al2 as f64 + inner % 360.0) as f32;
    (al2, ar2)
}

const M_PI: f64 = std::f64::consts::PI;

/// `pie_init` (the fill call).
fn pie_init(a: i32, b: i32, w: i32, al: f32, ar: f32) -> ClipEllipse {
    let st = EllipseState::new(a, b, w);
    let (af, bf) = (a as f64, b as f64);
    let xl = af * libm_cos(al as f64 * M_PI / 180.0);
    let xr = af * libm_cos(ar as f64 * M_PI / 180.0);
    let yl = bf * libm_sin(al as f64 * M_PI / 180.0);
    let yr = bf * libm_sin(ar as f64 * M_PI / 180.0);
    let lc = Clip::Half(-yl, xl, 0.0);
    let rc = Clip::Half(yr, -xr, 0.0);
    let mut root = if ar - al < 180.0 { Clip::And(Box::new(lc), Box::new(rc)) } else { Clip::Or(Box::new(lc), Box::new(rc)) };
    if ar - al < 90.0 {
        root = Clip::And(Box::new(root), Box::new(Clip::Half((xl + xr) / 2.0, (yl + yr) / 2.0, 0.0)));
    }
    ClipEllipse { st, root, head: Default::default(), y: 0 }
}

// ---------------------------------------------------------------------------
// libm and CPython helpers
// ---------------------------------------------------------------------------

/// `math.degrees`: `x * (180 / pi)`.
fn degrees(x: f64) -> f64 {
    x * (180.0 / M_PI)
}

/// `math.radians`: `x * (pi / 180)`.
fn radians(x: f64) -> f64 {
    x * (M_PI / 180.0)
}

/// C `lround`: half away from zero.
fn c_lround(x: f64) -> i32 {
    x.round() as i32
}

extern "C" {
    #[link_name = "hypot"]
    fn c_hypot(x: f64, y: f64) -> f64;
}

fn libm_hypot(x: f64, y: f64) -> f64 {
    unsafe { c_hypot(x, y) }
}

use super::regime::{libm_atan2, libm_cos, libm_sin};
