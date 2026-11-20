//! A baseline JPEG decoder that reproduces libjpeg-turbo's output (the decoder
//! inside Pillow 12.3's wheel, libjpeg-turbo with the 6b API) byte for byte.
//!
//! Entropy decoding is lossless, so any correct Huffman decoder yields the same
//! coefficients. The pixels then depend on three choices, each ported here from
//! libjpeg-turbo's C (its NEON paths are bit-exact with that C by design and by
//! its own test suite):
//!
//! * the IDCT: `jpeg_idct_islow` (`jidctint.c`, JDCT_ISLOW, the default),
//!   13-bit constants, its range-limit table;
//! * chroma upsampling: "fancy" triangle filters (`jdsample.c`
//!   `h2v1_fancy_upsample`, `h1v2_fancy_upsample`, `h2v2_fancy_upsample`,
//!   with plain replication where libjpeg falls back to it), the first and last
//!   sample rows duplicated as context (`jdmainct.c`);
//! * YCbCr -> RGB: `jdcolor.c`'s 16-bit fixed-point tables.
//!
//! The off-the-shelf Rust decoders differ: `zune-jpeg` 0.5 was measured at up
//! to 4 levels per RGB channel against Pillow on the owner's photos (its IDCT,
//! upsampling and colour constants all differ), which is why this exists.
//!
//! Scope: 8-bit baseline / extended sequential / progressive Huffman (SOF0,
//! SOF1, SOF2), 1 or 3 components, any integer sampling ratio, restart
//! markers, multi-scan files. Arithmetic coding, lossless, 12-bit, and
//! CMYK/YCCK are refused with an error, never decoded approximately.

const NATURAL: [usize; 64] = [
    0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40, 48, 41, 34, 27, 20, 13, 6, 7, 14,
    21, 28, 35, 42, 49, 56, 57, 50, 43, 36, 29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53,
    60, 61, 54, 47, 55, 62, 63,
];

/// A decoded JPEG: `L` (1 band) or `RGB` (3 bands), interleaved.
pub struct Jpeg {
    pub w: usize,
    pub h: usize,
    pub bands: usize,
    pub pixels: Vec<u8>,
    /// the first APP1 "Exif\0\0" payload (with the prefix), as Pillow's `info["exif"]`
    pub exif: Option<Vec<u8>>,
    /// APP1 XMP packet, as Pillow's `info["xmp"]`
    pub xmp: Option<Vec<u8>>,
}

#[derive(Clone, Default)]
struct Huff {
    /// (code length, symbol) for every code of length <= LOOKUP_BITS, by prefix
    lookup: Vec<(u8, u8)>,
    maxcode: [i32; 18],
    valoffset: [i32; 18],
    vals: Vec<u8>,
}

const LOOKUP_BITS: u32 = 9;

impl Huff {
    fn new(counts: &[u8; 16], vals: Vec<u8>) -> Result<Huff, String> {
        let mut h = Huff { lookup: vec![(0, 0); 1 << LOOKUP_BITS], maxcode: [-1; 18], valoffset: [0; 18], vals };
        let mut code: i32 = 0;
        let mut k: usize = 0;
        for l in 1..=16usize {
            let n = counts[l - 1] as usize;
            if n > 0 {
                h.valoffset[l] = k as i32 - code;
                for _ in 0..n {
                    if l as u32 <= LOOKUP_BITS {
                        let shift = LOOKUP_BITS - l as u32;
                        let base = (code as usize) << shift;
                        for e in base..base + (1usize << shift) {
                            h.lookup[e] = (l as u8, h.vals[k]);
                        }
                    }
                    code += 1;
                    k += 1;
                }
                h.maxcode[l] = code - 1;
            }
            if code > (1i32 << l) {
                return Err("JPEG: bad Huffman table".into());
            }
            code <<= 1;
        }
        h.maxcode[17] = i32::MAX;
        if k > h.vals.len() {
            return Err("JPEG: bad Huffman table".into());
        }
        Ok(h)
    }
}

struct Bits<'a> {
    d: &'a [u8],
    pos: usize,
    acc: u64,
    n: u32,
    /// a marker was reached: feed zeros (libjpeg does the same)
    hit_marker: bool,
}

