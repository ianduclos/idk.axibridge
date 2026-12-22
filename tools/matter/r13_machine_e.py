"Matter r13, machine, E: what the machine's body does. Dragged ink; a floppy arm and the command that would correct it."
from r13_machine_traffic import *
from r13_machine_c import cut, inside
def e01_dragged():
    """Fat wet bars, laid in a hurry. Then a pen that holds only water walks once, unbroken, over a tangle of roads and carries off what it runs through. Everything grey or tinted here was put down by a pen without ink."""
    W, H = 600, 430; S = []; r = np.random.default_rng(5)
    for i, x in enumerate((120, 210, 222, 234, 246, 400, 412, 505)): S.append(dict(p=res([[x + 10 * np.sin(i), 60 + 30 * (i % 3)], [x - 30, 250 + 25 * (i % 4)]], .8), pen="kkbbkrkr"[i]))
    T_ = hand("matisse", 3, 8, (30, 30, 540, 370)) + hand("river_oxbow", 7, 6, (10, 10, 580, 410)) + hand("marden", 5, 6, (20, 20, 560, 390)); E, _ = roads([p for q in T_ for p in cut(res(q, 1.), W, H, 12)]); f = lambda q: 1.6 + 1.2 * np.sin(q[:, 0] / 70.)
    out, c = walk(E, A([f(p).mean() for *_, p in E]), 4); q = route(E, out, c, 2.2, spread=.9); S.append(dict(p=q, pen="water"))
    show("e01-dragged", S, dict(k=dict(c=INK, w=8., wet=.98), b=dict(c="#2F5FA8", w=8., wet=.98), r=dict(c=RED, w=8., wet=.98), water=dict(c="#F1EEE2", w=2.2, wet=.9, lift=.5, load=.3)), (W, H), e01_dragged.__doc__, dry=400., carry=55., regap=1.5)
def arm(p, fx=3., fy=4.6, z=.06, vmax=380., acc=9000., dt=.0005, tail=1.2):
    """A stroke as time, for an arm that is a mass on a spring in each direction. Returns (wanted, what the arm draws when simply told to, what it must be told in order to draw it), mm."""
    q = res(p, .5); t = plan([dict(p=q)], vmax=vmax, acc=acc, junction=.05, updown=0.)[0]; T_ = np.arange(t[0], t[-1] + tail, dt); x = np.c_[np.interp(T_, t, q[:, 0]), np.interp(T_, t, q[:, 1])]; x = nd.gaussian_filter1d(x, .012 / dt, axis=0, mode="nearest"); w = 2 * np.pi * A([fx, fy])
    y = x[0].copy(); v = np.zeros(2); o = np.empty_like(x)
    for i in range(len(x)): v += dt * (w * w * (x[i] - y) - 2 * z * w * v); y = y + dt * v; o[i] = y
    d1 = np.gradient(x, dt, axis=0); return x, o, x + 2 * z / w * d1 + np.gradient(d1, dt, axis=0) / w ** 2
def e02_absent():
    """The drawing itself is not here. Red is what a loose arm makes of it at full speed; blue is what that arm would have to be told to get it right. The wanted line runs between them and is left blank."""
    W, H = 860, 620; st = []
    for n, s, b in (("ingres", 4, (90, 80, 330, 450)), ("matisse", 6, (330, 60, 460, 480)), ("dance_thrusting", 3, (120, 150, 620, 380))):
        for p in hand(n, s, 5, b): x, o, c = arm(p); st += [dict(p=res(o, .8), pen="r"), dict(p=res(c, .8), pen="b")]
    show("e02-absent", inside(st, W, H), dict(r=dict(c=RED, w=2.2, wet=0.), b=dict(c=BLUE, w=.6, wet=0.)), (W, H), e02_absent.__doc__)
def e03_loose_arm_writes():
    """Rows of one mark, told to a loose arm much too fast (red), and told with the correction (blue) to an arm that turned out to be stiff. Both are the machine's mistakes about itself; the mark was never drawn."""
    W, H = 860, 600; S = rows("crook", W, H, 38., 26., rowh=44., x0=30, x1=W - 40, y0=66, y1=H - 10, d=.5); st = []
    for j, p in enumerate(S): x, o, c = arm(p, fx=3.4, fy=5.2, vmax=300. + 14 * j, acc=7000.); st += [dict(p=res(c, .6), pen="b"), dict(p=res(o, .6), pen="r")]
    show("e03-loose-arm-writes", inside(st, W, H, 8), dict(r=dict(c=RED, w=1.4, wet=0.), b=dict(c=BLUE, w=.5, wet=0.)), (W, H), e03_loose_arm_writes.__doc__)
def e04_carried_off():
    """Seventy wet bars, laid quickly, and two long walks by pens that hold only water: one goes over them while they are fresh, the other later, when only the last bars still give."""
    W, H = 720, 520; S = []; r = np.random.default_rng(8)
    for i in range(70): x, y = r.uniform(30, 690), r.uniform(60, 330); l = r.uniform(30, 130); S.append(dict(p=res([[x, y], [x + r.normal(0, 5), y + l]], .8), pen="kkkbr"[r.integers(5)]))
    S = order_(S); late = []
    for k, (seed, wish) in enumerate(((3, 2.), (11, 2.))):
        T_ = [q for n, s in (("matisse", seed), ("dance_thrusting", seed), ("marden", seed + 1)) for h_ in hand(n, s, 8, (-60, -60, 840, 640)) for q in cut(res(h_, 1.), W, H, 12)]; E, _ = roads(T_); out, c = walk(E, np.full(len(E), wish), 4); q = route(E, out, c, 3., spread=.95); (S if k == 0 else late).append(dict(p=q, pen="water"))
        if k == 0: S += [dict(p=res([[a, b], [a + d, b + 14]], .8), pen="b") for a, b, d in zip(r.uniform(20, 560, 9), r.uniform(330, 490, 9), r.uniform(60, 140, 9))]
    w = dict(c="#F1EEE2", w=3., wet=.95, lift=.75, load=.25)
    show("e04-carried-off", S + late, dict(k=dict(c=INK, w=6., wet=.98), b=dict(c="#2F5FA8", w=6., wet=.98), r=dict(c=RED, w=6., wet=.98), water=w), (W, H), e04_carried_off.__doc__, dry=500., carry=90., regap=1.)
def order_(S):
    from r13_machine_a import order_of
    return order_of(S)
if __name__ == "__main__":
    if "check" in sys.argv:
        x, o, c = arm([[0, 0], [100, 0], [100, 80]]); w = 2 * np.pi * A([3., 4.6]); y = x[0].copy(); v = np.zeros(2); e = 0.
        for i in range(len(c)): v += .0005 * (w * w * (c[i] - y) - 2 * .06 * w * v); y = y + .0005 * v; e = max(e, np.hypot(*(y - x[i])))
        print("told plainly the arm misses by", np.hypot(*(o - x).T).max(), "mm; told the correction it misses by", e)
        for h in (.001, .00025): x, o, c = arm([[0, 0], [100, 0], [100, 80]], dt=h); y = x[0].copy(); v = np.gradient(x, h, axis=0)[0]; er = []; exec("for i in range(len(c)):\n v += h * (w * w * (c[i] - y) - 2 * .06 * w * v); y = y + h * v; er.append(np.hypot(*(y - x[i])))"); er = A(er); print("step", h, "worst miss", er.max(), "at", er.argmax() * h, "s")
    run(globals())
