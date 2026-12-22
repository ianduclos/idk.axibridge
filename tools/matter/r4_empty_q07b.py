from r4_empty_q07 import *
from skimage.segmentation import watershed; from skimage.measure import find_contours; from ink import draw; from shapely import prepared
def chambers(S,size,minr=9,ratio=.8):
    """rooms by depth: each blank up to its doors. polygons in mm"""
    m=raster([np.clip(s,-3,max(size)+3) for s in S],size); k=L/max(size); D=dist(m); ro=rooms(D,minr=minr*k,ratio=ratio); mk=np.zeros(m.shape,int)
    for i,q in enumerate(ro): mk[q["p"]]=i+1
    lab=watershed(-D,mk,mask=~m); P=[]
    for i in range(len(ro)):
        c=find_contours(np.pad(lab==i+1,1).astype(float),.5); c=max(c,key=len); g=Polygon((c[:,::-1]-1)/k).buffer(0); P.append(g if g.geom_type=="Polygon" else max(g.geoms,key=lambda a:a.area))
    return P,ro
def cutaway(S,regions,pad=1.6):
    z=unary_union(regions).buffer(pad); return [q for s in S if len(s)>1 for q in lines(LineString(s).difference(z)) if LineString(q).length>4]
def own(face,S,near=2.5):
    """the longest stretch of real line on the room's border"""
    b=face.buffer(near); c=[q for s in S if len(s)>1 for q in lines(LineString(s).intersection(b))]; return max((LineString(q) for q in c),key=lambda l:l.length)
if __name__=="__main__":
    size=(700,480); S=cloth(3,(165,120),2.35,(300,215))+cloth(11,(150,110),1.5,(560,330),.5); P,ro=chambers(S,size)
    from PIL import ImageDraw as ID
    im=draw(S+[{"p":np.array(p.exterior.coords),"c":"#3AA99F"} for p in P],size,px=1400); d=ID.Draw(im); [d.text((p.representative_point().x*2,p.representative_point().y*2),str(i),fill="red",font_size=24) for i,p in enumerate(P)]; im.save(W/"q07-chambers.jpg")
