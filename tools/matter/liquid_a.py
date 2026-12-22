"""liquid_a: first cheap probes, each a different way for a line to be a substance."""
from liquid_lib import *


def pour1(s):
    "one thread poured along one stroke, the hand slowing to a stop"
    p = [(15, 105), (285, 112)]
    o = pour(p, lambda t: 1.05*(1-t)**1.0+.02, lambda t: 5+5*t, np.random.default_rng(s), .02); put('a-pour1b', [o], pen=.35, seed=s)


def pour2(s):
    "a wandering hand; speed, and the height of the fall, change separately"
    g = np.random.default_rng(s); p = spline([(20, 40), (120, 20), (270, 60), (200, 120), (60, 90), (50, 180), (170, 170), (285, 195)], 900)
    n = 400; a = noise(n, 26, g); b = noise(n, 40, g); T = np.linspace(0, 1, n)
    o = pour(p, lambda t: np.clip(.45+.4*np.interp(t, T, a), .03, 1.1), lambda t: np.exp(1.3+.75*np.interp(t, T, b)), g, .03); put('a-pour2', [o], pen=.3, seed=s)


def mass(s):
    "one figure written 14 times by a pen with weight, whose spring goes from wire to syrup"
    g = np.random.default_rng(s); q = np.cumsum(g.normal(size=(11, 2))*[1, .9]+[.9, 0], 0); q -= q.mean(0); q *= [10, 7]/np.abs(q).max(0)*[12, 1.6]
    st = []
    for k in range(14):
        f = k/13; n = 5200; T = q[np.minimum((np.arange(n)*len(q)/n*1.04).astype(int), len(q)-1)]
        w = 2*np.pi*(9-7.2*f); z = .9-.83*np.sin(np.pi*f)**1.0 if f < .75 else .9-.83*np.sin(np.pi*f)+.9*(f-.75)*4
        x = T[0].copy(); v = np.zeros(2); o = []; dt = 1/900
        for i in range(n):
            v += dt*(w*w*(T[i]-x)-2*z*w*v+[0, 260*f**2]); x = x+dt*v; o.append(x)
        st.append(res(np.array(o), .4)+[150, 17+k*12.6])
    put('a-mass', st, seed=s)


def beads(s):
    "the line is the outline of a liquid thread: it necks, beads and lets go"
    from skimage import measure
    from scipy.ndimage import gaussian_filter
    k = 3; g = np.random.default_rng(s); im = np.zeros((218*k, 300*k)); Y, X = np.mgrid[:218*k, :300*k]/k
    p = spline([(18, 60), (90, 40), (160, 110), (240, 70), (282, 160)], 2000); d = np.linspace(0, 1, 2000)
    h = np.full(im.shape, 1e9); 
    from scipy.spatial import cKDTree
    D, I = cKDTree(p).query(np.column_stack([X.ravel(), Y.ravel()])); D = D.reshape(im.shape); t = d[I].reshape(im.shape)
    L = length(p); amp = np.clip((t-.12)*1.7, 0, 1.25); lam = 26; r = 5.5*(1+amp*np.cos(2*np.pi*t*L/lam+1.5*np.sin(t*9)))
    c = measure.find_contours(r-D, 0); st = [q[:, ::-1]/k for q in c if len(q) > 12]
    for f in (.55, .2):
        st += [q[:, ::-1]/k for q in measure.find_contours(r*f-D, .4) if len(q) > 12]
    put('a-beads', st, seed=s)


def fray(s):
    "a tight yarn that lets its fibres go"
    g = np.random.default_rng(s); p = spline([(12, 60), (90, 100), (170, 80), (230, 130), (290, 120)], 1500); d = np.gradient(p, axis=0); N = np.column_stack([-d[:, 1], d[:, 0]])/np.hypot(*d.T)[:, None]
    t = np.linspace(0, 1, 1500); st = []
    for k in range(26):
        a = 2*np.pi*k/26; tw = np.cumsum(.11*(1-t)**1.2); R = 2.6+0*t
        off = R*np.sin(tw+a); go = np.clip((t-g.uniform(.3, .75)), 0, 1)
        wild = np.cumsum(noise(1500, 60*g.uniform(.5, 2), g))*go*.05*g.uniform(.3, 1.6)
        end = int(1500*g.uniform(.72, 1)); st.append((p+N*(off+wild)[:, None]+np.outer(go**2*g.normal(0, 40), [0, 1]))[:end])
    put('a-fray', st, seed=s, pen=.25)


def stir(s):
    "a stiff ladder standing half in a liquid that has been stirred"
    g = np.random.default_rng(s); st = []
    for i in range(9): st.append(res(np.array([(70+i*20, 12), (70+i*20, 206)]), .15))
    for j in range(24): st.append(res(np.array([(70, 14+j*8.2), (230, 14+j*8.2)]), .15))
    V = [(g.uniform(60, 240), g.uniform(110, 200), g.choice([-1, 1])*g.uniform(700, 2200), g.uniform(9, 24)) for _ in range(7)]
    for x, y, G, c in V:
        for k in range(len(st)):
            p = st[k]; d = p-[x, y]; r2 = (d**2).sum(1); a = G/(r2+c*c)*np.exp(-r2/(5*c*c))*1/(1+np.exp(-(p[:, 1]-95)/5)); C, S = np.cos(a), np.sin(a)
            st[k] = np.column_stack([d[:, 0]*C-d[:, 1]*S, d[:, 0]*S+d[:, 1]*C])+[x, y]
    put('a-stir', st, seed=s, pen=.3)


if __name__ == '__main__': main([pour1, pour2, mass, beads, fray, stir])
