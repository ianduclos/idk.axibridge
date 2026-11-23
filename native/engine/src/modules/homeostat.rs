//! `homeostat` <- axibridge/sources/homeostat.py + _homeostasis.py
//!
//! Ashby's homeostat as a wandering pen: each unit walks with a hand (a
//! genome), measures the ink so far (one occupancy grid shared by every unit,
//! or its own turn sequence for `surprise`) and, out of its viable range for
//! `patience` steps, rerolls the hand. A `ProcessModule` in Python: `run()`
//! yields one step at a time and `generate()` cuts the trajectory at `steps`.
//!
//! The run is causal (step N never reads a later step), so the port runs only
//! the `steps + 1` steps the state needs; Python's trajectory always runs to the
//! axis's upper bound (1200) so one cached run serves every scrub position.
//! Same output, less work.
//!
//! Python details reproduced: numpy's `default_rng` (PCG64, `uniform` and
//! `normal` FMA-contracted as the wheel computes them, Lemire `integers`;
//! `gesture::nprandom`), one stream per unit (`seed + 7919 n`), `np.linspace`
//! for the half-cell samples, CPython's `math.dist`, builtin `sum`
//! (Neumaier-compensated), `round` (half to even) and `min`/`max` argument
//! order. The occupancy grid only ever answers counts, so `np.unique`'s order
//! is not needed, only its deduplication.
//!
//! [`process`] is the step's report the door answers beside a preview
//! (`door.py`, `extra.process`: `turn`, `telemetry`, `trace`), which the
//! bench's trace chart reads.
//!
//! `AXENGINE_RSHOMEO=0` leaves the module unregistered, so every caller falls
//! back to the Python door (`modules::sources`).

use serde_json::{json, Map, Value};

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::gesture::npmath::linspace;
use crate::gesture::nprandom::Rng;
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat;
use crate::registry::SourceModule;

const BED_WIDTH: f64 = 300.0;
const BED_HEIGHT: f64 = 218.0;
/// The time axis's upper bound (`steps: le=1200`).
pub const STEPS_MAX: i64 = 1200;

pub const MEASURES: [&str; 4] = ["crowding", "coverage", "tangle", "surprise"];

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Measure {
    Crowding,
    Coverage,
    Tangle,
    Surprise,
}

pub struct HomeostatParams {
    pub steps: i64,
    pub width: f64,
    pub height: f64,
    pub step_len: f64,
    pub measure: Measure,
    pub target: f64,
    pub tolerance: f64,
    pub patience: i64,
    pub variety: f64,
    pub memory: f64,
    pub escalation: f64,
    pub pens: i64,
    pub unit: i64,
    pub lift_on_reroll: bool,
    pub seed: i64,
}

