"""One picture, to be drawn with different fills. A dark mass with soft and sharp corners and edges that bulge; two places where light came in, falling on a folded sheet.
picture() gives everything a fill needs: M (grid), mass, dark 0..1, IN (how much inside the light), flow (direction along the form)."""
from r19_skin_light import *
T20 = "r20-skin"; ST = (420., 594.)
def soft_shape(pts):
    "pts: (x, y, bulge of the side that leaves here, softness of this corner in mm). Sides are arcs, corners are bezier curves; softness 0 stays sharp."
    n = len(pts); side = []
    for i in range(n):
        a, z = A(pts[i][:2], float), A(pts[(i + 1) % n][:2], float); t = np.linspace(0, 1, 160)[:, None]; u = z - a; c = (a + z) / 2 + A([u[1], -u[0]]) * 2 * pts[i][2] * .5 * 2; side.append((1 - t) ** 2 * a + 2 * t * (1 - t) * c + t ** 2 * z)
    out = []
    for i in range(n):
        q = side[i]; d = along(q); r0, r1 = min(pts[i][3], d[-1] * .47), min(pts[(i + 1) % n][3], d[-1] * .47); at = lambda s: A([np.interp(s, d, q[:, 0]), np.interp(s, d, q[:, 1])]); out.append(at(np.linspace(r0, d[-1] - r1, 120)).T)
        p = pts[(i + 1) % n]; nx = side[(i + 1) % n]; dn = along(nx); r = min(p[3], dn[-1] * .47); b = A([np.interp(r, dn, nx[:, 0]), np.interp(r, dn, nx[:, 1])]); a_ = out[-1][-1]; t = np.linspace(0, 1, 60)[1:-1, None]; v = A(p[:2], float); out.append((1 - t) ** 3 * a_ + 3 * t * (1 - t) ** 2 * (a_ + .72 * (v - a_)) + 3 * t ** 2 * (1 - t) * (b + .72 * (v - b)) + t ** 3 * b) if p[3] > 0 else None
    g = shapely.Polygon(np.vstack(out)).buffer(0); return max(shapely.get_parts(g), key=lambda q: q.area).buffer(.01)
HAND = dict(
 a=([(-40, 60, 0, 0), (190, -40, 0, 0), (460, -40, 0, 0), (460, 210, -.10, 0), (300, 330, .24, 70), (330, 560, 0, 60), (60, 470, -.16, 0), (-40, 330, 0, 0)],
    [[(95, 95, .10, 60), (300, 50, .05, 30), (345, 190, -.10, 50), (190, 300, .20, 80), (70, 235, 0, 0)], [(210, 400, .18, 30), (300, 385, 0, 0), (290, 505, .1, 40), (225, 480, 0, 20)]]),
 b=([(60, -40, 0, 0), (460, -40, 0, 0), (460, 420, 0, 0), (270, 385, -.2, 0), (215, 640, .0, 0), (-40, 640, 0, 0), (-40, 400, 0, 0), (110, 300, .22, 90)],
    [[(150, 70, 0, 30), (360, 95, .16, 90), (375, 300, -.08, 60), (200, 330, .12, 50), (185, 180, 0, 0)], [(20, 430, .2, 40), (130, 400, 0, 0), (170, 500, .12, 50), (60, 545, 0, 25)]]),
 c=([(-40, 150, .0, 0), (250, 60, .20, 110), (380, 260, -.16, 40), (460, 330, 0, 0), (460, 640, 0, 0), (130, 640, -.12, 0), (90, 470, 0, 80), (-40, 480, 0, 0)],
    [[(40, 190, .04, 40), (225, 130, .14, 90), (300, 300, 0, 0), (150, 390, .22, 80), (60, 330, 0, 60)], [(250, 440, .1, 45), (370, 400, 0, 0), (390, 540, .16, 60), (270, 550, 0, 0)]]),
 d=([(120, -40, 0, 0), (330, -40, .16, 0), (330, 230, -.14, 70), (460, 300, 0, 0), (460, 520, 0, 0), (240, 470, .20, 90), (30, 560, 0, 50), (90, 250, -.12, 0)],
    [[(170, 40, .12, 50), (300, 60, .14, 40), (270, 250, 0, 0), (150, 220, -.08, 40)], [(110, 330, .10, 50), (290, 290, .06, 60), (390, 400, 0, 0), (230, 430, .22, 70), (90, 470, 0, 0)]]),
 e=([(-40, -40, 0, 0), (250, -40, 0, 0), (290, 120, -.2, 60), (460, 160, 0, 0), (460, 400, 0, 0), (330, 470, .22, 100), (170, 420, 0, 0), (110, 640, 0, 0), (-40, 640, 0, 0)],
    [[(60, 130, .12, 80), (230, 170, -.10, 60), (400, 215, .10, 40), (330, 400, .20, 90), (130, 360, 0, 0)], [(20, 440, 0, 0), (120, 420, .1, 40), (85, 575, .14, 40), (25, 540, 0, 20)]]),
 f=([(200, 40, .18, 100), (460, 100, 0, 0), (460, 560, 0, 0), (300, 640, 0, 0), (150, 640, -.18, 0), (170, 400, .10, 50), (-40, 370, 0, 0), (-40, 260, 0, 0)],
    [[(190, 100, .10, 70), (380, 130, 0, 0), (400, 330, .18, 100), (230, 350, -.06, 40), (110, 300, 0, 30)], [(230, 420, 0, 0), (360, 440, .14, 50), (330, 570, .1, 40), (225, 550, 0, 30)]]))
