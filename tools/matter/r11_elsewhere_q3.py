from r11_elsewhere_lib import *
def q07_only_when_dry():
    "People cross the paper from four sides. A line may only be crossed when it is dry; until then you walk beside it."
    W, H = 760, 600; r = np.random.default_rng(5); F = []
    for i in range(110): s = int(r.integers(4)); F.append(dict(t0=int(r.uniform(0, 5200)), p=edge_point(r, W, H, s), way=[A([W, H]) * r.uniform(.2, .8, 2), edge_point(r, W, H, s + int(r.integers(1, 4)))], kind=s, reach=25., turn=.22))
    return trim([dict(p=smooth(p), w=.45, c=[INK, RED, BLUE, ORANGE][k]) for p, k, o in wet(W, H, F, 7000, dry=1500, gap=2.)], W, H, 12), (W, H)
def q08_damp_paper():
    "The paper is damp where a kept drawing lies hidden, and lines dry slowly there. The restless pace about; the patient, in black, stand and then go straight over."
    W, H = 860, 640; r = np.random.default_rng(11); Z = haze(fit(old("edge/a-solids-2"), (300, 70, 440, 480), .2), W, H, 26, 9); F = []
    for i in range(46): s = [3, 0, 3, 2][i % 4]; F.append(dict(t0=int(r.uniform(0, 5000)), p=edge_point(r, W, H, s), way=[A([520, 310]) + r.normal(0, 95, 2), edge_point(r, W, H, 1 if r.random() < .8 else 2)], kind=int(r.random() < .3), reach=30., turn=.2))
    for i in range(16): F.append(dict(t0=int(r.uniform(1500, 7000)), p=edge_point(r, W, H, 1), way=[edge_point(r, W, H, 3)], kind=2, patient=True))
    return trim([dict(p=smooth(p), w=[.45, .45, .7][k], c=[RED, BLUE, INK][k]) for p, k, o in wet(W, H, F, 10000, dry=lambda q: 250 + 5200 * np.clip(Z.at(q) * 1.3, 0, 1), gap=2.1)], W, H, 12), (W, H)
def q09_seven_after_one_hand():
    "Seven people follow the same Gesture hand, one after the other. Where the hand crosses itself they must wait for the line to dry."
    W, H = 840, 620; q = res(hand("matisse", 12, 2.6, (90, 80, 660, 460))[0], 1.); print("hand", len(q)); F = []
    for i in range(7): F.append(dict(t0=i * 170, p=q[0] + [0, 2. * i], way=q[25::26], kind=i % 3, reach=22., turn=.2))
    return trim([dict(p=smooth(p), w=.5, c=[INK, RED, CYAN][k]) for p, k, o in wet(W, H, F, 14000, dry=2600, gap=2.2)], W, H, 12), (W, H)
def q10_ink_that_hardly_dries():
    "Six people each follow a large Gesture hand, but the ink hardly dries: they shut themselves and each other in, and walk until a wall lets them through."
    W, H = 860, 640; F = []
    for i, (nme, sd, box) in enumerate((("dance_thrusting", 6, (60, 40, 480, 420)), ("matisse", 7, (330, 60, 460, 500)), ("river_oxbow", 14, (50, 230, 560, 350)), ("mime_mantis", 5, (420, 240, 380, 340)), ("marden", 9, (120, 60, 620, 300)), ("ingres", 4, (240, 300, 500, 290)))):
        q = res(hand(nme, sd, 2.4, box)[0], 1.); F.append(dict(t0=i * 500, p=q[0], way=q[40::40], kind=i, reach=20., turn=.2))
    o = wet(W, H, F, 26000, dry=15000, gap=2.3); print([len(p) for p, k, _ in o]); return trim([dict(p=smooth(p), w=.6, c=[INK, RED, BLUE, INK, YELLOW, RED][k]) for p, k, _ in o], W, H, 12), (W, H)
