//! A small animated-GIF writer for the animation export (no new dependency): GIF89a, one global palette, the
//! NETSCAPE loop block (loop forever), each frame a full image with its delay and "restore to background"
//! disposal, as PIL writes the web app's export (`duration`, `loop=0`, `disposal=2`).
//!
//! The palette is made for plotter drawings: the paper and, for each pen colour, a ramp from the paper to the pen
//! (anti-aliased edges are exactly such blends); a pixel takes its nearest entry (crossings of two pens included).

use std::collections::HashMap;

/// The palette for `paper` and `inks`: at most 256 entries.
pub fn palette(paper: [u8; 3], inks: &[[u8; 3]]) -> Vec<[u8; 3]> {
    let mut out = vec![paper];
    let mut inks: Vec<[u8; 3]> = inks.iter().copied().filter(|c| *c != paper).collect();
    inks.dedup();
    inks.truncate(16);
    if inks.is_empty() {
        return out;
    }
    let steps = (255 / inks.len()).max(2);
    for ink in &inks {
        for s in 1..=steps {
            let f = s as f64 / steps as f64;
            let mix = |c: usize| (f64::from(paper[c]) + (f64::from(ink[c]) - f64::from(paper[c])) * f).round() as u8;
            let c = [mix(0), mix(1), mix(2)];
            if !out.contains(&c) && out.len() < 256 {
                out.push(c);
            }
        }
    }
    out
}

/// Each pixel of an RGB picture as its nearest palette index (a cache keeps repeated colours cheap).
fn indexed(rgb: &[u8], pal: &[[u8; 3]], cache: &mut HashMap<[u8; 3], u8>) -> Vec<u8> {
    rgb.chunks_exact(3)
        .map(|p| {
            let c = [p[0], p[1], p[2]];
            *cache.entry(c).or_insert_with(|| {
                let d = |q: &[u8; 3]| (0..3).map(|i| (i32::from(c[i]) - i32::from(q[i])).pow(2)).sum::<i32>();
                pal.iter().enumerate().min_by_key(|(_, q)| d(q)).map_or(0, |(i, _)| i as u8)
            })
        })
        .collect()
}

/// LZW for GIF (variable code width, a clear code when the table fills), packed least significant bit first.
fn lzw(data: &[u8], min_code: u8) -> Vec<u8> {
    let clear = 1u32 << min_code;
    let eoi = clear + 1;
    let mut size = u32::from(min_code) + 1;
    let mut max_code = eoi;
    let mut table: HashMap<(u32, u8), u32> = HashMap::new();
    let mut out = Vec::new();
    let (mut acc, mut bits) = (0u64, 0u32);
    let mut put = |code: u32, size: u32, out: &mut Vec<u8>| {
        acc |= u64::from(code) << bits;
        bits += size;
        while bits >= 8 {
            out.push((acc & 0xFF) as u8);
            acc >>= 8;
            bits -= 8;
        }
    };
    put(clear, size, &mut out);
    let mut cur: Option<u32> = None;
    for &b in data {
        let Some(c) = cur else {
            cur = Some(u32::from(b));
            continue;
        };
        if let Some(&next) = table.get(&(c, b)) {
            cur = Some(next);
            continue;
        }
        put(c, size, &mut out);
        max_code += 1;
        table.insert((c, b), max_code);
        if max_code >= (1 << size) {
            size += 1;
        }
        if max_code == 4095 {
            put(clear, size, &mut out);
            table.clear();
            size = u32::from(min_code) + 1;
            max_code = eoi;
        }
        cur = Some(u32::from(b));
    }
    if let Some(c) = cur {
        put(c, size, &mut out);
    }
    put(eoi, size, &mut out);
    if bits > 0 {
        out.push((acc & 0xFF) as u8);
    }
    out
}

/// Writes the animation: `frames` are RGB pictures of `w` x `h`, shown `delay_cs` hundredths of a second each.
pub struct Writer {
    out: Vec<u8>,
    pal: Vec<[u8; 3]>,
    cache: HashMap<[u8; 3], u8>,
    w: u16,
    h: u16,
    delay_cs: u16,
}