impl<'a> Bits<'a> {
    fn fill(&mut self) {
        while self.n <= 56 {
            let mut b = 0u8;
            if !self.hit_marker && self.pos < self.d.len() {
                b = self.d[self.pos];
                if b == 0xFF {
                    let nx = self.d.get(self.pos + 1).copied().unwrap_or(0xD9);
                    if nx == 0x00 {
                        self.pos += 2;
                    } else if nx == 0xFF {
                        // fill bytes before a marker
                        self.pos += 1;
                        continue;
                    } else {
                        self.hit_marker = true;
                        b = 0;
                    }
                } else {
                    self.pos += 1;
                }
            }
            self.acc |= (b as u64) << (56 - self.n);
            self.n += 8;
        }
    }
    #[inline]
    fn peek(&mut self, k: u32) -> u32 {
        if self.n < k {
            self.fill();
        }
        (self.acc >> (64 - k)) as u32
    }
    #[inline]
    fn skip(&mut self, k: u32) {
        self.acc <<= k;
        self.n -= k;
    }
    #[inline]
    fn get(&mut self, k: u32) -> u32 {
        if k == 0 {
            return 0;
        }
        let v = self.peek(k);
        self.skip(k);
        v
    }
    fn decode(&mut self, h: &Huff) -> Result<u8, String> {
        let p = self.peek(LOOKUP_BITS) as usize;
        let (l, s) = h.lookup[p];
        if l > 0 {
            self.skip(l as u32);
            return Ok(s);
        }
        let mut l = LOOKUP_BITS as usize + 1;
        let mut code = self.get(l as u32) as i32;
        while code > h.maxcode[l] {
            code = (code << 1) | self.get(1) as i32;
            l += 1;
            if l > 16 {
                return Err("JPEG: corrupt data (bad Huffman code)".into());
            }
        }
        let idx = (code + h.valoffset[l]) as usize;
        h.vals.get(idx).copied().ok_or_else(|| "JPEG: corrupt data".to_string())
    }
    /// `HUFF_EXTEND` of the next `s` bits
    #[inline]
    fn receive_extend(&mut self, s: u32) -> i32 {
        if s == 0 {
            return 0;
        }
        let v = self.get(s) as i32;
        if v < (1 << (s - 1)) {
            v - (1 << s) + 1
        } else {
            v
        }
    }
    /// at a restart: drop the partial byte, consume RSTn
    fn restart(&mut self) {
        self.acc = 0;
        self.n = 0;
        self.hit_marker = false;
        while self.pos + 1 < self.d.len() {
            if self.d[self.pos] == 0xFF && (0xD0..=0xD7).contains(&self.d[self.pos + 1]) {
                self.pos += 2;
                return;
            }
            if self.d[self.pos] == 0xFF && self.d[self.pos + 1] != 0x00 && self.d[self.pos + 1] != 0xFF {
                return; // some other marker: leave it for the parser
            }
            self.pos += 1;
        }
    }
}

struct Comp {
    id: u8,
    h: usize,
    v: usize,
    tq: usize,
    /// downsampled size (libjpeg's downsampled_width / height)
    dw: usize,
    dh: usize,
    /// blocks stored (MCU-padded)
    bw: usize,
    bh: usize,
    coefs: Vec<i16>,
    quant: Option<[u16; 64]>,
}

fn be16(d: &[u8], i: usize) -> Result<usize, String> {
    if i + 1 >= d.len() {
        return Err("JPEG: truncated".into());
    }
    Ok(((d[i] as usize) << 8) | d[i + 1] as usize)
}

