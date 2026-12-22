"""Matter r13, machine. REGISTER as a force. Two pens draw the same repeating sheet, but the second one's paper has grown (or turned, or been pulled).
The second plate is elastic and sticks where its marks fall exactly on the first plate's marks. It would rather be stretched than out of register, up to a point; then it slips by one whole repeat and sticks again.
Energy per area: K/2 |grad u - misfit|^2 + V (2 - cos 2pi ux/a - cos 2pi uy/b). u: how far the second plate has slipped from the first, mm. (Frenkel-Kontorova, in two directions.)
So the error does not spread evenly as in a moire: it gathers in walls. Known numbers, one direction: the slope in the middle of a wall is 2 sqrt(V/K); a wall is worth having above a misfit of (4/pi) sqrt(V/K), but cannot get in from a free edge until 2 sqrt(V/K)."""
from r13_machine_press import *

@nb.njit(cache=True)
def _relax(u, f, V, K, a, h, steps, fixed, mu):
    "Heun-free plain descent with a little momentum. f: misfit gradient, f[c, d] = wanted d u_c / d x_d. mu > 0: dry friction, a cell only moves when pushed harder than mu."
    ny, nx = u.shape[1:]; vel = np.zeros_like(u); two = 2 * np.pi; worst = 0.
    vm = max(V.max() * (two / min(a[0], a[1])) ** 2, 1e-9); dt = 1.6 / np.sqrt(8 * K / h ** 2 + vm)
    for it in range(steps):
        worst = 0.
        for c in range(2):
            for j in range(ny):
                for i in range(nx):
                    if fixed[j, i]: continue
                    w = u[c, j, i]; F = 0.
                    if i > 0: F += (u[c, j, i - 1] - w) / h + f[c, 0, j, i]
                    if i < nx - 1: F += (u[c, j, i + 1] - w) / h - f[c, 0, j, i + 1]
                    if j > 0: F += (u[c, j - 1, i] - w) / h + f[c, 1, j, i]
                    if j < ny - 1: F += (u[c, j + 1, i] - w) / h - f[c, 1, j + 1, i]
                    F = F * K / h - V[j, i] * two / a[c] * np.sin(two * w / a[c])
                    if mu > 0 and abs(F) < mu: vel[c, j, i] = 0.; continue
                    vel[c, j, i] = vel[c, j, i] * .97 + F * dt * .5
                    if abs(F) > worst: worst = abs(F)
        for c in range(2):
            for j in range(ny):
                for i in range(nx): u[c, j, i] += vel[c, j, i] * dt * .5
    return worst

def plate(W, H, a, misfit, K=1., V=1., h=1., steps=4000, m=0., start=None, fixed=None, mu=0.):
    """misfit(xy) -> (n, 2) the slip the second plate would have if nothing held it, mm. a = (repeat in x, repeat in y). V: a number or V(xy), how strongly the paper holds (0 = loose).
    Returns a function xy -> slip in mm, and the field."""
    nx, ny = int(W / h) + 1, int(H / h) + 1; Y, X = np.mgrid[:ny, :nx] * h; q = np.c_[X.ravel(), Y.ravel()].astype(float); free = misfit(q).T.reshape(2, ny, nx); f = np.zeros((2, 2, ny, nx))
    f[:, 0, :, 1:] = np.diff(free, axis=2) / h; f[:, 1, 1:, :] = np.diff(free, axis=1) / h; v = V(q).reshape(ny, nx).astype(float) if callable(V) else np.full((ny, nx), float(V)); u = (free.copy() if start is None else start.copy())
    w = _relax(u, f, v, K, A(a, float), h, steps, np.zeros((ny, nx), bool) if fixed is None else fixed, mu); s = np.hypot(*[(c / a_ - np.round(c / a_)) for c, a_ in zip(u, a)]) < .1; print(f"plate: left over force {w:.2g}, {s.mean():.0%} of the sheet in register, slip up to {np.abs(u).max():.1f} mm", flush=True)
    g = [Grid(np.pad(c, 0), W + h, H + h) for c in u]; return (lambda p: np.c_[g[0].at(p + h / 2), g[1].at(p + h / 2)]), u

