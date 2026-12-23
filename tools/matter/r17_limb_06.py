from r17_limb_lib import *
RU="#A8481C"; PE="#1D4C66"; W,H=420,594
# the two hard edges; rust lies left of the seam, petrol right of it; where they pass each other it is black, where they part it is paper
R_=[(330,-60,120),(312,20,170),(262,100,220),(214,180,205),(212,262,150),(238,340,140),(240,404,190),(212,470,150),(170,540,100),(140,650,60)]
G_=[(330,-60,20),(310.5,20,34),(238,92,60),(158,176,110),(150,268,190),(214,352,206),(238,404,150),(222,474,110),(188,540,150),(150,650,120)]
S=comb(R_,-1,1.,RU,.98,5.,2.2,1,70,least=48)+comb(G_,1,1.,PE,.98,7.,1.7,2,70,least=48)
S=[s for s in L.crop(S,(9,9,W-18,H-18)) if np.hypot(*np.diff(s["p"],axis=0).T).sum()>34]
if __name__=="__main__": print(show("06d",S,T,size=(W,H),boxes=[(160,150,120,90),(170,390,120,90)]))
if "save" in sys.argv: L.save("a04-the-black-nobody-drew",S,"Two limbs, rust and petrol, each packed at its flank and opening away from it. Where the flanks pass each other a black limb appears, and closes, and paper opens in its place.",T,size=(W,H))