pub fn decode(d: &[u8]) -> Result<Jpeg, String> {
    if d.len() < 4 || d[0] != 0xFF || d[1] != 0xD8 {
        return Err("not a JPEG".into());
    }
    let mut pos = 2;
    let mut qt: [Option<[u16; 64]>; 4] = [None; 4];
    let mut dc: [Option<Huff>; 4] = Default::default();
    let mut ac: [Option<Huff>; 4] = Default::default();
    let mut comps: Vec<Comp> = Vec::new();
    let (mut w, mut h, mut hmax, mut vmax) = (0usize, 0usize, 1usize, 1usize);
    let mut restart_interval = 0usize;
    let (mut exif, mut xmp) = (None, None);
    let (mut saw_jfif, mut adobe_transform): (bool, Option<u8>) = (false, None);
    let mut frame_seen = false;
    let mut progressive = false;

    loop {
        // find the next marker
        while pos < d.len() && d[pos] != 0xFF {
            pos += 1;
        }
        while pos < d.len() && d[pos] == 0xFF {
            pos += 1;
        }
        if pos >= d.len() {
            if frame_seen {
                break; // missing EOI: libjpeg warns and finishes
            }
            return Err("JPEG: no image".into());
        }
        let m = d[pos];
        pos += 1;
        match m {
            0xD8 | 0x01 | 0xD0..=0xD7 => continue,
            0xD9 => break,
            _ => {}
        }
        let len = be16(d, pos)?;
        if len < 2 || pos + len > d.len() {
            return Err("JPEG: bad segment length".into());
        }
        let seg = &d[pos + 2..pos + len];
        pos += len;
        match m {
            0xE0 => {
                if seg.starts_with(b"JFIF\0") {
                    saw_jfif = true;
                }
            }
            0xE1 => {
                if seg.starts_with(b"Exif\0\0") {
                    if exif.is_none() {
                        exif = Some(seg.to_vec());
                    }
                } else if let Some(rest) = seg.strip_prefix(b"http://ns.adobe.com/xap/1.0/\0") {
                    xmp = Some(rest.to_vec());
                }
            }
            0xEE => {
                if seg.len() >= 12 && seg.starts_with(b"Adobe") {
                    adobe_transform = Some(seg[11]);
                }
            }
            0xDB => {
                let mut i = 0;
                while i < seg.len() {
                    let (pq, tq) = (seg[i] >> 4, (seg[i] & 15) as usize);
                    i += 1;
                    if tq > 3 {
                        return Err("JPEG: bad DQT".into());
                    }
                    let mut t = [0u16; 64];
                    for &nat in NATURAL.iter() {
                        let v = if pq == 0 {
                            let v = *seg.get(i).ok_or("JPEG: bad DQT")? as u16;
                            i += 1;
                            v
                        } else {
                            let v = be16(seg, i)? as u16;
                            i += 2;
                            v
                        };
                        t[nat] = v;
                    }
                    qt[tq] = Some(t);
                }
            }
            0xC4 => {
                let mut i = 0;
                while i < seg.len() {
                    let (tc, th) = (seg[i] >> 4, (seg[i] & 15) as usize);
                    if th > 3 || i + 17 > seg.len() {
                        return Err("JPEG: bad DHT".into());
                    }
                    let mut counts = [0u8; 16];
                    counts.copy_from_slice(&seg[i + 1..i + 17]);
                    let n: usize = counts.iter().map(|&c| c as usize).sum();
                    i += 17;
                    if i + n > seg.len() {
                        return Err("JPEG: bad DHT".into());
                    }
                    let t = Huff::new(&counts, seg[i..i + n].to_vec())?;
                    i += n;
                    if tc == 0 { dc[th] = Some(t) } else { ac[th] = Some(t) }
                }
            }
            0xDD => restart_interval = be16(seg, 0)?,
            0xC0..=0xC2 => {
                progressive = m == 0xC2;
                if seg.len() < 6 || seg[0] != 8 {
                    return Err("JPEG: only 8-bit precision is ported".into());
                }
                h = be16(seg, 1)?;
                w = be16(seg, 3)?;
                let nc = seg[5] as usize;
                if w == 0 || h == 0 || !(nc == 1 || nc == 3) || seg.len() < 6 + 3 * nc {
                    return Err(format!("JPEG: {nc} components / {w}x{h} not ported"));
                }
                for c in 0..nc {
                    let b = &seg[6 + 3 * c..9 + 3 * c];
                    let (hs, vs) = ((b[1] >> 4) as usize, (b[1] & 15) as usize);
                    if !(1..=4).contains(&hs) || !(1..=4).contains(&vs) || b[2] > 3 {
                        return Err("JPEG: bad sampling factors".into());
                    }
                    comps.push(Comp { id: b[0], h: hs, v: vs, tq: b[2] as usize, dw: 0, dh: 0, bw: 0, bh: 0,
                                      coefs: Vec::new(), quant: None });
                }
                hmax = comps.iter().map(|c| c.h).max().unwrap();
                vmax = comps.iter().map(|c| c.v).max().unwrap();
                let mcux = w.div_ceil(8 * hmax);
                let mcuy = h.div_ceil(8 * vmax);
                for c in comps.iter_mut() {
                    c.dw = (w * c.h).div_ceil(hmax);
                    c.dh = (h * c.v).div_ceil(vmax);
                    c.bw = mcux * c.h;
                    c.bh = mcuy * c.v;
                    c.coefs = vec![0i16; c.bw * c.bh * 64];
                }
                frame_seen = true;
            }
            0xC3 | 0xC5..=0xC7 | 0xC9..=0xCB | 0xCD..=0xCF => {
                return Err("JPEG: lossless / hierarchical / arithmetic coding is not ported".into());
            }
            0xDA => {
                if !frame_seen {
                    return Err("JPEG: scan before frame".into());
                }
                let ns = seg[0] as usize;
                let mut sc: Vec<(usize, usize, usize)> = Vec::new(); // (comp idx, td, ta)
                for k in 0..ns {
                    let (cid, t) = (seg[1 + 2 * k], seg[2 + 2 * k]);
                    let ci = comps.iter().position(|c| c.id == cid).ok_or("JPEG: bad scan component")?;
                    sc.push((ci, (t >> 4) as usize, (t & 15) as usize));
                }
                for &(ci, _, _) in &sc {
                    if comps[ci].quant.is_none() {
                        // libjpeg latches each component's table at its first scan
                        comps[ci].quant = Some(qt[comps[ci].tq].ok_or("JPEG: missing quantization table")?);
                    }
                }
                let tail = seg.get(1 + 2 * ns..4 + 2 * ns).ok_or("JPEG: bad SOS")?;
                let sp = ScanSpec { progressive, ss: tail[0] as usize, se: tail[1] as usize,
                                    ah: (tail[2] >> 4) as u32, al: (tail[2] & 15) as u32 };
                if progressive && (sp.se > 63 || sp.ss > sp.se || (sp.ss > 0 && ns != 1) || sp.al > 13) {
                    return Err("JPEG: bad progression parameters".into());
                }
                pos = decode_scan(d, pos, &mut comps, &sc, sp, &dc, &ac, restart_interval, hmax, vmax, w, h)?;
            }
            _ => {} // other APPn, COM, DNL...
        }
    }
    if !frame_seen {
        return Err("JPEG: no frame".into());
    }

    // colour space (jdapimin.c default_decompress_parms)
    let rgb_direct = comps.len() == 3 && if saw_jfif {
        false
    } else if let Some(t) = adobe_transform {
        t == 0
    } else {
        comps[0].id == b'R' && comps[1].id == b'G' && comps[2].id == b'B'
    };

    // IDCT + upsampling to full planes (w x h)
    let mut planes: Vec<Vec<u8>> = Vec::with_capacity(comps.len());
    for c in &comps {
        let q = c.quant.ok_or("JPEG: component never scanned")?;
        let pw = c.bw * 8;
        let mut plane = vec![0u8; pw * c.bh * 8];
        for by in 0..c.bh {
            for bx in 0..c.bw {
                let blk = &c.coefs[(by * c.bw + bx) * 64..(by * c.bw + bx + 1) * 64];
                idct_islow(blk, &q, &mut plane, pw, by * 8, bx * 8);
            }
        }
        planes.push(upsample(&plane, pw, c, hmax / c.h, vmax / c.v, hmax % c.h + vmax % c.v != 0, w, h)?);
    }

    let pixels = if comps.len() == 1 {
        planes.swap_remove(0)
    } else if rgb_direct {
        let mut out = Vec::with_capacity(w * h * 3);
        for i in 0..w * h {
            out.extend_from_slice(&[planes[0][i], planes[1][i], planes[2][i]]);
        }
        out
    } else {
        ycc_to_rgb(&planes[0], &planes[1], &planes[2])
    };
    Ok(Jpeg { w, h, bands: if comps.len() == 1 { 1 } else { 3 }, pixels, exif, xmp })
}