def snap(A_, B_, W, H, misfit, K=30., reach=5., grip=1., h=4., rounds=40, along=.15, start=None):
    """Register for any drawing, not only repeating ones. Plate B is elastic and carries lines B_; every bit of it holds on to the nearest line of A_ that runs the same way, whether or not it is the right one.
    misfit(xy): where B would lie if nothing held it. reach: mm at which a hold gives up. K: stiffness. Alternates between finding holds and solving the sheet, as in non-rigid ICP."""
    from scipy.sparse import coo_matrix, identity, kron, diags
    from scipy.sparse.linalg import splu
    m = 40.; nx, ny = int((W + 2 * m) / h) + 1, int((H + 2 * m) / h) + 1; Y, X = np.mgrid[:ny, :nx] * h - m; g = np.c_[X.ravel(), Y.ravel()].astype(float); free = misfit(g); d1 = lambda n: diags([-np.ones(n), np.ones(n - 1)], [0, 1], shape=(n - 1, n)); G = [kron(identity(ny), d1(nx)), kron(d1(ny), identity(nx))]; Lp = sum(M.T @ M for M in G).tocsc() * K
    q = np.vstack([res(p, 1.5) for p in B_]); tq = np.vstack([np.gradient(res(p, 1.5), axis=0) for p in B_]); tq /= np.maximum(1e-9, np.hypot(*tq.T))[:, None]; w = Wire(A_, 1.); c = (q + m) / h; i = np.clip(c.astype(int), 0, [nx - 2, ny - 2]); f = c - i; rows_ = np.repeat(np.arange(len(q)), 4)
    P = coo_matrix((np.c_[(1 - f[:, 0]) * (1 - f[:, 1]), f[:, 0] * (1 - f[:, 1]), (1 - f[:, 0]) * f[:, 1], f[:, 0] * f[:, 1]].ravel(), (rows_, np.c_[i[:, 1] * nx + i[:, 0], i[:, 1] * nx + i[:, 0] + 1, (i[:, 1] + 1) * nx + i[:, 0], (i[:, 1] + 1) * nx + i[:, 0] + 1].ravel())), shape=(len(q), nx * ny)).tocsr(); u = free.copy() if start is None else start.copy()
    for r in range(rounds):
        now = q + P @ u; d, ix = w.k.query(now); to = w.p[ix]; same = np.abs((w.t[ix] * tq).sum(1)); hold = grip * (1 / (1 + (d / reach) ** 2)) ** 2 * np.clip((same - .8) / .2, 0, 1); S_ = diags(hold); lu = splu((Lp + P.T @ S_ @ P + identity(nx * ny) * 1e-7).tocsc()); new = lu.solve(Lp @ free + P.T @ (hold[:, None] * (to - q))); step = np.abs(new - u).max(); u = new
        if step < .02: break
    d = w.k.query(q + P @ u)[0]; print(f"snap: {(d < .5).mean():.0%} of the second plate's lines lie on a line of the first (before: {(w.k.query(q + P @ free)[0] < .5).mean():.0%}); {r + 1} rounds, last step {step:.2g} mm", flush=True)
    gr = [Grid(u[:, k].reshape(ny, nx), nx * h, ny * h) for k in (0, 1)]; return (lambda p: np.c_[gr[0].at(p + m + h / 2), gr[1].at(p + m + h / 2)]), u

def check():
    a, K, V = 10., 100., 1.; W = 600.; crit = 2 * np.sqrt(V / K)
    for k in (.6, .95, 1.1):   # free ends: walls come in through the edge only above the critical misfit, so start with none
        _, u = plate(W, 8, (a, a), lambda q: np.c_[q[:, 0] * crit * k, 0 * q[:, 0]], K, V, 1., 30000, start=np.zeros((2, 9, 601))); print(f"misfit {k} of critical: walls inside", round(float(u[0, 4, -1] - u[0, 4, 0]) / a, 2))
    x = np.arange(601) * 1.; s = np.zeros((2, 9, 601)); s[0] = a / (1 + np.exp(-(x - 300) / 5)); _, u = plate(W, 8, (a, a), lambda q: 0 * q, K, V, 1., 20000, start=s); sl = np.gradient(u[0, 4]).max(); print("steepest slope in a wall", sl, "theory", 2 * np.sqrt(V / K))
if __name__ == "__main__" and "check" in sys.argv: check()
