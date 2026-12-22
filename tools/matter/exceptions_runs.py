"""The two run sheets: seeds 1 to 12 of each generator, in order, unpicked."""
from PIL import Image
import ink
D = ink.ROOT / "exceptions"
for pre, out in (("o-round", "exceptions-run"), ("o-refusal", "exceptions-refusal-run")):
    im = Image.new("RGB", (2440, 1830), "#E6E4D9")
    for i in range(12):
        t = Image.open(D / f"all/{pre}-{i + 1:03d}.jpg"); t.thumbnail((590, 590))
        im.paste(t, (i % 4 * 610 + (610 - t.width) // 2, i // 4 * 610 + (610 - t.height) // 2))
    im.save(D / "final" / f"{out}.jpg", quality=88)
ink.sheet("exceptions")
