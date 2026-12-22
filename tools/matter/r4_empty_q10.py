"""q10: one unseen body lies across unrelated drawings; it is the only thing they share. Rooms it touches may fill, up to it."""
import sys; from r4_empty_solid import *; from shapely import affinity as af
size=(1000,700); rng=np.random.default_rng(5)
A=cloth(5,(150,110),3.3,(330,300),.25); body=max([g for g in solidify(A) if 180<g.centroid.x<420],key=lambda g:g.area)
body=af.rotate(body,62,origin="centroid"); x0,y0,x1,y1=body.bounds; f=1150/(x1-x0); body=af.scale(body,f,f*1.15,origin="centroid"); c=body.centroid; body=af.translate(body,470-c.x,360-c.y)
T=cloth(8,(75,110),2.0,(190,190),1.2)+cloth(14,(150,110),2.5,(650,250),.3)+cloth(30,(150,110),1.7,(420,560),-.5)+cloth(3,(165,120),1.1,(880,560),2.2)
if __name__=="__main__":
    P,ro=chambers(T,size); im=draw(T+[{"p":np.array(p.exterior.coords),"c":"#3AA99F","w":.8} for p in P]+[{"p":np.array(body.exterior.coords),"c":"#AF3029","w":2}],size,px=1800)
    from PIL import ImageDraw as ID; d=ID.Draw(im); [d.text((p.representative_point().x*1.8,p.representative_point().y*1.8),str(i),fill="red",font_size=26) for i,p in enumerate(P)]; im.save(W/"q10-map.jpg"); print([round(v) for v in body.bounds])
