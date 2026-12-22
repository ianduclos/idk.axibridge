"""I: pushes. The drawing as the clock of the next drawing; a frame bigger than the sheet; calm against knotted."""
from outsider_shutter import *
from outsider_g import mast, plan
from outsider_h import lumpy, ex
from scipy.ndimage import distance_transform_edt
from PIL import Image, ImageDraw
def sv(name, st, seed=0, **par): save(T, name, st, S, seed, par, pen=.28); return st
AT = (150, 109, 0); C = cam(.2, .4)

def clock_from(strokes, reach=70.):
    """time = distance from the nearest drawn line / reach"""
    im = Image.new("L", (600, 436), 255); d = ImageDraw.Draw(im)
    for s in strokes:
        p = s["p"] if isinstance(s, dict) else s
        d.line([tuple(q) for q in p * 2], fill=0, width=1)
    D = distance_transform_edt(np.array(im) > 0) / 2 / reach
    return (lambda x, y: map_coordinates(D, [np.clip(y * 2, 0, 435), np.clip(x * 2, 0, 599)], order=1)), float(D.max())

def frame(nx=16, ny=11, a=34, h=22):
    """a space frame larger than the sheet: two grids and diagonals between"""
    pts = []; ch = []
    idx = lambda i, j, k: (i * ny + j) * 2 + k
    for i in range(nx):
        for j in range(ny):
            pts += [[(i - nx / 2) * a, (j - ny / 2) * a, -h / 2], [(i - nx / 2 + .5) * a, (j - ny / 2 + .5) * a, h / 2]]
    for k in range(2):
        for i in range(nx): ch.append([idx(i, j, k) for j in range(ny)])
        for j in range(ny): ch.append([idx(i, j, k) for i in range(nx)])
    for i in range(nx - 1):
        for j in range(ny - 1): ch.append([idx(i, j, 0), idx(i, j, 1), idx(i + 1, j + 1, 0)]); ch.append([idx(i + 1, j, 0), idx(i, j, 1), idx(i, j + 1, 0)])
    return np.array(pts, float), ch

if __name__ == "__main__":
    tr = truss(); rock = lambda t: .9 * np.sin(TAU * 2.5 * t)
    # i01 feedback: each drawing is the clock for the next
    st = expose([Body(*tr, axis=(0, .2, 1), theta=rock, at=AT)], slit(), C)
    sv("i01-clock-generation-1-plain-slit", st)
    for g in range(2, 6):
        phi, mx = clock_from(st)
        st = expose([Body(*tr, axis=(0, .2, 1), theta=rock, at=AT)], phi, C, nt=5000, t1=mx)
        sv(f"i01-clock-generation-{g}", st, 0, reach=70)
    # i02 calm against knotted: a plan and a truss under the same lumpy time
    pl = plan(np.random.default_rng(21), 250, 150, 5)
    sv("i02-plan-and-truss-one-time", ex([Body(*pl, axis=(0, 0, 1), theta=lambda t: .5 * np.sin(TAU * 1.1 * t), at=AT), Body(*truss(260, 24, 20), axis=(0, .2, 1), theta=rock, at=AT)], lumpy(14, .5), C), 14)
    # i03 a space frame bigger than the sheet
    fr = frame()
    sv("i03-frame-edge-to-edge", ex([Body(*fr, axis=(.2, .1, 1), theta=lambda t: .35 * np.sin(TAU * 1.5 * t), at=AT)], lumpy(31, .5), cam(.1, .5)), 31)
    sv("i03-frame-harder", ex([Body(*fr, axis=(.3, .2, 1), theta=lambda t: .8 * np.sin(TAU * 2.5 * t), at=AT)], lumpy(32, .9, freq=.045), cam(.1, .5)), 32)
    # i04 the loose end: the recorded line as a wire, rocking in lumpy time
    p = resample(r1("wild/a05-reads-itself", 0), n=3000); p = (p - (p.min(0) + p.max(0)) / 2)
    sv("i04-recorded-line-rocking-lumpy", ex([Body(*poly(p), axis=(0, 0, 1), theta=lambda t: .7 * np.sin(TAU * 2 * t), at=AT)], lumpy(14, .5)), 5)
    # i05 h09 pushed, and once more
    m = mast(np.random.default_rng(41), 280, 24, 40, 10)
    two = lambda t: .9 * np.sin(TAU * 2.5 * t) + .5 * np.sin(TAU * 6.1 * t)
    sv("i05-mast-two-rockings", ex([Body(*m, axis=(.1, .2, 1), theta=two, at=AT)], lumpy(41, .7), C, nt=7000), 41)
    sv("i05-mast-two-rockings-once-more", ex([Body(*m, axis=(.1, .2, 1), theta=lambda t: 2 * two(t), at=AT), Body(*truss(240, 18, 16), axis=(.3, 0, 1), theta=lambda t: -1.3 * two(t + .1), at=AT)], lumpy(42, 1.1, freq=.05), C, nt=9000), 42)
