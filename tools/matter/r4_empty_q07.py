"""q07: a fill as one of the strangers. Rooms of two crossing cloths; a few rooms are filled with echoes of ONE of their own lines,
and that room's other lines are taken away. What is left bare is held by lines, by fills, and by gaps."""
from r4_empty_lib import *; from ink import save
from shapely.geometry import LineString,Polygon,box; from shapely.ops import polygonize,unary_union,linemerge
from r4_empty_q03b import shorten; import solids_sewn_gen as G
def cloth(seed,c,s,to,rot=0):
    S,_=G.generate(seed); S=[np.asarray(v["p"] if isinstance(v,dict) else v) for v in S]; R_=np.array([[np.cos(rot),-np.sin(rot)],[np.sin(rot),np.cos(rot)]])
    return [((v-np.array(c))@R_.T)*s+np.array(to) for v in S]
def faces(S,size,close=3.):
    L_=[]
    for s in S:   # let ends reach a little so rooms close
        s=np.asarray(s); 
        if len(s)<2: continue
        a=s[0]-s[1]; b=s[-1]-s[-2]; a=a/(np.hypot(*a)+1e-9)*close; b=b/(np.hypot(*b)+1e-9)*close; L_.append(LineString(np.r_[[s[0]+a],s,[s[-1]+b]]))
    return [p for p in polygonize(unary_union(L_+[box(0,0,*size).exterior]))]
def lines(g):
    if g.is_empty: return []
    return [np.array(g.coords)] if g.geom_type=="LineString" else [q for h in getattr(g,"geoms",[]) for q in lines(h)]
def echo(face,line,gap,d0=0.,maxd=400):
    """parallels of a line, marched into the face until it is used up"""
    o=[]; d=d0; f=face.buffer(-.4)
    while d<maxd:
        g=(line if d==0 else line.buffer(d,quad_segs=24).exterior).intersection(f if d else face.buffer(.5)); q=[s for s in lines(linemerge(g) if g.geom_type=="MultiLineString" else g) if LineString(s).length>1.5]
        if not q and d>d0+3*gap: break
        o+=q; d+=gap
    return o
if __name__=="__main__":
    size=(700,480); S=cloth(3,(165,120),2.35,(300,215))+cloth(11,(150,110),1.5,(560,330),.5)
    F=sorted(faces(S,size),key=lambda f:-f.area); print([(i,round(f.area/3360,1),[round(v) for v in f.representative_point().coords[0]]) for i,f in enumerate(F[:22])])
    from PIL import ImageDraw as ID; from ink import draw
    im=draw(S,size,px=1400); d=ID.Draw(im); [d.text((f.representative_point().x*2,f.representative_point().y*2),str(i),fill="red",font_size=24) for i,f in enumerate(F[:22])]; im.save(W/"q07-faces.jpg")
