"""exceptions2, builder, third session (after the second amendment). New seeds 41, 58, 77 were named before running."""
import sys
sys.path.insert(0, "tools/matter")
from exceptions2_f_b1 import bring

if __name__ == "__main__":
    for sd in range(1, 9):
        bring(f"f-c-order-{sd}", sd)
    bring("f-c-one-4", 4, persons=1)
    bring("f-c-same-7-folds0", 7, persons=1, folds=0)
    bring("f-c-giant-31", 31, persons=1, giant=True, first_only=True)
    for sd in (41, 58, 77):
        bring(f"f-c-order-{sd}", sd)