/// Scan parameters: spectral selection and successive approximation (all
/// zero / 63 for a sequential scan).
#[derive(Clone, Copy)]
struct ScanSpec {
    progressive: bool,
    ss: usize,
    se: usize,
    ah: u32,
    al: u32,
}

/// One block of one scan, in place (`jdhuff.c` decode_mcu / `jdphuff.c`
/// decode_mcu_DC_first, _DC_refine, _AC_first, _AC_refine).
fn decode_block(bits: &mut Bits, sp: ScanSpec, dct: Option<&Huff>, act: Option<&Huff>, pred: &mut i32,
                eobrun: &mut u32, out: &mut [i16]) -> Result<(), String> {
    let missing = || "JPEG: missing Huffman table".to_string();
    if !sp.progressive || (sp.ss == 0 && sp.ah == 0) {
        let s = bits.decode(dct.ok_or_else(missing)?)? as u32;
        if s > 16 {
            return Err("JPEG: corrupt DC".into());
        }
        let diff = bits.receive_extend(s);
        let v = pred.checked_add(diff).ok_or("JPEG: bad DCT coefficient")?;
        *pred = v;
        if sp.progressive {
            out[0] = (v << sp.al) as i16;
            return Ok(());
        }
        out[0] = v as i16; // (JCOEF)s
        let act = act.ok_or_else(missing)?;
        let mut i = 1;
        while i < 64 {
            let rs = bits.decode(act)?;
            let (r, s) = ((rs >> 4) as usize, (rs & 15) as u32);
            if s == 0 {
                if r == 15 {
                    i += 16;
                    continue;
                }
                break;
            }
            i += r;
            if i > 63 {
                break; // corrupt: libjpeg clamps through its natural-order table
            }
            out[NATURAL[i]] = bits.receive_extend(s) as i16;
            i += 1;
        }
        return Ok(());
    }
    if sp.ss == 0 {
        // DC refinement: one bit
        if bits.get(1) != 0 {
            out[0] |= (1i32 << sp.al) as i16;
        }
        return Ok(());
    }
    let act = act.ok_or_else(missing)?;
    if sp.ah == 0 {
        // AC first pass
        if *eobrun > 0 {
            *eobrun -= 1;
            return Ok(());
        }
        let mut k = sp.ss;
        while k <= sp.se {
            let rs = bits.decode(act)?;
            let (r, s) = ((rs >> 4) as usize, (rs & 15) as u32);
            if s != 0 {
                k += r;
                if k > 63 {
                    break;
                }
                out[NATURAL[k]] = ((bits.receive_extend(s)) << sp.al) as i16;
            } else if r == 15 {
                k += 15;
            } else {
                *eobrun = 1 << r;
                if r > 0 {
                    *eobrun += bits.get(r as u32);
                }
                *eobrun -= 1;
                break;
            }
            k += 1;
        }
        return Ok(());
    }
    // AC refinement
    let p1: i32 = 1 << sp.al;
    let m1: i32 = -1 << sp.al;
    let refine = |c: &mut i16, bits: &mut Bits| {
        if bits.get(1) != 0 && (*c as i32 & p1) == 0 {
            *c = (*c as i32 + if *c >= 0 { p1 } else { m1 }) as i16;
        }
    };
    let mut k = sp.ss;
    if *eobrun == 0 {
        while k <= sp.se {
            let rs = bits.decode(act)?;
            let (mut r, s0) = ((rs >> 4) as i32, (rs & 15) as u32);
            let mut s = 0i32;
            if s0 != 0 {
                s = if bits.get(1) != 0 { p1 } else { m1 };
            } else if r != 15 {
                *eobrun = 1 << r;
                if r > 0 {
                    *eobrun += bits.get(r as u32);
                }
                break;
            }
            while k <= sp.se {
                let c = &mut out[NATURAL[k]];
                if *c != 0 {
                    refine(c, bits);
                } else {
                    r -= 1;
                    if r < 0 {
                        break;
                    }
                }
                k += 1;
            }
            if s != 0 && k <= 63 {
                out[NATURAL[k]] = s as i16;
            }
            k += 1;
        }
    }
    if *eobrun > 0 {
        while k <= sp.se {
            let c = &mut out[NATURAL[k]];
            if *c != 0 {
                refine(c, bits);
            }
            k += 1;
        }
        *eobrun -= 1;
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
fn decode_scan(d: &[u8], pos: usize, comps: &mut [Comp], sc: &[(usize, usize, usize)], sp: ScanSpec,
               dc: &[Option<Huff>; 4], ac: &[Option<Huff>; 4], ri: usize, hmax: usize, vmax: usize, w: usize,
               h: usize) -> Result<usize, String> {
    let mut bits = Bits { d, pos, acc: 0, n: 0, hit_marker: false };
    let mut pred = vec![0i32; sc.len()];
    let mut eobrun = 0u32;
    let tables: Vec<(Option<&Huff>, Option<&Huff>)> =
        sc.iter().map(|&(_, td, ta)| (dc[td].as_ref(), ac[ta].as_ref())).collect();
    let (units_x, units_y, interleaved) = if sc.len() == 1 {
        let c = &comps[sc[0].0];
        (c.dw.div_ceil(8), c.dh.div_ceil(8), false)
    } else {
        (w.div_ceil(8 * hmax), h.div_ceil(8 * vmax), true)
    };
    let total = units_x * units_y;
    for u in 0..total {
        if ri > 0 && u > 0 && u % ri == 0 {
            bits.restart();
            pred.iter_mut().for_each(|p| *p = 0);
            eobrun = 0;
        }
        let (ux, uy) = (u % units_x, u / units_x);
        if interleaved {
            for (k, &(ci, _, _)) in sc.iter().enumerate() {
                let (ch, cv, cbw) = (comps[ci].h, comps[ci].v, comps[ci].bw);
                for yy in 0..cv {
                    for xx in 0..ch {
                        let (bx, by) = (ux * ch + xx, uy * cv + yy);
                        let o = (by * cbw + bx) * 64;
                        decode_block(&mut bits, sp, tables[k].0, tables[k].1, &mut pred[k], &mut eobrun,
                                     &mut comps[ci].coefs[o..o + 64])?;
                    }
                }
            }
        } else {
            let ci = sc[0].0;
            let o = (uy * comps[ci].bw + ux) * 64;
            decode_block(&mut bits, sp, tables[0].0, tables[0].1, &mut pred[0], &mut eobrun,
                         &mut comps[ci].coefs[o..o + 64])?;
        }
    }
    // resume parsing after the entropy-coded data
    let mut p = bits.pos;
    while p + 1 < d.len() && !(d[p] == 0xFF && d[p + 1] != 0x00 && !(0xD0..=0xD7).contains(&d[p + 1])) {
        p += 1;
    }
    Ok(p)
}

// --- jidctint.c: jpeg_idct_islow ---------------------------------------------

const CONST_BITS: i64 = 13;
const PASS1_BITS: i64 = 2;
const FIX_0_298631336: i64 = 2446;
const FIX_0_390180644: i64 = 3196;
const FIX_0_541196100: i64 = 4433;
const FIX_0_765366865: i64 = 6270;
const FIX_0_899976223: i64 = 7373;
const FIX_1_175875602: i64 = 9633;
const FIX_1_501321110: i64 = 12299;
const FIX_1_847759065: i64 = 15137;
const FIX_1_961570560: i64 = 16069;
const FIX_2_053119869: i64 = 16819;
const FIX_2_562915447: i64 = 20995;
const FIX_3_072711026: i64 = 25172;

#[inline(always)]
fn descale(x: i64, n: i64) -> i64 {
    (x + (1 << (n - 1))) >> n
}

/// `IDCT_range_limit(cinfo)[x & RANGE_MASK]` (jdmaster.c's table, 8-bit).
#[inline(always)]
fn range_limit_idct(x: i64) -> u8 {
    let i = (x & 1023) as i32;
    if i < 128 {
        (i + 128) as u8
    } else if i < 512 {
        255
    } else if i < 896 {
        0
    } else {
        (i - 896) as u8
    }
}

/// The 1-D even/odd butterflies shared by both passes: returns
/// (tmp10, tmp11, tmp12, tmp13, tmp0, tmp1, tmp2, tmp3).
#[inline(always)]
fn butterfly(v: [i64; 8]) -> [i64; 8] {
    let (z2, z3) = (v[2], v[6]);
    let z1 = (z2 + z3) * FIX_0_541196100;
    let tmp2 = z1 + z3 * -FIX_1_847759065;
    let tmp3 = z1 + z2 * FIX_0_765366865;
    let tmp0 = (v[0] + v[4]) << CONST_BITS;
    let tmp1 = (v[0] - v[4]) << CONST_BITS;
    let (tmp10, tmp13, tmp11, tmp12) = (tmp0 + tmp3, tmp0 - tmp3, tmp1 + tmp2, tmp1 - tmp2);

    let (mut t0, mut t1, mut t2, mut t3) = (v[7], v[5], v[3], v[1]);
    let z1 = t0 + t3;
    let z2 = t1 + t2;
    let z3 = t0 + t2;
    let z4 = t1 + t3;
    let z5 = (z3 + z4) * FIX_1_175875602;
    t0 *= FIX_0_298631336;
    t1 *= FIX_2_053119869;
    t2 *= FIX_3_072711026;
    t3 *= FIX_1_501321110;
    let z1 = z1 * -FIX_0_899976223;
    let z2 = z2 * -FIX_2_562915447;
    let z3 = z3 * -FIX_1_961570560 + z5;
    let z4 = z4 * -FIX_0_390180644 + z5;
    t0 += z1 + z3;
    t1 += z2 + z4;
    t2 += z2 + z3;
    t3 += z1 + z4;
    [tmp10, tmp11, tmp12, tmp13, t0, t1, t2, t3]
}

fn idct_islow(coef: &[i16], q: &[u16; 64], out: &mut [u8], stride: usize, y0: usize, x0: usize) {
    let mut ws = [0i64; 64];
    for c in 0..8 {
        let deq = |r: usize| coef[r * 8 + c] as i64 * q[r * 8 + c] as i64;
        if (1..8).all(|r| coef[r * 8 + c] == 0) {
            let dcval = (deq(0) << PASS1_BITS) as i32 as i64;
            for r in 0..8 {
                ws[r * 8 + c] = dcval;
            }
            continue;
        }
        let v = [deq(0), deq(1), deq(2), deq(3), deq(4), deq(5), deq(6), deq(7)];
        let [t10, t11, t12, t13, t0, t1, t2, t3] = butterfly(v);
        let s = CONST_BITS - PASS1_BITS;
        ws[c] = descale(t10 + t3, s) as i32 as i64;
        ws[7 * 8 + c] = descale(t10 - t3, s) as i32 as i64;
        ws[8 + c] = descale(t11 + t2, s) as i32 as i64;
        ws[6 * 8 + c] = descale(t11 - t2, s) as i32 as i64;
        ws[2 * 8 + c] = descale(t12 + t1, s) as i32 as i64;
        ws[5 * 8 + c] = descale(t12 - t1, s) as i32 as i64;
        ws[3 * 8 + c] = descale(t13 + t0, s) as i32 as i64;
        ws[4 * 8 + c] = descale(t13 - t0, s) as i32 as i64;
    }
    for r in 0..8 {
        let row = &ws[r * 8..r * 8 + 8];
        let o = (y0 + r) * stride + x0;
        if row[1..].iter().all(|&v| v == 0) {
            let dc = range_limit_idct(descale(row[0], PASS1_BITS + 3));
            out[o..o + 8].fill(dc);
            continue;
        }
        let v = [row[0], row[1], row[2], row[3], row[4], row[5], row[6], row[7]];
        let [t10, t11, t12, t13, t0, t1, t2, t3] = butterfly(v);
        let s = CONST_BITS + PASS1_BITS + 3;
        out[o] = range_limit_idct(descale(t10 + t3, s));
        out[o + 7] = range_limit_idct(descale(t10 - t3, s));
        out[o + 1] = range_limit_idct(descale(t11 + t2, s));
        out[o + 6] = range_limit_idct(descale(t11 - t2, s));
        out[o + 2] = range_limit_idct(descale(t12 + t1, s));
        out[o + 5] = range_limit_idct(descale(t12 - t1, s));
        out[o + 3] = range_limit_idct(descale(t13 + t0, s));
        out[o + 4] = range_limit_idct(descale(t13 - t0, s));
    }
}

// --- jdsample.c ---------------------------------------------------------------

/// Upsample one component's IDCT plane (`stride` wide) to the full `w x h`.
#[allow(clippy::too_many_arguments)]
fn upsample(p: &[u8], stride: usize, c: &Comp, he: usize, ve: usize, fractional: bool, w: usize, h: usize)
            -> Result<Vec<u8>, String> {
    if fractional {
        return Err("JPEG: fractional sampling not implemented".into());
    }
    let (dw, dh) = (c.dw, c.dh);
    // rows outside the real ones are context copies of the first / last (jdmainct.c)
    let row = |r: isize| -> &[u8] {
        let r = r.clamp(0, dh as isize - 1) as usize;
        &p[r * stride..r * stride + stride]
    };
    let ow = dw * he; // libjpeg's upsampled row length (>= w)
    let mut full = vec![0u8; ow * dh * ve];
    match (he, ve) {
        (1, 1) => {
            for y in 0..dh {
                full[y * ow..y * ow + dw].copy_from_slice(&row(y as isize)[..dw]);
            }
        }
        (2, 1) if dw > 2 => {
            for y in 0..dh {
                h2v1_fancy(&row(y as isize)[..dw], &mut full[y * ow..(y + 1) * ow]);
            }
        }
        (1, 2) => {
            for r in 0..dh {
                for v in 0..2 {
                    let (other, bias) = if v == 0 { (row(r as isize - 1), 1) } else { (row(r as isize + 1), 2) };
                    let cur = row(r as isize);
                    let o = &mut full[(2 * r + v) * ow..(2 * r + v + 1) * ow];
                    for x in 0..dw {
                        o[x] = ((cur[x] as i32 * 3 + other[x] as i32 + bias) >> 2) as u8;
                    }
                }
            }
        }
        (2, 2) if dw > 2 => {
            for r in 0..dh {
                for v in 0..2 {
                    let other = if v == 0 { row(r as isize - 1) } else { row(r as isize + 1) };
                    let cur = row(r as isize);
                    h2v2_fancy(cur, other, dw, &mut full[(2 * r + v) * ow..(2 * r + v + 1) * ow]);
                }
            }
        }
        _ => {
            // h2v1_upsample / h2v2_upsample / int_upsample: replication
            for y in 0..dh {
                let src = row(y as isize);
                for v in 0..ve {
                    let o = &mut full[(y * ve + v) * ow..(y * ve + v + 1) * ow];
                    for x in 0..dw {
                        o[x * he..x * he + he].fill(src[x]);
                    }
                }
            }
        }
    }
    // crop to the image
    let mut out = Vec::with_capacity(w * h);
    for y in 0..h {
        out.extend_from_slice(&full[y * ow..y * ow + w]);
    }
    Ok(out)
}

fn h2v1_fancy(inp: &[u8], out: &mut [u8]) {
    let n = inp.len();
    let iv = |i: usize| inp[i] as i32;
    out[0] = inp[0];
    out[1] = ((iv(0) * 3 + iv(1) + 2) >> 2) as u8;
    for i in 1..n - 1 {
        let v = iv(i) * 3;
        out[2 * i] = ((v + iv(i - 1) + 1) >> 2) as u8;
        out[2 * i + 1] = ((v + iv(i + 1) + 2) >> 2) as u8;
    }
    out[2 * n - 2] = ((iv(n - 1) * 3 + iv(n - 2) + 1) >> 2) as u8;
    out[2 * n - 1] = inp[n - 1];
}

fn h2v2_fancy(cur: &[u8], other: &[u8], dw: usize, out: &mut [u8]) {
    let cs = |i: usize| cur[i] as i32 * 3 + other[i] as i32;
    let mut this = cs(0);
    let mut next = cs(1);
    out[0] = ((this * 4 + 8) >> 4) as u8;
    out[1] = ((this * 3 + next + 7) >> 4) as u8;
    let mut last = this;
    this = next;
    for i in 2..dw {
        next = cs(i);
        out[2 * i - 2] = ((this * 3 + last + 8) >> 4) as u8;
        out[2 * i - 1] = ((this * 3 + next + 7) >> 4) as u8;
        last = this;
        this = next;
    }
    out[2 * dw - 2] = ((this * 3 + last + 8) >> 4) as u8;
    out[2 * dw - 1] = ((this * 4 + 7) >> 4) as u8;
}

// --- jdcolor.c ----------------------------------------------------------------

fn ycc_to_rgb(y: &[u8], cb: &[u8], cr: &[u8]) -> Vec<u8> {
    const SCALEBITS: i64 = 16;
    const ONE_HALF: i64 = 1 << (SCALEBITS - 1);
    let fix = |x: f64| (x * 65536.0 + 0.5) as i64;
    let mut cr_r = [0i32; 256];
    let mut cb_b = [0i32; 256];
    let mut cr_g = [0i64; 256];
    let mut cb_g = [0i64; 256];
    for i in 0..256 {
        let x = i as i64 - 128;
        cr_r[i] = ((fix(1.40200) * x + ONE_HALF) >> SCALEBITS) as i32;
        cb_b[i] = ((fix(1.77200) * x + ONE_HALF) >> SCALEBITS) as i32;
        cr_g[i] = -fix(0.71414) * x;
        cb_g[i] = -fix(0.34414) * x + ONE_HALF;
    }
    let lim = |v: i32| v.clamp(0, 255) as u8;
    let mut out = Vec::with_capacity(y.len() * 3);
    for i in 0..y.len() {
        let (yy, b, r) = (y[i] as i32, cb[i] as usize, cr[i] as usize);
        out.push(lim(yy + cr_r[r]));
        out.push(lim(yy + ((cb_g[b] + cr_g[r]) >> SCALEBITS) as i32));
        out.push(lim(yy + cb_b[b]));
    }
    out
}