impl FromParams for HomeostatParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(HomeostatParams {
            steps: r.int("steps", 300, ge_le(0.0, 1200.0))?,
            width: r.float("width", 200.0, ge_le(20.0, 290.0))?,
            height: r.float("height", 160.0, ge_le(20.0, 210.0))?,
            step_len: r.float("step_len", 2.0, ge_le(0.3, 8.0))?,
            measure: match r.choice("measure", "crowding", &MEASURES)?.as_str() {
                "crowding" => Measure::Crowding,
                "coverage" => Measure::Coverage,
                "tangle" => Measure::Tangle,
                _ => Measure::Surprise,
            },
            target: r.float("target", 0.12, ge_le(0.0, 1.0))?,
            tolerance: r.float("tolerance", 0.08, ge_le(0.01, 1.0))?,
            patience: r.int("patience", 8, ge_le(1.0, 60.0))?,
            variety: r.float("variety", 0.8, ge_le(0.0, 1.0))?,
            memory: r.float("memory", 0.0, ge_le(0.0, 1.0))?,
            escalation: r.float("escalation", 0.0, ge_le(0.0, 1.0))?,
            pens: r.int("pens", 1, ge_le(1.0, 6.0))?,
            unit: r.int("unit", -1, ge_le(-1.0, 5.0))?,
            lift_on_reroll: r.bool("lift_on_reroll", false)?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

// ---------------------------------------------------------------------------
// _homeostasis.py
// ---------------------------------------------------------------------------

/// `OccupancyGrid`: which millimetre cells have ink (cell = 1 mm).
struct OccupancyGrid {
    nx: usize,
    ny: usize,
    cells: Vec<u8>,
    total: usize,
    occupied: usize,
    /// scratch for one segment's cells
    flat: Vec<usize>,
}

impl OccupancyGrid {
    fn new(width: f64, height: f64) -> Self {
        // cell = 1.0: `x / cell` is `x` exactly
        let nx = (width.ceil() as i64).max(1) as usize;
        let ny = (height.ceil() as i64).max(1) as usize;
        OccupancyGrid { nx, ny, cells: vec![0; nx * ny], total: nx * ny, occupied: 0, flat: Vec::with_capacity(64) }
    }

    /// `mark`: lay one segment -> `(cells_touched, cells_already_occupied)`.
    fn mark(&mut self, x0: f64, y0: f64, x1: f64, y1: f64) -> (usize, usize) {
        let length = pyfloat::dist((x0, y0), (x1, y1));
        // max(2, ceil(length / (cell * 0.5)) + 1)
        let n = ((length / 0.5).ceil() as i64 + 1).max(2) as usize;
        let ts = linspace(0.0, 1.0, n);
        let (dx, dy) = (x1 - x0, y1 - y0);
        let (mx, my) = (self.nx as i64 - 1, self.ny as i64 - 1);
        self.flat.clear();
        for &t in &ts {
            // astype(int64) truncates toward zero, then np.clip
            let xs = ((x0 + dx * t) as i64).clamp(0, mx);
            let ys = ((y0 + dy * t) as i64).clamp(0, my);
            self.flat.push((ys * self.nx as i64 + xs) as usize);
        }
        self.flat.sort_unstable();
        self.flat.dedup();
        let mut revisits = 0;
        for &f in &self.flat {
            if self.cells[f] != 0 {
                revisits += 1;
            }
            self.cells[f] = 1;
        }
        let touched = self.flat.len();
        self.occupied += touched - revisits;
        (touched, revisits)
    }

    /// `window_occupancy(x, y, radius)` with radius 6 mm (r = 6 cells).
    fn window_occupancy(&self, x: f64, y: f64, r: i64) -> f64 {
        let cx = (pyfloat::int(x)).max(0).min(self.nx as i64 - 1);
        let cy = (pyfloat::int(y)).max(0).min(self.ny as i64 - 1);
        let (r0, r1) = ((cy - r).max(0) as usize, ((cy + r + 1) as usize).min(self.ny));
        let (c0, c1) = ((cx - r).max(0) as usize, ((cx + r + 1) as usize).min(self.nx));
        let size = (r1 - r0) * (c1 - c0);
        if size == 0 {
            return 0.0;
        }
        let mut count = 0usize;
        for row in r0..r1 {
            count += self.cells[row * self.nx + c0..row * self.nx + c1].iter().filter(|&&c| c != 0).count();
        }
        // numpy's mean of a 0/1 array: an exact float64 sum over the count
        count as f64 / size as f64
    }
}

/// `Measures`: one grid, crowding / coverage / tangle.
struct Measures {
    grid: OccupancyGrid,
    /// `window = 6.0` -> `max(1, round(6.0 / cell))`
    window_cells: i64,
    tangle_window: usize,
    recent: std::collections::VecDeque<f64>,
}

impl Measures {
    fn new(width: f64, height: f64) -> Self {
        Measures {
            grid: OccupancyGrid::new(width, height),
            window_cells: pyfloat::round(6.0).max(1),
            tangle_window: 40,
            recent: std::collections::VecDeque::with_capacity(41),
        }
    }

    fn add(&mut self, x0: f64, y0: f64, x1: f64, y1: f64) {
        let (touched, revisits) = self.grid.mark(x0, y0, x1, y1);
        self.recent.push_back(if touched > 0 { revisits as f64 / touched as f64 } else { 0.0 });
        if self.recent.len() > self.tangle_window {
            self.recent.pop_front();
        }
    }

    fn read(&self, m: Measure, x: f64, y: f64) -> f64 {
        match m {
            Measure::Crowding => self.grid.window_occupancy(x, y, self.window_cells),
            Measure::Coverage => {
                if self.grid.total > 0 {
                    self.grid.occupied as f64 / self.grid.total as f64
                } else {
                    0.0
                }
            }
            Measure::Tangle => {
                if self.recent.is_empty() {
                    0.0
                } else {
                    pyfloat::sum(self.recent.iter().copied()) / self.recent.len() as f64
                }
            }
            Measure::Surprise => unreachable!("surprise is the unit's LineMemory"),
        }
    }
}

/// `LineMemory`: a fast and a slow EWMA of the turns, their divergence in
/// units of the hand's own spread.
#[derive(Default)]
struct LineMemory {
    fast: f64,
    slow: f64,
    scale: f64,
    n: u64,
}

impl LineMemory {
    const FAST: f64 = 0.25;
    const SLOW: f64 = 0.02;

    fn add(&mut self, turn: f64) {
        if self.n == 0 {
            self.fast = turn;
            self.slow = turn;
            self.scale = turn * turn;
        } else {
            self.fast += Self::FAST * (turn - self.fast);
            self.slow += Self::SLOW * (turn - self.slow);
            self.scale += Self::SLOW * (turn * turn - self.scale);
        }
        self.n += 1;
    }

    fn surprise(&self) -> f64 {
        if self.n < 2 {
            return 0.0;
        }
        let scale = pyfloat::max(self.scale, 0.0).sqrt();
        if scale < 1e-9 {
            return 0.0;
        }
        pyfloat::min(1.0, (self.fast - self.slow).abs() / scale)
    }
}

// ---------------------------------------------------------------------------
// homeostat.py
// ---------------------------------------------------------------------------

/// `Genome`: one hand.
#[derive(Clone, Copy, Debug)]
struct Genome {
    turn_bias: f64,
    wander: f64,
    persistence: f64,
    step_scale: f64,
    dwell: i64,
}

/// `GENE_RANGES`, in its order (the draw order).
const GENE_RANGES: [(f64, f64); 5] = [(-12.0, 12.0), (0.0, 45.0), (0.0, 0.95), (0.4, 2.0), (1.0, 8.0)];

/// `sample_genome(rng, variety, centre)`.
fn sample_genome(rng: &mut Rng, variety: f64, centre: Option<&Genome>) -> Genome {
    let mids: [f64; 5] = match centre {
        Some(c) => [c.turn_bias, c.wander, c.persistence, c.step_scale, c.dwell as f64],
        None => GENE_RANGES.map(|(lo, hi)| (lo + hi) / 2.0),
    };
    let mut g = [0.0f64; 5];
    for (k, &(lo, hi)) in GENE_RANGES.iter().enumerate() {
        let half = (hi - lo) / 2.0 * variety;
        let v = rng.uniform(mids[k] - half, mids[k] + half);
        // np.clip(v, lo, hi) = minimum(maximum(v, lo), hi)
        let v = if v < lo { lo } else { v };
        g[k] = if v > hi { hi } else { v };
    }
    Genome { turn_bias: g[0], wander: g[1], persistence: g[2], step_scale: g[3], dwell: pyfloat::round(g[4]) }
}

/// `advance(...)`: one pen step -> `(x, y, heading, turn)`. Edges reflect.
#[allow(clippy::too_many_arguments)]
fn advance(x: f64, y: f64, heading: f64, prev_turn: f64, g: &Genome, step_len: f64, i: i64, w: f64, h: f64,
           rng: &mut Rng) -> (f64, f64, f64, f64) {
    let wander = if i % g.dwell.max(1) == 0 { rng.normal(0.0, g.wander) } else { 0.0 };
    let turn = g.persistence * prev_turn + g.turn_bias + wander;
    let mut heading = heading + pyfloat::radians(turn);
    let step = step_len * g.step_scale;
    let mut nx = x + pyfloat::cos(heading) * step;
    let mut ny = y + pyfloat::sin(heading) * step;
    if nx < 0.0 {
        nx = -nx;
        heading = std::f64::consts::PI - heading;
    } else if nx > w {
        nx = 2.0 * w - nx;
        heading = std::f64::consts::PI - heading;
    }
    if ny < 0.0 {
        ny = -ny;
        heading = -heading;
    } else if ny > h {
        ny = 2.0 * h - ny;
        heading = -heading;
    }
    (pyfloat::min(pyfloat::max(nx, 0.0), w), pyfloat::min(pyfloat::max(ny, 0.0), h), heading, turn)
}

/// `_Unit`: one pen of the ensemble.
struct Unit {
    hand: Genome,
    rng: Rng,
    memory: LineMemory,
    variety: f64,
    since_reroll: i64,
    x: f64,
    y: f64,
    heading: f64,
    turn: f64,
    out_of_range: i64,
    in_range_run: i64,
    held: Vec<Genome>,
}

/// One step's telemetry, in Python's key order.
#[derive(Clone, Debug)]
pub struct Telemetry {
    pub variable: f64,
    pub strain: f64,
    pub rerolls: f64,
    pub variety: f64,
    /// `strain_n` per unit, only when `pens > 1`.
    pub strains: Vec<f64>,
}

impl Telemetry {
    fn keys(&self) -> Vec<String> {
        let mut k: Vec<String> = ["variable", "strain", "rerolls", "variety"].map(String::from).to_vec();
        k.extend((0..self.strains.len()).map(|n| format!("strain_{n}")));
        k
    }

    fn values(&self) -> Vec<f64> {
        let mut v = vec![self.variable, self.strain, self.rerolls, self.variety];
        v.extend_from_slice(&self.strains);
        v
    }

    pub fn to_json(&self) -> Value {
        let mut m = Map::new();
        for (k, v) in self.keys().into_iter().zip(self.values()) {
            m.insert(k, json!(v));
        }
        Value::Object(m)
    }
}

/// A run cut at a step: each unit's strokes (already stitched, offset onto the
/// sheet) and, when asked, every step's telemetry.
pub struct Run {
    /// per unit: its runs of joined segments
    pub strokes: Vec<Vec<Vec<Pt>>>,
    pub telemetry: Vec<Telemetry>,
}

/// `Homeostat.run(params)` through step `last` (inclusive), stitched as
/// `_stitch` joins it (each unit's segments, joined where they share an endpoint).
pub fn run(p: &HomeostatParams, last: i64, want_telemetry: bool) -> Run {
    let w = pyfloat::min(p.width, BED_WIDTH - 4.0);
    let h = pyfloat::min(p.height, BED_HEIGHT - 4.0);
    let (ox, oy) = (2.0, 2.0);
    let mut field = Measures::new(w, h);
    let pens = p.pens as usize;

    let mut units: Vec<Unit> = Vec::with_capacity(pens);
    for n in 0..pens {
        // unit 0 keeps the master stream (`default_rng(seed)`), the others their own
        let mut urng = Rng::from_int((p.seed + 7919 * n as i64) as u128);
        let hand = sample_genome(&mut urng, p.variety, None);
        units.push(Unit {
            hand,
            rng: urng,
            memory: LineMemory::default(),
            variety: p.variety,
            since_reroll: 0,
            x: 0.0,
            y: 0.0,
            heading: 0.0,
            turn: 0.0,
            out_of_range: 0,
            in_range_run: 0,
            held: Vec::new(),
        });
    }
    units[0].x = w / 2.0;
    units[0].y = h / 2.0;
    for u in units.iter_mut().skip(1) {
        u.x = u.rng.uniform(0.0, w);
        u.y = u.rng.uniform(0.0, h);
    }

    let mut strokes: Vec<Vec<Vec<Pt>>> = (0..pens).map(|_| Vec::new()).collect();
    let mut telemetry: Vec<Telemetry> = Vec::new();
    let mut rerolls = 0.0f64;
    let mut strains = vec![0.0f64; pens];
    let mut values = vec![0.0f64; pens];

    for i in 0..=last.max(0) {
        for (k, u) in units.iter_mut().enumerate() {
            let (nx, ny, heading, turn) = advance(u.x, u.y, u.heading, u.turn, &u.hand, p.step_len, i, w, h, &mut u.rng);
            u.heading = heading;
            u.turn = turn;
            field.add(u.x, u.y, nx, ny);
            let a = (ox + u.x, oy + u.y);
            let b = (ox + nx, oy + ny);
            let runs = &mut strokes[k];
            match runs.last_mut() {
                Some(r) if *r.last().expect("a run has points") == a => r.push(b),
                _ => runs.push(vec![a, b]),
            }
            u.x = nx;
            u.y = ny;

            u.since_reroll += 1;
            u.memory.add(u.turn);
            let v = if p.measure == Measure::Surprise { u.memory.surprise() } else { field.read(p.measure, u.x, u.y) };
            let strain = (v - p.target) / p.tolerance;
            values[k] = v;
            strains[k] = strain;

            if strain.abs() > 1.0 {
                if u.in_range_run > p.patience {
                    u.held.push(u.hand);
                }
                u.in_range_run = 0;
                u.out_of_range += 1;
            } else {
                u.out_of_range = 0;
                u.in_range_run += 1;
                if p.escalation > 0.0 && u.in_range_run % (2 * p.patience) == 0 {
                    u.variety = pyfloat::max(0.05, u.variety * (1.0 - 0.5 * p.escalation));
                }
            }

            if u.out_of_range >= p.patience {
                let mut centre = None;
                if p.memory > 0.0 && !u.held.is_empty() && u.rng.random() < p.memory {
                    centre = Some(u.held[u.rng.integers(u.held.len() as u64) as usize]);
                }
                if p.escalation > 0.0 && u.since_reroll < 4 * p.patience {
                    u.variety = pyfloat::min(1.0, u.variety * (1.0 + p.escalation));
                }
                u.hand = sample_genome(&mut u.rng, u.variety, centre.as_ref());
                u.out_of_range = 0;
                u.since_reroll = 0;
                rerolls += 1.0;
                if p.lift_on_reroll {
                    u.x = u.rng.uniform(0.0, w);
                    u.y = u.rng.uniform(0.0, h);
                }
            }
        }
        if want_telemetry {
            // max(strains, key=abs): the first of the largest
            let mut worst = strains[0];
            for &s in &strains[1..] {
                if s.abs() > worst.abs() {
                    worst = s;
                }
            }
            telemetry.push(Telemetry {
                variable: pyfloat::sum(values.iter().copied()) / pens as f64,
                strain: worst,
                rerolls,
                variety: pyfloat::sum(units.iter().map(|u| u.variety)) / pens as f64,
                strains: if pens > 1 { strains.clone() } else { Vec::new() },
            });
        }
    }
    Run { strokes, telemetry }
}

/// The state Python's trajectory serves at `steps`: clamped to the axis.
fn turn_of(p: &HomeostatParams) -> i64 {
    p.steps.clamp(0, STEPS_MAX)
}

pub struct Homeostat;

impl SourceModule for Homeostat {
    type P = HomeostatParams;
    const ID: &'static str = "homeostat";

    fn generate(p: &HomeostatParams) -> PathDocument {
        let r = run(p, turn_of(p), false);
        let mut paths = Vec::new();
        for (u, runs) in r.strokes.into_iter().enumerate() {
            if p.unit >= 0 && u as i64 != p.unit {
                continue;
            }
            paths.extend(runs.into_iter().map(Path::open));
        }
        PathDocument {
            layers: vec![Layer::new(1, "homeostat", "#26241f", paths)],
            width: Some(p.width),
            height: Some(p.height),
            source: format!("homeostat {} @ {}", p.seed, p.steps),
        }
    }
}

/// The step's report the door answers beside a preview (`door.py`,
/// `extra.process`): `{turn, telemetry, trace}`, `trace` every telemetry value
/// from step 0 to `turn`.
pub fn process(p: &HomeostatParams) -> Value {
    let turn = turn_of(p);
    let r = run(p, turn, true);
    let now = r.telemetry.last().expect("at least one step");
    let mut trace = Map::new();
    for (j, k) in now.keys().into_iter().enumerate() {
        trace.insert(k, Value::Array(r.telemetry.iter().map(|t| json!(t.values()[j])).collect()));
    }
    json!({"turn": turn, "telemetry": now.to_json(), "trace": Value::Object(trace)})
}

#[cfg(test)]
mod tests {
    use super::*;

    fn params(v: Value) -> HomeostatParams {
        HomeostatParams::from_json(&v).unwrap()
    }

    #[test]
    fn defaults_draw_one_continuous_line() {
        let d = Homeostat::generate(&params(json!({})));
        let paths = &d.layers[0].paths;
        assert_eq!(paths.len(), 1);
        assert_eq!(paths[0].points.len(), 302);
        assert_eq!(d.source, "homeostat 0 @ 300");
    }

    #[test]
    fn a_unit_alone_and_lifts_break_the_line() {
        let all = Homeostat::generate(&params(json!({"pens": 3})));
        let one = Homeostat::generate(&params(json!({"pens": 3, "unit": 1})));
        assert_eq!(all.layers[0].paths.len(), 3);
        assert_eq!(one.layers[0].paths.len(), 1);
        assert_eq!(one.layers[0].paths[0].points, all.layers[0].paths[1].points);
        let none = Homeostat::generate(&params(json!({"pens": 2, "unit": 4})));
        assert!(none.layers[0].paths.is_empty());
        let lifted = Homeostat::generate(&params(json!({"lift_on_reroll": true, "steps": 1200})));
        assert!(lifted.layers[0].paths.len() > 1);
    }

    #[test]
    fn the_report_traces_every_step() {
        let r = process(&params(json!({"steps": 50, "pens": 2})));
        assert_eq!(r["turn"], 50);
        assert_eq!(r["trace"]["strain_1"].as_array().unwrap().len(), 51);
        assert_eq!(r["trace"]["rerolls"][50], r["telemetry"]["rerolls"]);
    }

    #[test]
    fn a_prefix_is_a_prefix() {
        // the state at N is the start of the state at M > N (the run is causal)
        let a = Homeostat::generate(&params(json!({"steps": 100, "seed": 3})));
        let b = Homeostat::generate(&params(json!({"steps": 400, "seed": 3})));
        let (pa, pb) = (&a.layers[0].paths[0].points, &b.layers[0].paths[0].points);
        assert_eq!(&pb[..pa.len()], &pa[..]);
    }
}
