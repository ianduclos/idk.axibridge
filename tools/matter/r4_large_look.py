"""Contact sheets of real sources, and the two looks at a finished sheet: from five metres, and as crops."""
import sys, numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter
Image.MAX_IMAGE_PIXELS=None
R=Path(__file__).resolve().parents[2]; W=R/".local/matter/out/r4-large/work"; A=R/".local/matter/out/r4-large/all"
def tile(fs,out,cols=4,cell=480):
    rows=-(-len(fs)//cols); im=Image.new("RGB",(cols*cell,rows*(cell+16)),"#ddd"); d=ImageDraw.Draw(im)
    for i,f in enumerate(fs):
        t=Image.open(f); t.draft("RGB",(cell*2,cell*2)); t=t.convert("RGB"); t.thumbnail((cell-8,cell-8))
        x,y=i%cols*cell,i//cols*(cell+16); im.paste(t,(x+4,y+2)); d.text((x+4,y+cell),Path(f).stem[:50],fill="black")
    im.save(W/out,quality=85)
def far(name,crops=()):
    """left: 400px thumb enlarged 2x beside the blur an eye gets at 5 m; crops at full px"""
    im=Image.open(A/f"{name}.jpg"); t=im.copy(); t.thumbnail((400,400)); 
    b=im.convert("L").filter(ImageFilter.GaussianBlur(im.width/130)).resize((800,800*im.height//im.width))
    a=np.asarray(b,float); lo,hi=a.min(),a.max(); b=Image.fromarray(((a-lo)/(hi-lo+1e-6)*255).astype("uint8"))
    s=t.resize((800,800*im.height//im.width)); o=Image.new("RGB",(1610,s.height)); o.paste(s,(0,0)); o.paste(b.convert("RGB"),(810,0)); o.save(W/f"far-{name}.jpg")
    for i,(x,y) in enumerate(crops): im.crop((x,y,x+1000,y+700)).save(W/f"crop-{name}-{i}.jpg",quality=90)
if __name__=="__main__":
    if sys.argv[1]=="far": far(sys.argv[2],[tuple(map(int,c.split(","))) for c in sys.argv[3:]])
    else: tile(sys.argv[2:],sys.argv[1])
