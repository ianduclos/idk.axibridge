"""contact sheets of the scans, for looking"""
import sys, glob
from pathlib import Path
from PIL import Image, ImageDraw
R=Path(__file__).resolve().parents[2]
def sheet(files,out,cols=6,cell=330):
    rows=-(-len(files)//cols); im=Image.new("RGB",(cols*cell,rows*(cell+16)),"#888"); d=ImageDraw.Draw(im)
    for i,f in enumerate(files):
        t=Image.open(f).convert("RGB"); t.thumbnail((cell-6,cell-6)); x=i%cols*cell; y=i//cols*(cell+16)
        im.paste(t,(x+3,y+3)); d.text((x+4,y+cell),Path(f).stem+" %dx%d"%Image.open(f).size,fill="white")
    im.save(out,quality=88)
if __name__=="__main__":
    W=R/".local/matter/out/r4-empty/work"
    for c in ("matisse","hokusai","ingres"):
        sheet(sorted(glob.glob(str(R/f".local/gesture/corpus/{c}/*.jpg"))),W/f"scans-{c}.jpg")