def hand(k):
    m, g = HAND[k]; m = soft_shape(m); g = [soft_shape(q).intersection(m) for q in g]; pa = shapely.box(9, 9, 411, 585); print(k, "ink area", round(m.intersection(pa).area / pa.area, 2), [round(q.area) for q in g]); return m, g
def outlines(first):
    from PIL import Image, ImageDraw
    Z = Image.new("RGB", (3 * 218, 2 * 305), "#888")
    for k, nm in enumerate(HAND):
        m, g = hand(nm); im = Image.new("RGB", (210, 297), "#FFFCF0"); d = ImageDraw.Draw(im)
        for q, c in ((m, "#2B2440"), *[(a, "#DAD5CC") for a in g]):
            for p in shapely.get_parts(q):
                if p.geom_type == "Polygon": d.polygon([(a * .5, b * .5) for a, b in p.exterior.coords], fill=c)
        d.text((4, 4), nm, fill="red"); Z.paste(im, (k % 3 * 218, k // 3 * 305))
    f = L8.OUT / T20 / "work" / f"outlines-{first}.png"; Z.save(f); print(f)
def shape_e():
    "The mass runs off the paper on four sides and leaves two opposite corners; the light is one bulging opening that the right edge of the paper cuts."
    m = soft_shape([(-40, -40, 0, 0), (330, -40, 0, 0), (300, 150, -.18, 70), (460, 240, 0, 0), (460, 640, 0, 0), (210, 640, 0, 0), (150, 480, .10, 90), (-40, 420, 0, 0)]); return m, [F.translate(soft_shape(HAND["e"][1][0]), 26, 60).intersection(m)]
def lights20(first, sun=(-.75, -.55), high=.42):
    from PIL import Image, ImageDraw
    m, G = shape_e(); M = Mat(ST, 9.); Z = Image.new("L", (8 * 212, 3 * 300), 128); I_ = [M.inside(g) > .5 for g in G]; on = M.inside(m) > .5
    for k in range(24):
        t = lit(M, relief(M, first + k), sun, high); o = np.where(on, .1, 1.)
        for i in I_: lo, hi = np.percentile(t[i], (3, 97)); o = np.where(i, np.clip((t - lo) / (hi - lo), 0, 1), o)
        im = Image.fromarray((o * 255).astype(np.uint8)).resize((208, 294)); ImageDraw.Draw(im).text((150, 280), str(first + k), fill=0); Z.paste(im, (k % 8 * 212, k // 8 * 300))
    f = L8.OUT / T20 / "work" / f"lights-{first}.png"; Z.save(f); print(f)
class P: pass
def picture(big=54, small=53, sun=(-.75, -.55), high=.42):
    "The one picture. T: dark 0..1 (nothing outside the mass); IN: inside a light; H: the folded sheet's height, everywhere."
    f = L8.OUT / T20 / "work" / f"pic5-{big}-{small}.npz"; p = P(); p.M = M = Mat(ST, 9.); p.mass, G = shape_e(); p.G = G; pa = shapely.box(9, 9, ST[0] - 9, ST[1] - 9); p.area = p.mass.intersection(pa); p.light = unary_union(G).intersection(pa)
    if f.exists(): d = np.load(f); p.T, p.IN, p.H = d["T"], d["IN"], d["H"]; return p
    on = M.inside(p.mass); B = np.zeros_like(M.x); p.IN = np.zeros_like(B); p.H = None; x, y = M.x, M.y
    for g, sd, (fx, fy, fr) in ((G[0], big, (372, 288, 80)),):
        h = relief(M, sd, rough=.13); t = np.roll(lit(M, h, sun, high), 52, 0); h = np.roll(h, 52, 0); i = M.inside(g); lo, hi = np.percentile(t[i > .5], (2, 96)); t = np.clip((t - lo) / (hi - lo), 0, 1) ** .92 if g is G[0] else np.ones_like(t); lost = sig((fr - np.hypot(x - fx, y - fy)) / (fr * .22)); t = focus(M, t, np.clip(.55 * lost + .10, 0, 1), 9.); e = focus(M, i, lost, 24.); B = np.maximum(B, e * t); p.IN = np.maximum(p.IN, e); p.H = h if p.H is None else p.H
    p.T = np.clip(1 - B, 0, 1) * on * M.on; np.savez_compressed(f, T=p.T, IN=p.IN, H=p.H); return p
if __name__ == "__main__":
    if sys.argv[1] == "outlines": outlines(int(sys.argv[2]))
    if sys.argv[1] == "lights": lights20(int(sys.argv[2]))
