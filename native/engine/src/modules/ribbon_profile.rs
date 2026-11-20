//! `_ribbon_profile.py`: the ribbon's seeded width profiles (Mulberry32
//! streams, legacy / phrased crest knots, related right side, smoothing by a
//! cubic-integral box). `x ** n` is libm `pow` (rule 4), `sum()` is
//! Neumaier (rule 2), `min` / `max` keep the first argument on ties (rule 6).

use crate::pyfloat::{self, pow};

const M: u64 = 0xFFFF_FFFF;

/// JavaScript-compatible unsigned Mulberry32.
pub struct Mulberry32 {
    state: u32,
}

impl Mulberry32 {
    pub fn new(seed: u64) -> Self {
        Mulberry32 { state: (seed & M) as u32 }
    }
    pub fn next(&mut self) -> f64 {
        self.state = self.state.wrapping_add(0x6D2B_79F5);
        let mut v = self.state;
        v = (v ^ (v >> 15)).wrapping_mul(1 | v);
        v = (v.wrapping_add((v ^ (v >> 7)).wrapping_mul(61 | v))) ^ v;
        v ^= v >> 14;
        v as f64 / 4294967296.0
    }
}

fn clamp(v: f64, lo: f64, hi: f64) -> f64 {
    pyfloat::max(lo, pyfloat::min(hi, v))
}

fn mix(a: f64, b: f64, t: f64) -> f64 {
    a + (b - a) * t
}

fn smooth(t: f64) -> f64 {
    t * t * (3.0 - 2.0 * t)
}

#[derive(Clone, Debug)]
pub struct Knot {
    pub s: f64,
    pub v: f64,
    /// legacy knots only: the spacing / amplitude they were drawn with
    pub spacing: f64,
    pub amplitude: f64,
}

fn knot(s: f64, v: f64) -> Knot {
    Knot { s, v, spacing: f64::NAN, amplitude: f64::NAN }
}

#[derive(Clone, Debug)]
pub struct Profile {
    pub knots: Vec<Knot>,
    pub smoothing_radius: f64,
    scales: Option<Vec<f64>>,
    midpoints: Vec<f64>,
    total: f64,
    areas: Vec<f64>,
}

impl Profile {
    fn new(knots: Vec<Knot>, smoothing_radius: f64, scales: Option<Vec<f64>>) -> Profile {
        let midpoints = knots.windows(2).map(|w| (w[0].s + w[1].s) * 0.5).collect();
        let total = knots.last().map_or(0.0, |k| k.s);
        let mut areas = vec![0.0];
        for w in knots.windows(2) {
            let last = areas[areas.len() - 1];
            areas.push(last + (w[1].s - w[0].s) * (w[0].v + w[1].v) / 2.0);
        }
        Profile { knots, smoothing_radius, scales, midpoints, total, areas }
    }

    fn interval(&self, at: f64) -> usize {
        let (mut lo, mut hi) = (0usize, self.knots.len() - 1);
        while hi - lo > 1 {
            let mid = (lo + hi) >> 1;
            if self.knots[mid].s < at { lo = mid } else { hi = mid }
        }
        lo
    }

    fn integral(&self, mut at: f64) -> f64 {
        if at < 0.0 {
            at = -at;
        }
        if at > self.total {
            at = 2.0 * self.total - at;
        }
        let i = self.interval(at);
        let (a, b) = (&self.knots[i], &self.knots[i + 1]);
        let length = b.s - a.s;
        let amount = clamp((at - a.s) / (if length != 0.0 { length } else { 1.0 }), 0.0, 1.0);
        self.areas[i] + length * (a.v * amount + (b.v - a.v) * (pow(amount, 3.0) - 0.5 * pow(amount, 4.0)))
    }

