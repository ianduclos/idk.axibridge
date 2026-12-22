"""rope_final: re-render the chosen sheets from their logged geometry (points thinned to 0.04 mm), and the run sheet."""
import json, shutil
from PIL import Image
from shapely.geometry import LineString
from rope import *
PICK = ['run-past-25', 'f-past-7', 'g-two-1', 'g-heavy-1', 'g-wound-1', 'e-mill']
A = ROOT/'rope/all'; F = ROOT/'rope/final'; F.mkdir(exist_ok=True)
for n, k in enumerate(PICK, 1):
    d = json.loads((A/f'{k}.json').read_text()); st = []
    for s in d['strokes']:
        q = np.array(LineString(s['p']).simplify(.04).coords)
        st.append({**s, 'p': q})
    f = A/f'final-{k}.jpg'
    if not f.exists(): save('rope', f'final-{k}', st, d['size'], seed=d['seed'], params=dict(source=k, was=d['params']), px=2000)
    shutil.copy(f, F/f'rope-{n}.jpg')
c = 760; im = Image.new('RGB', (3*c, 3*c), '#E6E4D9')
for n, s in enumerate(range(21, 30)):
    t = Image.open(A/f'run-past-{s}.jpg'); t.thumbnail((c-24, c-24)); im.paste(t, ((n % 3)*c+(c-t.width)//2, (n//3)*c+(c-t.height)//2))
im.save(F/'rope-run.jpg', quality=88)
