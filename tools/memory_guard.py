"""Stops our own heavy processes before they take the Mac down (it froze twice on 23 and 24 December 2026).
    python3 tools/memory_guard.py PATTERN [PATTERN ...] [--each GB] [--sum GB] [--free PERCENT]
Looks every second at processes of this user whose command line holds a pattern, never at anything else. Kills one above --each,
the largest when all together are above --sum, and all of them when the system reports less than --free percent memory left.
Every kill is printed. Runs until stopped."""
import argparse, os, signal, subprocess, time
p = argparse.ArgumentParser(); p.add_argument("patterns", nargs="+"); p.add_argument("--each", type=float, default=5); p.add_argument("--sum", type=float, default=10); p.add_argument("--free", type=int, default=20); a = p.parse_args()
def ours():
    out = []
    for l in subprocess.run(["ps", "-U", str(os.getuid()), "-o", "pid=,rss=,comm=,command="], capture_output=True, text=True).stdout.splitlines():
        pid, rss, rest = l.split(None, 2)
        name = os.path.basename(rest.split()[0]); heavy = name.lower().startswith(("python", "rustc", "cargo", "finish-run", "axengine", "axibridge", "ld"))
        if heavy and int(pid) != os.getpid() and "memory_guard" not in rest and any(q in rest for q in a.patterns): out.append((int(rss) / 2 ** 20, int(pid), rest[:120]))
    return sorted(out, reverse=True)
def stop(x, why):
    print(time.strftime("%H:%M:%S"), f"stopped {x[1]} at {x[0]:.1f} GB ({why}): {x[2]}", flush=True)
    try: os.kill(x[1], signal.SIGKILL)
    except ProcessLookupError: pass
print("guarding", a.patterns, flush=True)
while True:
    P = ours(); free = int(subprocess.run(["sysctl", "-n", "kern.memorystatus_level"], capture_output=True, text=True).stdout or 100)
    if P and free < a.free:
        for x in P: stop(x, f"system at {free} % free")
    else:
        for x in P:
            if x[0] > a.each: stop(x, "one process too large")
        if P and sum(x[0] for x in P) > a.sum: stop(P[0], "together too large")
    time.sleep(1)
