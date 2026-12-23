from r17_limb_lib import *
W,H=420,594; w=2.
big=shape([(176,-120),(92,20),(40,170),(34,300),(74,430),(150,560),(250,720),(560,700),(560,-80)]).intersection(shapely.box(9,9,W-9,H-9))
P=[(470,70,24),(396,110,34),(318,150,52),(262,220,66),(258,300,50),(300,362,22),(334,414,17),(318,474,34),(258,508,50),(196,500,34),(158,470,12)]
p,l,r=spine(P); limb=mass(p,l,r).intersection(big.buffer(-3)); n=norm(p)
N=46; S=[]
for v in np.linspace(-1,1,N):
    q=p+n*(np.where(v>0,l,r)*v*(1-w/2/np.minimum(l,r)))[:,None]; S.append(line(q,w,K,.02))
S=inside(L.crop(S,(9+w/2,9+w/2,W-18-w,H-18-w)),big)
g=big.difference(limb.buffer(-.7)); S+=inside(rows((9,9,W-18,H-18),2.1,w,K,np.radians(-24)),g)
if __name__=="__main__": print(show("05c",S,T,size=(W,H),boxes=[(230,200,110,82),(130,460,110,82)]))
if "save" in sys.argv: L.save("a03-found-inside-the-black",S,"One black too large for the paper, one pen. A second limb lies in it, only another direction of the same strokes; it doesn't quite fit its place, and the paper shows there.",T,size=(W,H))
