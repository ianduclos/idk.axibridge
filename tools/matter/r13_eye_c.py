from r13_eye_hide import *
def c01():
    "hide a black drawing in colour"
    S = (420., 300.); s0 = [dict(p=p, w=1., c=INK) for p in hand("river_threads", 5, 7., (30, 25, 360, 250))]; new, e = hide(s0, S, 4., (.42, .42, .42), [(RED, .5), (CYAN, .5), (YELLOW, .5), (BLUE, .5)]); print(e); return new + s0, S
def gazed(g, r0, k, soft=0.): return lambda q: r0 + k * np.hypot(*(q - A(g)).T)
def c02():
    "vanishes if you hold your eye still"
    S = (700., 500.); g = (255., 290.); s0 = hand("river_threads", 5, 7., (40, 30, 620, 440)); b = [dict(p=res(p, 1.2), w=2.5, c=INK) for p in s0]
    new, e = hide(b, S, gazed(g, 2.2, .085), (.27, .27, .27), [(RED, .4), (CYAN, .4), (YELLOW, 1.), (RED, 3.), (CYAN, 3.)], px=1., step=1., zones={0: (0, 15), 1: (0, 15), 2: (9, 24), 3: (17, 99), 4: (17, 99)}, stop=.01, least=14., rounds=5); print(e, 'before', *seen_error(b, S, gazed(g, 2.2, .085))[1:], 'after', *seen_error(new + b, S, gazed(g, 2.2, .085))[1:]); return new + b, S
def glances(gs, r0, k): return lambda q: r0 + k * np.min([np.hypot(*(q - A(g)).T) for g in gs], 0)
def c03():
    "three glances"
    S = (700., 500.); s0 = hand("trail_slime", 5, 6., (30, 40, 640, 420)); b = [dict(p=res(p, 1.2), w=3., c=INK) for p in s0]; R = glances([(150, 140), (455, 215), (330, 430)], 2., .11)
    new, e = hide(b, S, R, (.24, .24, .24), [(RED, .4), (CYAN, .4), (YELLOW, 1.), (RED, 3.), (CYAN, 3.)], px=1., step=1., zones={0: (0, 9), 1: (0, 9), 2: (7, 15), 3: (11, 99), 4: (11, 99)}, stop=.01, least=14., rounds=4); V, *q = seen_error(new + b, S, R); print(e, 'before', *seen_error(b, S, R)[1:], 'after', *q); show('c03-corner', V, h=700); return new + b, S
def c04():
    "One drawing with glasses, another without"
    S = (640., 480.); r = 4.; k = 1.; far = hand("trail_slime", 8, 5., (45, 45, 550, 390)); w = Wire(far); Y, X = np.mgrid[:480, :640]; q = np.c_[X.ravel() + .5, Y.ravel() + .5]; d = w.near(q)[0].reshape(480, 640); v = ease((26 - d) / 9)[..., None]
    T_ = A([.10, .10, .10]) * (1 - v) + v * A([.16, .40, .46]); b = [dict(p=p, w=.8, c=INK) for p in hand("polygon_walk", 9, 12., (30, 30, 580, 420))]
    new, e = hide(b, S, r, T_, [(RED, .5), (YELLOW, .5), (BLUE, .5)], px=.6 if False else 1., step=.8, stop=.01, least=14., rounds=3, over=1.5); V, *z = seen_error(new + b, S, r); print(e, "wanted against seen", round(np.corrcoef(V[..., 1].ravel(), 1 - T_[..., 1].ravel())[0, 1], 3)); show("c04-far", V, h=700); return new + b, S
if __name__ == "__main__":
    for n in sys.argv[1:]:
        t = time.time(); s, size = globals()[n](); quick(n, s, size); print(n, len(s), ink_time(s), round(time.time() - t), "s", flush=True); L = light(s, size, 1500); show(n + "-far", see(L, size, 1., dioptres=2.), h=700); Image.open(WORK / f"{n}.jpg").crop((500, 350, 900, 650)).resize((933, 700), 3).save(WORK / f"{n}-near.jpg")
