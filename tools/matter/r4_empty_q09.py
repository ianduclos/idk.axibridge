"""q09: one page, every kind of owner. Rooms and doors come from cloths laid over each other; then each room is given an owner."""
import sys; from r4_empty_q07b import *
size=(1000,700)
def base(): return cloth(5,(150,110),3.3,(330,300),.25)+cloth(12,(150,110),2.3,(760,430),-.4)+cloth(21,(150,110),.8,(840,110),.9)
if __name__=="__main__":
    S=base(); P,ro=chambers(S,size); from PIL import ImageDraw as ID
    im=draw(S+[{"p":np.array(p.exterior.coords),"c":"#3AA99F","w":.8} for p in P],size,px=1800); d=ID.Draw(im); [d.text((p.representative_point().x*1.8,p.representative_point().y*1.8),str(i),fill="red",font_size=26) for i,p in enumerate(P)]; im.save(W/"q09-map.jpg"); print(len(P))
