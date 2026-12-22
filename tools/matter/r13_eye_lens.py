"""The viewer. What a sheet looks like from a distance, in the corner of the eye, or without glasses.
Order: ink -> linear light -> optics (Gaussian MTF, or a disc for a defocused eye) -> opponent channels -> octave bands, each kept only
where its local contrast passes the threshold for that frequency and eccentricity (after Peli 1990). Above threshold contrast is left alone.
units: mm on the sheet, metres for distance, cycles per degree, dioptres."""
import os
for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"): os.environ.setdefault(_k, "1")
import sys, time
import numpy as np, numba as nb
from scipy import ndimage as nd
from PIL import Image
from between import *
T = "r13-eye"; WORK = OUT / T / "work"; WORK.mkdir(parents=True, exist_ok=True)
def lin(a): a = np.asarray(a, float) / 255; return np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4)
def srgb(l): l = np.clip(l, 0, 1); return (np.where(l <= .0031308, l * 12.92, 1.055 * l ** (1 / 2.4) - .055) * 255 + .5).astype(np.uint8)
def hexlin(c): return lin([int(c[i:i + 2], 16) for i in (1, 3, 5)])
PAPER = hexlin("#FFFCF0")
def light(strokes, size, px=2400): return lin(np.array(draw(strokes, size, px)))
# opponent: luminance, red-green, blue-yellow, all as contrast against white
M = np.array([[.2126, .7152, .0722], [.50, -.50, 0.], [-.25, -.25, .50]]); MI = np.linalg.inv(M)
def threshold(f, ch, ecc=0.):
    """Contrast needed to see a grating of f cycles/degree. Luminance: band-pass, best near 4, gone near 55. Colour: low-pass, gone near 12 (Mullen 1985).
    With eccentricity all frequencies scale by 1 + ecc/E2."""
    m = 1 + ecc / (2.3 if ch == 0 else 1.6); g = f * m
    if ch == 0: s = 2.6 * (.0192 + .114 * g) * np.exp(-(.114 * g) ** 1.1) * 200   # Mannos and Sakrison 1974, scaled to a peak near 200
    else: s = (110 if ch == 1 else 55) * np.exp(-g / (2.55 if ch == 1 else 2.75))
    return 1 / np.maximum(s, 1e-4)
def blur(a, s):
    "Gaussian blur; wide ones are done on a shrunken copy."
    k = int(s / 4)
    if k < 2: return nd.gaussian_filter(a, s, truncate=3.5)
    h, w = a.shape; H, W = -(-h // k) * k, -(-w // k) * k; b = np.pad(a, ((0, H - h), (0, W - w)), mode="edge").reshape(H // k, k, W // k, k).mean((1, 3)); b = nd.gaussian_filter(b, np.sqrt(max(.1, s * s - k * k / 6)) / k, truncate=3.5)
    y = np.clip((np.arange(h) + .5) / k - .5, 0, b.shape[0] - 1.001); x = np.clip((np.arange(w) + .5) / k - .5, 0, b.shape[1] - 1.001); i, j = y.astype(int), x.astype(int); u, v = (y - i)[:, None], (x - j)[None]; i1, j1 = np.minimum(i + 1, b.shape[0] - 1), np.minimum(j + 1, b.shape[1] - 1)
    return (b[i][:, j] * (1 - v) + b[i][:, j1] * v) * (1 - u) + (b[i1][:, j] * (1 - v) + b[i1][:, j1] * v) * u
def disc(a, r):
    "Blur by a disc of radius r px (defocus)."
    if r < .6: return a
    h, w = a.shape[:2]; fy, fx = np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None]; from scipy.special import j1
    q = 2 * np.pi * r * np.hypot(fy, fx); H = np.where(q < 1e-9, 1., 2 * j1(np.maximum(q, 1e-9)) / np.maximum(q, 1e-9)); return np.fft.irfft2(np.fft.rfft2(a, axes=(0, 1)) * H[..., None], s=(h, w), axes=(0, 1))