def q11_a_jam_with_room():
    "Traffic whose time follows a Gesture hand across a large sheet. There is one rush; the jam it makes is only a part of the page."
    W, H = 920, 660; r = np.random.default_rng(9); c = hand("ingres", 21, 1.8, (90, 90, 740, 480))[0]; f, L = ribbon_map(c, lambda u: 60 + 190 * np.exp(-((u - .55) / .22) ** 2), 190); print("time", L); S = steps(190, 5, r, 3); st = []; t = 0.
    while t < L * .92: rush = np.exp(-((t / L - .42) / .1) ** 2); t += r.uniform(.6, 1.4) / (1 / 42 + rush / 5.5); d = int(r.choice([1, -1])); st.append((t, d, float(r.choice([.35, .8, 1.5])), 0 if d > 0 else 1))
    shut = lambda x, t: 80 < x < 130 and L * .4 < t < L * .5; T = traffic2(S, L, st, shut, gap=2.4, fair=4, plat=1.5); print(len(T)); return trim([dict(p=f(p), w=.5, c=[INK, RED][k]) for p, k, a in T], W, H), (W, H)
def q12_manners():
    "Two crowds meet the same closed place on slow, uneven ground. Black keeps a polite distance, red pushes up close. Time runs crooked."
    W, H = 760, 940; r = np.random.default_rng(21); X, Y = W + 260, H + 420; z = body_shut(fit(insect(12, W, H, .9), (330, 330, 420, 460), .5), X, Y, 13, 4, .38); g = weather(8, X, Y, 60); a = np.clip(.75 + .75 * g.a, .1, 1.5); k = g.k; gr = lambda x, t: a[min(a.shape[0] - 1, int(t * k[1])), min(a.shape[1] - 1, max(0, int(x * k[0])))]; st = []; t = 0
    while t < Y: t += r.uniform(2, 5) * (1 + 3.5 * (np.sin(t / 83.) > .55)); st.append((t, 1, float(r.choice([1.8, 2.6])), 0))
    t = 0
    while t < Y: t += r.uniform(4, 15); st.append((t, -1, float(r.choice([1.5, 3.])), 1))
    T = traffic2([10, X - 10], Y, st, z, single=False, manners=[1.25, 6.5], ground=gr); w = [weather(31, W, H, 95), weather(34, W, H, 110)]
    def m(p): q = p - [130, 210]; return q + np.c_[70 * w[0].at(q), 150 * w[1].at(q)]
    return trim([dict(p=m(p), w=[.45, .6][k], c=[RED, INK][k]) for p, k, a in T], W, H, 12), (W, H)
def q13_rooms_that_fill():
    "A few patient people divide the sheet. Then the restless are shut in with ink that hardly dries, and pace until they lose their temper."
    W, H = 900, 660; r = np.random.default_rng(17); F = []
    for s, u, v in ((3, .2, .55), (0, .36, .62), (1, .3, .86), (2, .2, .3)): e = lambda s, u: A([[u * W, -20], [W + 20, u * H], [u * W, H + 20], [-20, u * H]][s]); F.append(dict(t0=0, p=e(s, u), way=[e((s + 2) % 4, v)], kind=0, patient=True))
    for i, (p, g) in enumerate((((500, 90), (880, 640)), ((80, 380), (860, 120)), ((640, 400), (60, 60)), ((250, 330), (880, 400)), ((820, 560), (420, -10)), ((420, 600), (450, 20)), ((700, 120), (30, 600)))): F.append(dict(t0=2600 + i * 700, p=A(p, float), way=[A(g, float)], kind=1 + i % 3, reach=20., turn=.2))
    o = wet(W, H, F, 36000, dry=24000, gap=2.4, temper=250); print([len(p) for p, *_ in o]); return trim([dict(p=smooth(p), w=[.8, .6, .6, .6][k], c=[INK, RED, BLUE, ORANGE][k]) for p, k, _ in o], W, H, 12), (W, H)
