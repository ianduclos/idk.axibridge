from r17_limb_lib import *
W,H=594,420; BD="#7C9A8E"
# a stiff plate, partly outside the paper; every corner is meant
plate=[(-90,86),(214,44),(230,176),(262,172),(246,40),(566,-4),(500,352),(172,398),(158,300),(-90,334)]
P=shapely.Polygon(plate); q=res(A(plate+[plate[0]],float),.5)[:-1]
mm=(6,10,16,24,34,46,60,76,95); M=A([gaussian_filter1d(q,k/.5,axis=0,mode="wrap") for k in mm])
def memory(f):                                                                   # sharp on the left, vaguer and vaguer to the right
    k=np.interp(np.clip(f*np.interp(q[:,0],[0,150,300,560],[9,15,30,62]),6,95),mm,np.arange(len(mm))); i=np.minimum(k.astype(int),len(mm)-2); u=(k-i)[:,None]; n=np.arange(len(q)); return shapely.Polygon(M[i,n]*(1-u)+M[i+1,n]*u).buffer(0)
def lay(g): return translate(rotate(g,-1.6,origin=(120,330)),0,3)                 # and it was not laid quite straight
page=shapely.box(10,10,W-10,H-10); soft=lay(memory(1)).intersection(page); PP=P.intersection(page)
out=[g for g in shapely.get_parts(PP.difference(soft).buffer(-.35).buffer(.35)) if g.area>30]; out.sort(key=lambda g:-g.area)
for i,g in enumerate(out): print(i,round(g.area),np.round(g.centroid.coords[0]),np.round(g.bounds))
S=field(np.radians(-7.5),2.1,lambda z,j,x: shapely.contains_xy(soft,z[:,0],z[:,1]),.3,BD)
for i,g in enumerate(out):
    if i==1: g=translate(rotate(g,13,origin=(228,160)),2,2)                     # one of them has come loose and jams the notch
    S+=solid(g,1.,K,np.radians(60))
for f in (1.3,1.65,2.1): 
    b=lay(memory(f)).exterior.intersection(soft.intersection(PP).buffer(-.6))
    for g in shapely.get_parts(shapely.line_merge(b) if b.geom_type=="MultiLineString" else b):
        if g.geom_type=="LineString" and g.length>12: S.append(line(silk(shapely.get_coordinates(g),7),.3,K))
if __name__=="__main__": print(show("10c",S,T,boxes=[(180,20,120,90),(440,270,120,90)]))
if "save" in sys.argv: L.save("a08-short-of-the-corners",S,"A stiff plate was laid in a place remembered softly, better on the left than on the right. The pale body fits; black is only the corners that do not, and one of them has come loose and jams the notch.",T)
