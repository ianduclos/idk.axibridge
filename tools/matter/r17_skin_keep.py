"Save one kept try: r17_skin_keep.py q1 t5 a01-name 'why'"
import sys, importlib
import r17_skin_lib as Z
q, t, name, why = sys.argv[1:5]; m = importlib.import_module("r17_skin_" + q); r = getattr(m, t)(); Z.L.save(name, r[0], why, Z.T, r[2] if len(r) > 2 else Z.L.A2, dict(made_by=f"r17_skin_{q}.py {t}"))
