"""quick look at hand-sized drawings to put on a packet (work only)"""
from r4_large_lib import *; from ink import draw; import solids_gen as G
from PIL import Image
S=Image.new("RGB",(4*480,3*350),"white"); i=0
for mk,sd in [("thicket",s) for s in (31,32,33,34,35,36)]+[("cores",41),("cores",42),("wall",43),("wall",44),("plates",45),("agree",46)]:
    o,sz=G.generate(sd,make=mk,rough=0,**({"near":1.25} if mk=="thicket" else {})); im=draw(o,sz,470,bg="#FFFCF0"); S.paste(im,(i%4*480,i//4*350)); i+=1; print(mk,sd,sz,round(ln(o)/1000,1),flush=True)
S.save(".local/matter/out/r4-large/work/sources.jpg")
