"""Save chosen drawings: python r13_eye_keep.py module function image-name 'why'"""
import importlib, sys
from r13_eye_lens import *
m, f, n, why = sys.argv[1:5]; s, size = getattr(importlib.import_module(m), f)(); s = [{**q, "p": res(q["p"], 1.2) if q["w"] >= 2 else q["p"]} for q in s]; final(n, s, size, why)
