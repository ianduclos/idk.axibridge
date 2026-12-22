"""r13 photo, second go: WATER. A photograph of water is read as the water (Stilwell 1969: brightness goes with slope), run on in time by the law of deep-water waves, and used as a mirror for things that were never there.
A line seen in moving water is not bent but broken: the places where the water shows it are a level set, with rings and islands. No line dragged about by hand can do that."""
from r13_photo_lib import *
from skimage import measure
FILM = ROOT / ".local/matter/film"
def frame(n, W, H, step, box=(.03, .03, .97, .97), turn=0):
    im = Image.open(FILM / f"{n}.png").convert("L"); w, h = im.size; a = np.asarray(im.crop((int(box[0] * w), int(box[1] * h), int(box[2] * w), int(box[3] * h))), float) / 255; return lay(np.rot90(a, turn), W, H, step)
class Water:
    """slope: the picture, made normal (sea slopes are nearly so), taken as slope down the sheet. One frame does not say which way the waves run; they are taken to run down the sheet.
    metres: how much water the sheet's height shows. blur in cells takes out film grain. big: cells across beyond which a tone is light in the room, not water."""
    def __init__(s, a, metres=3., blur=1.5, big=160., eps=.02, pad=60):
        r = (a.ravel().argsort().argsort().reshape(a.shape) + .5) / a.size
        from scipy.special import ndtri
        g = nd.gaussian_filter(ndtri(r), blur); g = g - nd.gaussian_filter(g, big); g /= g.std(); s.g = g; s.pad = pad; g = np.pad(g, pad, mode="reflect"); w = [np.clip(np.minimum(np.arange(n), np.arange(n)[::-1]) / pad, 0, 1) for n in g.shape]; g = g * np.outer(*w)
        ky, kx = np.meshgrid(np.fft.fftfreq(g.shape[0]) * 2 * np.pi, np.fft.fftfreq(g.shape[1]) * 2 * np.pi, indexing="ij"); G = np.fft.fft2(g); s.kx, s.ky = kx, ky; e = eps ** 2; Z = G * (-1j * ky) / (ky ** 2 + e * (1 + (kx / np.maximum(np.abs(ky), 1e-6)) ** 2).clip(0, 400) ** .5)
        s.Z = np.where(ky > 0, 2 * Z, 0); s.om = np.sqrt(9.81 * np.hypot(kx, ky) * a.shape[0] / metres); s.shape = a.shape
    def _back(s, F): return np.fft.ifft2(F).real[s.pad:-s.pad, s.pad:-s.pad]
    def height(s, t=0.): return s._back(s.Z * np.exp(-1j * s.om * t))
    def slopes(s, t=0.): F = s.Z * np.exp(-1j * s.om * t); return s._back(1j * s.kx * F), s._back(1j * s.ky * F)
def seen(f, water, t, W, H, step, deep, up=1.):
    "f(x, y): what stands behind the water. deep(y): how many mm one unit of slope throws the glance. Returns f as the water shows it."
    y, x = np.mgrid[:water.shape[0], :water.shape[1]]; x, y = (x + .5) * step, (y + .5) * step; a, b = water.slopes(t); d = deep(y / H); return f(x + d * a, y + up * d * b)
def level(F, step, least=4.): return [res(c[:, ::-1] * step + step / 2, .5) for c in measure.find_contours(F, 0.) if np.hypot(*np.diff(c, axis=0).T).sum() * step > least]
def check():
    r = np.random.default_rng(3); n = 300; ky, kx = np.meshgrid(np.fft.fftfreq(n) * 2 * np.pi, np.fft.fftfreq(n) * 2 * np.pi, indexing="ij"); k = np.hypot(kx, ky); Z = np.where((ky > 0) & (k > .06) & (k < .5), k.clip(1e-3) ** -2. * np.exp(-(np.arctan2(kx, ky) / .7) ** 2), 0) * np.exp(2j * np.pi * r.random((n, n))); om = np.sqrt(9.81 * k * n / 3.)
    z = lambda t: np.fft.ifft2(Z * np.exp(-1j * om * t)).real; sy = np.fft.ifft2(Z * 1j * ky).real; w = Water(sy / sy.std(), 3., blur=.01, big=1e3); c = lambda a, b: round(float(np.corrcoef(a[60:-60, 60:-60].ravel(), b[60:-60, 60:-60].ravel())[0, 1]), 3)
    print("invented water photographed once; height read back, r =", c(w.height(), z(0)), "; 0.1 s, 0.3 s, 1 s later:", [c(w.height(t), z(t)) for t in (.1, .3, 1.)]); print("same with a wrong guess of direction, 0.3 s:", c(Water(-sy[::-1] / sy.std(), 3., blur=.01, big=1e3).height(.3)[::-1], z(.3)))
if __name__ == "__main__": check()