    fn radius_at(&self, at: f64) -> f64 {
        let Some(sc) = &self.scales else { return self.smoothing_radius };
        let m = &self.midpoints;
        if at <= m[0] {
            return self.smoothing_radius * sc[0];
        }
        if at >= m[m.len() - 1] {
            return self.smoothing_radius * sc[sc.len() - 1];
        }
        let (mut lo, mut hi) = (0usize, m.len() - 1);
        while hi - lo > 1 {
            let mid = (lo + hi) >> 1;
            if m[mid] < at { lo = mid } else { hi = mid }
        }
        let amount = smooth((at - m[lo]) / (m[hi] - m[lo]));
        self.smoothing_radius * mix(sc[lo], sc[hi], amount)
    }

    pub fn at(&self, at: f64) -> f64 {
        if self.total <= 0.0 || self.knots.len() < 2 {
            return 0.0;
        }
        let at = clamp(at, 0.0, self.total);
        let radius = self.radius_at(at);
        if radius > 0.0 {
            let v = (self.integral(at + radius) - self.integral(at - radius)) / (2.0 * radius);
            return clamp(v, 0.0, 1.0);
        }
        let i = self.interval(at);
        let (a, b) = (&self.knots[i], &self.knots[i + 1]);
        let d = b.s - a.s;
        let amount = clamp((at - a.s) / (if d != 0.0 { d } else { 1.0 }), 0.0, 1.0);
        mix(a.v, b.v, smooth(amount))
    }
}

fn radius_scales(interval_count: usize, seed: u64, variation: f64) -> Option<Vec<f64>> {
    if variation <= 0.0 {
        return None;
    }
    let mut r = Mulberry32::new((seed & M) ^ 0xD1B5_4A35);
    let amount = clamp(variation, 0.0, 1.0);
    Some((0..interval_count).map(|_| 1.0 + (r.next() - 0.5) * 0.3 * amount).collect())
}

fn from_knots(knots: Vec<Knot>, radius: f64, smoothing_seed: u64, smoothing_variation: f64) -> Profile {
    let n = knots.len().saturating_sub(1);
    Profile::new(knots, radius, radius_scales(n, smoothing_seed, smoothing_variation))
}

#[derive(Clone)]
pub struct Opts {
    pub variation: f64,
    pub wavelength: f64,
    pub spacing_variation: f64,
    pub height_variation: f64,
    pub phrasing: f64,
    pub crest_softening: f64,
    pub smoothing_variation: f64,
}

struct Guide {
    spacing: f64,
    amplitude: f64,
}

fn legacy_profile(total: f64, o: &Opts, r: &mut Mulberry32, guide: Option<&[Guide]>) -> Profile {
    if total <= 0.0 {
        return from_knots(vec![knot(0.0, 0.0), knot(0.0, 0.0)], 0.0, 0, 0.0);
    }
    let mut knots = vec![knot(0.0, 0.0)];
    let mut station = 0.0;
    let mut index = 0usize;
    let variation = o.variation;
    while station < total {
        let guided = guide.and_then(|g| g.get(index));
        let spacing = match guided {
            Some(g) => g.spacing,
            None => 1.0 + (r.next() - 0.5) * 0.5 * variation,
        };
        station = pyfloat::min(total, station + o.wavelength * 0.5 * spacing);
        let crest = index % 2 == 0;
        let regular = if crest { 0.86 } else { 0.21 };
        let mut amplitude = match guided {
            Some(g) => g.amplitude,
            None => regular + (r.next() - 0.5) * (if crest { 0.28 } else { 0.14 }) * variation,
        };
        if guided.is_none() && crest && r.next() < 0.22 * variation {
            amplitude *= 0.45 + r.next() * 0.2;
        }
        amplitude = clamp(amplitude, if crest { 0.3 } else { 0.12 }, if crest { 1.0 } else { 0.3 });
        knots.push(Knot { s: station, v: amplitude, spacing, amplitude });
        index += 1;
    }
    let n = knots.len();
    knots[n - 1].s = total;
    knots[n - 1].v = 0.0;
    from_knots(knots, 0.0, 0, 0.0)
}

