"""context, Opus, second turn, pushed: rows taken over, bodies in quotation."""
from context_o_2 import *
from context_o_2 import toll, quote, rows_take, full, body, run, W, H

def lines_of(gen, seed, wide=150, stretch=True, **p):
    z = rall([q for q in mat(gen, seed, **p)[0] if len(q) > 3], .2); z = fit(z, (8, 8, 292, 210), True); return sorted([q for q in z if np.ptp(q[:, 0]) > wide], key=lambda q: np.median(q[:, 1]))
SILT = lambda s, **k: lines_of("fill_silt_gen", s, settle=0, dropped=0, second="no", **k)
DR = lambda s, **k: lines_of("liquid_drift_gen", s, joined="yes", **k)
FILL = lambda s, **k: lines_of("fill_gen", s, nibs=1, silence=0, buried=0, **k)
B = lambda g, s, box=(20, 8, 280, 210): full(g, s, box, False)

def o24a(): return rows_take(SILT(4), DR(9003), body(B("liquid_gen", 9003), 7), N=44)
def o24b(): return rows_take(FILL(12, across=22), SILT(9), body(B("contraption_signs_gen", 9010), 1), N=30, ya=.8, yb=1.2)
def o24c(): return rows_take(DR(9011), DR(9002), body(B("loose_gen", 9002), 3), N=26, sharp=4, ya=1.4, yb=1.4)
def o24d(): return rows_take(SILT(21, size=11), SILT(21, size=4), body(B("xray_gen", 9001), 6), N=26)
def o24e(): return rows_take([A([[8., 0], [292, 0]])] * 2, DR(9011), body(B("contraption_gen", 9009), 5), N=54, yb=1.1)
def o24f(): return rows_take(DR(9012), FILL(5, across=30), body(B("volume_gen", 9012), 6), N=40, sharp=2)
def o24g(): return rows_take(SILT(4), DR(9010), body(B("contraption_gen", 9005), 8), N=9, ya=3, yb=3.2, m=30)
def o25a(): return quote(full("liquid_drift_gen", 9007), [A([[12., y], [288, y]]) for y in np.linspace(16, 202, 24)] , piece=23, flat=4, fresh=1.5)
def o25b(): return quote(full("contraption_gen", 9003) + full("liquid_drift_gen", 9001), old("contraption", "a08-threaded")[0], piece=30, flat=5, fresh=.6)
def o25c(): return quote(full("liquid_drift_gen", 9004), B("contraption_gen", 9009), piece=13, flat=3, fresh=.3)
def o25d(): return quote(full("liquid_drift_gen", 9009), full("vectors_gen", 9002, (12, 10, 288, 208)), piece=18, flat=6)
def o25e(): return quote(full("vectors_gen", 9006), B("xray_gen", 9012), piece=17, flat=4, fresh=.5)
if __name__ == "__main__": run(sys.argv[1:], globals())