impl Writer {
    pub fn new(w: u32, h: u32, pal: Vec<[u8; 3]>, delay_cs: u16) -> Writer {
        let (w, h) = (w.min(65535) as u16, h.min(65535) as u16);
        let mut out = b"GIF89a".to_vec();
        out.extend(w.to_le_bytes());
        out.extend(h.to_le_bytes());
        // A global table of 256 entries (size field 7), background colour 0 (the paper).
        out.extend([0xF7, 0, 0]);
        for i in 0..256 {
            out.extend(pal.get(i).copied().unwrap_or([0, 0, 0]));
        }
        // NETSCAPE2.0: loop forever.
        out.extend([0x21, 0xFF, 0x0B]);
        out.extend(b"NETSCAPE2.0");
        out.extend([0x03, 0x01, 0x00, 0x00, 0x00]);
        Writer { out, pal, cache: HashMap::new(), w, h, delay_cs }
    }

    pub fn frame(&mut self, rgb: &[u8]) {
        // Graphic control: disposal 2 (restore to background), the delay, no transparency.
        self.out.extend([0x21, 0xF9, 0x04, 0x08]);
        self.out.extend(self.delay_cs.to_le_bytes());
        self.out.extend([0x00, 0x00]);
        // The image: the whole canvas, no local table, not interlaced.
        self.out.push(0x2C);
        self.out.extend([0, 0, 0, 0]);
        self.out.extend(self.w.to_le_bytes());
        self.out.extend(self.h.to_le_bytes());
        self.out.push(0);
        let pixels = indexed(rgb, &self.pal, &mut self.cache);
        self.out.push(8);
        for block in lzw(&pixels, 8).chunks(255) {
            self.out.push(block.len() as u8);
            self.out.extend(block);
        }
        self.out.push(0);
    }

    pub fn finish(mut self) -> Vec<u8> {
        self.out.push(0x3B);
        self.out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A GIF decoder's LZW, enough to read back what `lzw` wrote.
    fn unlzw(bytes: &[u8], min_code: u8) -> Vec<u8> {
        let clear = 1usize << min_code;
        let eoi = clear + 1;
        let (mut pos, mut size) = (0usize, usize::from(min_code) + 1);
        let read = |pos: &mut usize, size: usize| -> usize {
            let mut v = 0usize;
            for i in 0..size {
                let bit = (bytes[(*pos + i) / 8] >> ((*pos + i) % 8)) & 1;
                v |= usize::from(bit) << i;
            }
            *pos += size;
            v
        };
        let mut dict: Vec<Vec<u8>> = Vec::new();
        let reset = |dict: &mut Vec<Vec<u8>>| {
            dict.clear();
            dict.extend((0..clear).map(|i| vec![i as u8]));
            dict.push(Vec::new());
            dict.push(Vec::new());
        };
        reset(&mut dict);
        let mut out = Vec::new();
        let mut prev: Option<Vec<u8>> = None;
        loop {
            let code = read(&mut pos, size);
            if code == clear {
                reset(&mut dict);
                size = usize::from(min_code) + 1;
                prev = None;
                continue;
            }
            if code == eoi {
                break;
            }
            let entry = if code < dict.len() {
                dict[code].clone()
            } else {
                let mut e = prev.clone().unwrap();
                e.push(e[0]);
                e
            };
            out.extend(&entry);
            if let Some(mut p) = prev {
                p.push(entry[0]);
                dict.push(p);
                if dict.len() == (1 << size) && size < 12 {
                    size += 1;
                }
            }
            prev = Some(entry);
        }
        out
    }

    #[test]
    fn lzw_round_trips() {
        let mut data: Vec<u8> = (0..20000u32).map(|i| ((i * 7919) % 13) as u8).collect();
        data.extend(std::iter::repeat_n(3u8, 30000));
        data.extend((0..30000u32).map(|i| (i % 256) as u8));
        assert_eq!(unlzw(&lzw(&data, 8), 8), data);
    }

    #[test]
    fn palette_ramps() {
        let p = palette([255, 252, 240], &[[0, 0, 255], [255, 0, 0]]);
        assert_eq!(p[0], [255, 252, 240]);
        assert!(p.contains(&[0, 0, 255]) && p.contains(&[255, 0, 0]) && p.len() <= 256);
    }
}
