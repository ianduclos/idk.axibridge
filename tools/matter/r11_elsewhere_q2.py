from r11_elsewhere_lib import *
def q04_three_histories():
    "Three pens keep the same timetable. In each, something else shuts the track. They agree until it happens."
    W, H = 640, 860; r = np.random.default_rng(6); S = steps(W, 15, r); st = []
    for t in np.arange(-0, H, 9.): st += [(t + r.uniform(0, 5), d, float(r.choice([1.3, 2., 3.4])), 0) for d in (1, -1)]
    shut = [None, body_shut(hand("dance_thrusting", 6, 2., (200, 130, 260, 200)), W, H, 12, 3), body_shut(hand("river_oxbow", 9, 2., (60, 400, 220, 200)), W, H, 12, 3)]; out = []
    for c, z in zip((YELLOW, RED, BLUE), shut): out += [dict(p=p + [0, 14], w=.5, c=c) for p, k, a in traffic2(S, H - 26, st, z)]
    return out, (W, H)
def q05_time_follows_a_hand():
    "The same traffic, but time does not run down the paper: it follows a Gesture hand, and the journeys go across."
    W, H = 860, 620; r = np.random.default_rng(3); f, L = ribbon_map(hand("river_oxbow", 14, 2.6, (90, 90, 680, 440))[0], lambda u: 130 + 60 * np.sin(u * 9), 170); print("time", L); S = steps(170, 6, r, 4); st = []
    for t in np.arange(0, L, 11.): st += [(t + r.uniform(0, 6), d, float(r.choice([.6, 1., 1.8])), 0) for d in (1, -1)]
    shut = [None, lambda x, t: 60 < x < 110 and L * .22 < t < L * .22 + 50, lambda x, t: 20 < x < 70 and L * .55 < t < L * .55 + 70]; out = []
    for c, z in zip((YELLOW, MAGENTA, BLUE), shut): out += [dict(p=f(p), w=.5, c=c) for p, k, a in traffic2(S, L, st, z, gap=2.6)]
    return trim(out, W, H), (W, H)
def q06_two_crowds():
    "Two crowds cross the paper, one from each side. Neither sees the body in the way; each draws only the side that stopped it."
    W, H = 720, 900; r = np.random.default_rng(8); Z = fit(old("rope/h-scale-1"), (120, 170, 470, 420), .3); z = body_shut(Z, W, H, 9, 3, .42); st = []
    for t in np.arange(-260, H, 4.2): st += [(t + r.uniform(0, 2), 1, float(r.choice([1.6, 2.4])), 0), (t + r.uniform(0, 2), -1, float(r.choice([1.6, 2.4])), 1)]
    T = traffic2([14, 706], H + 260, [(q[0] + 260, *q[1:]) for q in st], lambda x, t: t > 260 and z(x, t - 260), gap=1.7, single=False)
    return trim([dict(p=p - [0, 260], w=.45, c=[RED, INK][k]) for p, k, a in T], W, H, 12), (W, H)
if __name__ == "__main__": run(globals())