fn crest_profile(total: f64, o: &Opts, seed: u64) -> Profile {
    let spacing = o.spacing_variation;
    let height = o.height_variation;
    let phrasing = o.phrasing;
    let spacing_push = smooth(clamp((spacing - 0.5) * 2.0, 0.0, 1.0));
    let height_push = smooth(clamp((height - 0.5) * 2.0, 0.0, 1.0));
    let height_contrast = |value: f64| -> f64 {
        let power = 1.0 + 2.5 * height_push;
        let (a, b) = (pow(value, power), pow(1.0 - value, power));
        clamp(a / (a + b), 0.015, 1.0)
    };
    let wave = pyfloat::max(1.0, o.wavelength);
    let us = seed & M;
    let mut rhythm = Mulberry32::new(us ^ 0xA341_316C);
    let mut heights = Mulberry32::new(us ^ 0xC801_3EA4);
    let mut structure = Mulberry32::new(us ^ 0xAD90_777D);
    let count = 1i64.max(4096i64.min((total / wave + 0.5).floor() as i64));
    let motif: Vec<f64> = (0..3).map(|_| 0.4 + structure.next() * 1.1).collect();
    struct Ev {
        span: f64,
        skew: f64,
        peak: f64,
        trough: f64,
    }
    let mut events: Vec<Ev> = Vec::new();
    let (mut phrase_left, mut phrase_size, mut accent) = (0i64, 0i64, 0i64);
    let (mut phrase_gain, mut pace) = (1.0f64, 1.0f64);
    for index in 0..count {
        if phrase_left == 0 {
            phrase_size = 3 + (structure.next() * 3.0).floor() as i64;
            phrase_left = phrase_size;
            accent = (structure.next() * phrase_size.min(count - index) as f64).floor() as i64;
            phrase_gain = 0.82 + structure.next() * 0.18;
            pace = 0.65 + structure.next() * 0.7;
        }
        let position = phrase_size - phrase_left;
        phrase_left -= 1;
        let local_span = 0.25 + rhythm.next() * 1.5;
        let phrase_span = pace * motif[position.rem_euclid(3) as usize];
        let span = clamp(pow(mix(1.0, mix(local_span, phrase_span, phrasing), spacing), 1.0 + 2.5 * spacing_push),
                         0.18, 3.5);
        let skew = (rhythm.next() - 0.5) * 0.5 * spacing;
        let free_height = 0.08 + heights.next() * 0.92;
        let hierarchy = phrase_gain * (if position == accent { 1.0 } else { 0.12 + heights.next() * 0.73 });
        let peak = height_contrast(mix(0.86, mix(free_height, hierarchy, phrasing), height));
        let trough = height_contrast(mix(0.21, 0.07 + heights.next() * 0.2, height));
        events.push(Ev { span, skew, peak, trough });
    }
    for i in 0..events.len() {
        let next_peak = if i + 1 < events.len() { events[i + 1].peak } else { events[i].peak };
        let e = &mut events[i];
        e.trough = pyfloat::min(pyfloat::min(e.trough, 0.65 * e.peak), 0.65 * next_peak);
    }
    let scale = pyfloat::max(0.0, total) / pyfloat::sum(events.iter().map(|e| e.span));
    let mut knots = vec![knot(0.0, 0.0)];
    let mut station = 0.0;
    let n = events.len();
    for (i, e) in events.iter().enumerate() {
        let length = e.span * scale;
        knots.push(knot(station + length * (0.5 + e.skew), e.peak));
        station += length;
        let last = i == n - 1;
        knots.push(knot(if last { total } else { station }, if last { 0.0 } else { e.trough }));
    }
    let radius = pyfloat::min(wave * o.crest_softening, total * 0.04);
    from_knots(knots, radius, seed, o.smoothing_variation)
}

