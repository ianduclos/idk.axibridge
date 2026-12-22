"""watch_pairs.py theme=term,term ...: prints when a pair hands in, blocks, dies or goes quiet without DONE."""
import json
import pathlib
import subprocess
import sys
import time
R = pathlib.Path(__file__).resolve().parents[2] / ".local/matter/out"
P = {t: v.split(",") for t, v in (a.split("=") for a in sys.argv[1:])}
said, quiet = set(), {}


def tell(*k):
    if k not in said:
        said.add(k)
        print(*k, flush=True)


def state(n):
    try:
        d = json.loads(subprocess.run(["hc", "get", n], capture_output=True, text=True, timeout=20).stdout)
        d = d.get("terminal", d)
        s = d.get("status")
        return d.get("state"), s.get("state") if isinstance(s, dict) else s
    except Exception as e:
        return "unreadable", type(e).__name__


while True:
    for t, who in P.items():
        f = R / t / "DONE"
        if f.exists():
            tell(t, "DONE", f.read_text()[:300].replace("\n", " "))
            continue
        st = [state(n) for n in who]
        for n, (a, b) in zip(who, st):
            if a != "live" or b in ("blocked", "error"):
                quiet[n] = quiet.get(n, 0) + 1
                if quiet[n] == 3:
                    print(t, n, a, b, flush=True)
            else:
                quiet[n] = 0
        busy = any(b == "working" for _, b in st)
        quiet[t] = 0 if busy else quiet.get(t, 0) + 1
        if quiet[t] and quiet[t] % 9 == 0:       # three minutes with neither working
            print(t, "both idle without DONE", flush=True)
    if all((R / t / "DONE").exists() for t in P):
        print("ALL DONE", flush=True)
        break
    time.sleep(20)
