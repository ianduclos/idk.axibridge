"""exceptions2, builder, second session (after the first amendment)."""
import sys
sys.path.insert(0, "tools/matter")
from exceptions2_f_b1 import bring

if __name__ == "__main__":
    w = sys.argv[1:] or ["one", "order", "fold", "appeal", "giant"]
    if "one" in w:
        for sd in range(1, 7):
            bring(f"f-b-one-{sd}", sd, persons=1)
    if "order" in w:
        for sd in range(1, 9):
            bring(f"f-b-order-{sd}", sd)
    if "fold" in w:
        for n in (0, 1, 3):
            bring(f"f-b-same-7-folds{n}", 7, persons=1, folds=n)
    if "appeal" in w:
        for n in (0, 60):
            bring(f"f-b-same-9-appeals{n}", 9, appeals=n)
    if "giant" in w:
        bring("f-b-giant-31", 31, persons=1, giant=True, first_only=True)