fn related_profile(left: &Profile, o: &Opts, seed: u64) -> Profile {
    let mut r = Mulberry32::new((seed & M) ^ 0x85EB_CA6B);
    let (spacing, height) = (o.spacing_variation, o.height_variation);
    let lk = &left.knots;
    let mut knots = Vec::with_capacity(lk.len());
    for (i, k) in lk.iter().enumerate() {
        if i == 0 || i == lk.len() - 1 {
            knots.push(knot(k.s, 0.0));
            continue;
        }
        let room = pyfloat::min(k.s - lk[i - 1].s, lk[i + 1].s - k.s);
        let s = k.s + (r.next() - 0.5) * 0.55 * spacing * room;
        let v = clamp(k.v * (1.0 + (r.next() - 0.5) * 0.55 * height), 0.035, 1.0);
        knots.push(knot(s, v));
    }
    let mut i = 2;
    while i + 1 < knots.len() {
        knots[i].v = pyfloat::min(pyfloat::min(knots[i].v, 0.65 * knots[i - 1].v), 0.65 * knots[i + 1].v);
        i += 2;
    }
    from_knots(knots, left.smoothing_radius, seed ^ 0x85EB_CA6B, o.smoothing_variation)
}

/// The params `make_profiles` reads (the effect's dump, mm values scaled).
pub struct ProfileParams {
    pub variation: f64,
    pub wavelength: f64,
    pub wavelength_right: f64,
    pub spacing_variation: f64,
    pub height_variation: f64,
    pub phrasing: f64,
    pub crest_softening: f64,
    pub smoothing_variation: f64,
    pub phrased: bool,
    pub independent_wavelengths: bool,
    /// "mirrored" | "related" | "independent"
    pub relation: String,
}

/// `make_profiles(total, params, seed)` -> (left, right)
pub fn make_profiles(total: f64, p: &ProfileParams, seed: u64) -> (Profile, Profile) {
    let total = pyfloat::max(0.0, total);
    let variation = clamp(p.variation, 0.0, 1.0);
    let wavelength = if p.wavelength != 0.0 { p.wavelength } else { 90.0 };
    let o = Opts {
        variation,
        wavelength: pyfloat::max(1e-6, wavelength),
        spacing_variation: clamp(p.spacing_variation, 0.0, 1.0),
        height_variation: clamp(p.height_variation, 0.0, 1.0),
        phrasing: clamp(p.phrasing, 0.0, 1.0),
        crest_softening: clamp(p.crest_softening, 0.0, 0.49),
        smoothing_variation: clamp(p.smoothing_variation, 0.0, 1.0),
    };
    let us = seed & M;
    let build = |o: &Opts, s: u64| -> Profile {
        if p.phrased { crest_profile(total, o, s) } else { legacy_profile(total, o, &mut Mulberry32::new(s), None) }
    };
    let left = build(&o, us);
    let mut ro = o.clone();
    if p.independent_wavelengths {
        let rw = if p.wavelength_right != 0.0 { p.wavelength_right } else { o.wavelength };
        ro.wavelength = pyfloat::max(1.0, rw);
    }
    let right_base = if ro.wavelength == o.wavelength { left.clone() } else { build(&ro, us) };
    let right = match p.relation.as_str() {
        "mirrored" => right_base,
        "independent" => build(&ro, us ^ 0x9E37_79B9),
        _ if p.phrased => related_profile(&right_base, &ro, us),
        _ => {
            let mut r = Mulberry32::new(us ^ 0x85EB_CA6B);
            let mut guide = Vec::new();
            for k in &right_base.knots[1..] {
                let spacing = clamp(k.spacing + (r.next() - 0.5) * 0.16 * variation, 0.65, 1.35);
                let amplitude = clamp(k.amplitude * (1.0 + (r.next() - 0.5) * 0.28 * variation), 0.12, 1.0);
                guide.push(Guide { spacing, amplitude });
            }
            legacy_profile(total, &ro, &mut r, Some(&guide))
        }
    };
    (left, right)
}
