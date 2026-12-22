"""quick tile of named renders for looking: rope_look.py out.jpg name name ..."""
import sys
from PIL import Image
from rope import ROOT
o, *n = sys.argv[1:]; c = 2; ims = [Image.open(ROOT/'rope/all'/f'{k}.jpg') for k in n]
for i in ims: i.thumbnail((1000, 1000))
w = max(i.width for i in ims); h = max(i.height for i in ims); r = -(-len(ims)//c)
im = Image.new('RGB', (c*w+10, r*(h+10)), '#aaa')
for k, i in enumerate(ims): im.paste(i, ((k % c)*(w+10), (k//c)*(h+10)))
im.save(o)