def see(L, size, dist=1., gaze=None, dioptres=0., pupil=4., pad_mm=40.):
    "Linear light in, linear light out, at the same size. gaze: (x, y) mm, or None for an eye that wanders and sees every place directly."
    h, w = L.shape[:2]; mm = size[0] / w; deg = np.degrees(np.arctan(1 / (dist * 1000)))  # degrees per mm
    a = L.copy(); pad = int(pad_mm / mm); a = np.pad(a, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    if dioptres: a = np.clip(disc(a, pupil * dioptres / 1000 * dist * 1000 / 2 / mm), 0, 1)
    else: a = np.stack([blur(a[..., i], .0075 / deg / mm) for i in range(3)], -1)    # about 1 arcmin wide at half height
    o = a / PAPER @ M.T; H, W = o.shape[:2]
    if gaze is None: ecc = 0.
    else: y, x = np.mgrid[:H, :W]; ecc = np.hypot((x - pad + .5) * mm - gaze[0], (y - pad + .5) * mm - gaze[1]) * deg
    out_ = np.zeros_like(o)
    for ch in range(3):
        cur = o[..., ch]; f = .612 / (mm * deg); base_l = o[..., 0]; s = .5; acc = 0
        while f > .35 and s < min(H, W) / 3:
            low = blur(cur, s * (1 if s == .5 else np.sqrt(3) / 2)); band = cur - low; loc = np.maximum(blur(base_l, 2 * s), .05)
            amp = np.sqrt(blur(band ** 2, 1.5 * s) * 2) / loc; th = threshold(f, ch, ecc); acc = acc + band * ease((amp / th - .7) / .9); cur = low; f /= 2; s *= 2
        out_[..., ch] = acc + cur
    return np.clip(out_ @ MI.T, 0, 1)[pad:-pad, pad:-pad] * PAPER
def show(name, *ims, h=1100):
    p = [Image.fromarray(srgb(i)) if isinstance(i, np.ndarray) else i for i in ims]; p = [i.resize((max(1, round(i.width * h / i.height)), h), Image.LANCZOS) for i in p]
    o = Image.new("RGB", (sum(i.width for i in p) + 12 * (len(p) - 1), h), "white"); x = 0
    for i in p: o.paste(i, (x, 0)); x += i.width + 12
    o.save(WORK / f"{name}.jpg", quality=88)
def quick(name, strokes, size, px=1500): draw(strokes, size, px).save(WORK / f"{name}.jpg", quality=88)
def final(name, strokes, size, why, px=5000): t = ink_time(strokes); print(name, len(strokes), t, flush=True); save(name, strokes, size, params=dict(why=why, ink=t), thread=T, px=px)
if __name__ == "__main__":
    # checks: finest grating seen, by distance; luminance against red-green of equal luminance; eccentricity; defocus reversal
    def grating(per, ch, size=60., mm=.07):
        n = int(size / mm); x = (np.arange(n) + .5) * mm; g = np.sin(2 * np.pi * x / per); o = np.zeros((n // 4, n, 3)); o[..., 0] = .5; o[..., ch] += (.45 if ch == 0 else .10) * g; return o @ MI.T * PAPER
    for ch in [int(c) for c in sys.argv[1:] if c.isdigit()] or (0, 1, 2):
        for dist, gz in ((1., None), (3., None), (1., (30 - 174.6, 7)))[2 if 'off' in sys.argv else 0:]:  # last: the grating sits 10 degrees off
            best = None
            for f in 60 * .9 ** np.arange(38):
                per = 1 / f / np.degrees(np.arctan(1 / (dist * 1000))); 
                if per < .2 or per > 20: continue
                L = grating(per, ch); v = see(L, (60., 15.), dist, gz, pad_mm=6.) / PAPER @ M.T; 
                if v[40:-40, 150:-150, ch].std() > .05 * (L / PAPER @ M.T)[..., ch].std(): best = f; break
            print("channel", ch, "distance", dist, "off axis" if gz else "fovea", "finest cpd", best and round(best, 1), flush=True)
    for per in () if 'off' in sys.argv else (12., 8., 6., 5., 4.):
        L = grating(per, 0); v = see(L, (60., 15.), 1., None, dioptres=2., pad_mm=12.); m = slice(200, -200); print("2 dioptres, 1 m, period", per, "gain", round(float((v[:, m, 1] * (L[:, m, 1] - L[:, m, 1].mean())).sum() / ((L[:, m, 1] - L[:, m, 1].mean()) ** 2).sum()), 2), "disc is", 8., "mm")