def q14_one_person_more():
    "Three pens live through the same morning. In each of them there is one person more, who is not drawn. Dark is where nobody noticed."
    W, H = 860, 640; r = np.random.default_rng(29); F = []
    for i in range(54): s = int(r.choice([3, 3, 0, 2])); F.append(dict(t0=int(r.uniform(0, 5200)), p=edge_point(r, W, H, s), way=[A([W, H]) * [r.uniform(.3, .75), r.uniform(.15, .8)], edge_point(r, W, H, 1 if s == 3 else 2 - s if r.random() < .6 else 1)], kind=0, reach=26., turn=.2))
    X = [dict(t0=300, p=A([-20., 90.]), way=[[500, 330], [W + 20, 560]], kind=1), dict(t0=1500, p=A([W * .7, -20.]), way=[[420, 300], [120, H + 20]], kind=1), dict(t0=900, p=A([-20., 560.]), way=[[640, 420], [W + 20, 60]], kind=1)]; out = []
    for c, x in zip((YELLOW, MAGENTA, CYAN), X): out += [dict(p=smooth(p), w=.6, c=c) for p, k, _ in wet(W, H, F + [x], 11000, dry=3600, gap=2.6) if k == 0]
    return trim(out, W, H, 12), (W, H)
def q15_the_wall_that_dries_late():
    "One black hand crosses the whole sheet in ink that dries very late. The crowd comes before that, paces in front of it, over its own old pacing, and leaves when it can."
    W, H = 900, 660; r = np.random.default_rng(33); q = fit(hand("matisse", 7, 1.6, (0, 0, 500, 500)), (430, 70, 260, 500), 1.2)[0]; q = q if q[0][1] < q[-1][1] else q[::-1]; q = res(np.vstack([[q[0][0] - 60, -40], q, [q[-1][0] + 30, H + 40]]), 1.); print("wall", len(q)); F = [dict(t0=0, p=q[0], way=q[12::12], kind=0, reach=8., turn=.5, dry=13500)]
    for i in range(44): u = r.beta(2, 2); F.append(dict(t0=int(r.uniform(200, 9000)), p=A([-30., u * H]), way=[A([W + 30, np.clip(r.normal(.42, .2), .03, .97) * H])], kind=1 + int(r.random() < .35), turn=.2))
    o = wet(W, H, F, 16500, dry=1900, gap=2.3); return trim([dict(p=smooth(p), w=[.8, .45, .45][k], c=[INK, RED, BLUE][k]) for p, k, _ in o], W, H, 12), (W, H)
def q16_three_lives_of_a_jam():
    "One rush, on a sheet where time follows a Gesture hand. Three pens live through it; for each the way is shut at another moment."
    W, H = 940, 680; r = np.random.default_rng(14); c = hand("dance_thrusting", 17, 1.7, (150, 120, 640, 430))[0]; f, L = ribbon_map(c, lambda u: 90 + 150 * np.exp(-((u - .6) / .25) ** 2), 200); print("time", L); S = steps(200, 6, r, 3); st = []; t = 0.
    while t < L * .9: rush = np.exp(-((t / L - .4) / .09) ** 2); t += r.uniform(.6, 1.4) / (1 / 60 + rush / 9.); d = int(r.choice([1, -1])); st.append((t, d, float(r.choice([.5, .9, 1.6])), 0))
    out = []
    for c, (a, b, x0) in zip((ORANGE, BLUE, MAGENTA), ((.3, .36, 60), (.42, .5, 90), (.55, .66, 120))): out += [dict(p=f(p), w=.55, c=c) for p, k, _ in traffic2(S, L, st, lambda x, t: x0 < x < x0 + 40 and L * a < t < L * b, gap=2.8, fair=5, plat=1.9)]
    return trim(out, W, H), (W, H)
def q17_a_hand_that_waits_for_itself():
    "Three long Gesture hands on one sheet, each in ink of its own. Nobody may cross what is wet, not even their own line."
    W, H = 900, 680; F = []
    for i, (nme, sd, ln, box, dr, t0) in enumerate((("dance_thrusting", 11, 6.5, (70, 60, 700, 540), 9000, 0), ("hokusai", 5, 4., (330, 120, 500, 480), 3000, 2500), ("marden", 3, 3., (50, 90, 800, 500), 120, 14000))):
        q = res(hand(nme, sd, ln, box)[0], 1.); F.append(dict(t0=t0, p=q[0], way=q[9::9], kind=i, reach=7., turn=.4, dry=dr)); print(nme, len(q))
    o = wet(W, H, F, 42000, dry=0, gap=2.3); print([len(p) for p, *_ in o]); return trim([dict(p=smooth(p), w=[.8, .5, .5][k], c=[INK, BLUE, RED][k]) for p, k, _ in o], W, H, 12), (W, H)
if __name__ == "__main__": run(globals())
