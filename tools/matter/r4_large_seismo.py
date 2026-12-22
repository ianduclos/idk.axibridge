"""What makes the page-sized diagonals in a drum seismogram? crop + autocorrelation between neighbouring rows."""
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS=None
C=".local/gesture/corpus/earth/iceland-analog-seismograms/"; W=".local/matter/out/r4-large/work/"
o=[]
for n in ("ICMI-1996-09-29-1447","ICKR-1984-09-04-0137","ICSS-1975-12-20-2137","ICHF-1987-06-10-0842"):
    im=Image.open(C+n+".jpg").convert("L"); print(n,im.size)
    w,h=im.size; o.append(im.crop((w//2-450,h//2-450,w//2+450,h//2+450)))
s=Image.new("L",(1810,1810))
for i,c in enumerate(o): s.paste(c,(i%2*910,i//2*910))
s.save(W+"seismo-crops.jpg")
