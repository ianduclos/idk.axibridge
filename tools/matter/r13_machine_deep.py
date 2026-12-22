"Matter r13, machine: how deep the paint lies in the saved marker sheets, and what lifting over buried ground does to depth and picture."
from r13_machine_order import *
from PIL import ImageDraw
def flat(S, W, H):
    im = Image.new("RGB", (W * 3, H * 3), PAPER); d = ImageDraw.Draw(im)
    for s in S: d.line([tuple(v) for v in s["p"] * 3], fill=s["c"], width=round(s["w"] * 3), joint="curve")
    return np.asarray(im, int)
for n in sys.argv[1:]:
    J = json.loads(next((B.OUT / T / "all").glob(n + "*.json")).read_text()); W, H = map(int, J["size"]); S = [dict(p=A(s["p"]), w=s["w"], c=s["c"]) for s in J["strokes"]]; R = lifted(S, W, H); print(n, "pixels that change:", f"{(np.abs(flat(S, W, H) - flat(R, W, H)).sum(2) > 60).mean():.2%}", B.ink_time(R))
