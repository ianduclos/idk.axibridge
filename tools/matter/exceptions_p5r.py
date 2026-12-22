import ink, exceptions_refusal as X
def r2(name, seed, **k):
    i = {}; s = X.sheet(seed, info=i, **k)
    ink.save("exceptions", name, s, seed=seed, params=k); print(name, i, flush=True)
