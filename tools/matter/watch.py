"""watch.py THREAD...: prints a line when a Matter helper finishes, blocks or stops."""
import json
import pathlib
import subprocess
import sys
import time
R = pathlib.Path(__file__).resolve().parents[2] / ".local/matter/out"
T = sys.argv[1:]
seen, idle = set(), {}
while True:
    done = 0
    for t in T:
        for flag in ("DONE", "BLOCKED"):
            f = R / t / flag
            if f.exists():
                done += flag == "DONE"
                k, m = (t, flag), f.read_text()[:300].replace("\n", " ")
                break
        else:
            try:
                d = json.loads(subprocess.run(["hc", "get", f"matter-{t}"], capture_output=True, text=True, timeout=20).stdout)
                d = d.get("terminal", d)
                s = d.get("status")
                s = s.get("state") if isinstance(s, dict) else s
                st = f"{d.get('state')} {s}"
            except Exception as e:
                st = f"unreadable {type(e).__name__}"
            idle[t] = 0 if st == "live working" else idle.get(t, 0) + 1
            if idle[t] < 6:      # two minutes not working before it counts
                continue
            k, m = (t, st), "stopped without DONE"
        if k not in seen:
            seen.add(k)
            print(f"{t}: {k[1]} - {m}", flush=True)
    if done == len(T):
        print("ALL DONE", flush=True)
        break
    time.sleep(20)
