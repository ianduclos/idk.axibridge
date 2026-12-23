"Save one kept try: r18_skin_keep.py module function name 'why'"
import sys, importlib
import r18_lib as L8
m, f, name, why = sys.argv[1:5]; r = getattr(importlib.import_module(m), f)(); L8.save(name, r[0], why, "r18-skin", r[1], dict(made_by=f"{m}.py {f}"))
