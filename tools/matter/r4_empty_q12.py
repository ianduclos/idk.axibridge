"""q12: ownership changes hands along one edge. A heavy mass of lines meets one unseen body. At one end the lines follow the
body's edge (the ink owns it), at the other they run straight and are cut off by it (the blank owns it); between, one turns into the other."""
from r4_empty_q10 import *; from skimage.measure import find_contours; from skimage.draw import polygon2mask
G_=.5; H,Wd=int(size[1]/G_),int(size[0]/G_); yy,xx=np.mgrid[0:H,0:Wd]*G_
def mask(p): return polygon2mask((H,Wd),np.array(p.exterior.coords)[:,::-1]/G_)
def sdist(p,pad=300):
    n=int(pad/G_); m=polygon2mask((H+2*n,Wd+2*n),np.array(p.exterior.coords)[:,::-1]/G_+n); return ((ndi.distance_transform_edt(~m)-ndi.distance_transform_edt(m))*G_)[n:-n,n:-n]
if __name__=="__main__":
    b=af.translate(af.rotate(body,-38,origin="centroid"),70,-30); b=af.scale(b,.8,.95,origin="centroid"); d=sdist(b)
    # the mass has an unseen outline too: another cloth, larger than its place
    o=max(solidify(cloth(14,(150,110),4.2,(455,370),.9),4.),key=lambda g:g.area); print("mass",[round(v) for v in o.bounds],"body",[round(v) for v in b.bounds]); mo=mask(o)&(d>0)
    w=np.clip((xx+.35*yy-430)/330,0,1); w=w*w*(3-2*w)
    phi=w*d+(1-w)*(.35*xx+.94*yy-250+14*np.sin(xx/90))
    S=[]; gap=1.15; f=np.where(mo,phi,np.nan)
    for lv in np.arange(np.nanmin(f),np.nanmax(f),gap):
        for c in find_contours(f,lv):
            p=c[:,::-1]*G_
            if len(p)>8: S.append(p[::2] if len(p)>20 else p)
    print(len(S),sum(LineString(s).length for s in S)/1000,"m",mo.mean())
    save("r4-empty","q12-changing-hands",S,size=size,px=3200,params=dict(gap=gap,follow="right",cut="left"))
