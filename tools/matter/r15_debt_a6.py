"""a, Q6: length again, but paid in one go. Rows run straight and owe; at a deadline the whole debt is spent in one fall, there and back, as long as the row has owed."""
from r15_debt_lib import *
def hair(x, y, d, r, n=10):
    "Down at x, a round turn, up again: d deep, 2r wide, small round corners."
    q = min(r, d / 3); t = np.linspace(0, np.pi / 2, n)
    a = np.stack([x - r - q + q * np.sin(t), y + q - q * np.cos(t)], 1); b = np.linspace(np.pi, 0, 2 * n); c = np.stack([x + r * np.cos(b), y + d - r + r * np.sin(b)], 1); e = a[::-1] * [-1, 1] + [2 * x, 0]
    return np.vstack([a, c, e])
def a06(lines, rate=1.1, pitch=3., y0=38, n=66, x0=30, x1=564, r=.5, w=.4, c="#100F0F", floor=400):
    S = []; low = 0
    for j in range(n):
        y = y0 + j * pitch; q = [[[x0, y]]]; last = x0
        for f in lines:
            x = float(np.interp(j / (n - 1), *zip(*f))); d = (x - last) * rate / 2
            if x > x1 - 3: continue
            if d > 2.5: q.append(hair(x, y, min(d, floor - y), r)); low = max(low, y + d)
            last = max(last, x)
        q.append([[x1, y]]); S.append(dict(p=np.vstack(q), w=w, c=c))
    print("lowest", low); return S
LN = [[(0, 78), (1, 208)], [(0, 352), (.55, 300), (1, 222)], [(0, 392), (.3, 420), (1, 548)]]
if __name__ == "__main__": show("a6", a06(LN), boxes=[(90, 50, 120, 85), (280, 180, 120, 85)])
