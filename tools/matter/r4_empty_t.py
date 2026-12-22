import sys; from ink import draw; from r4_empty_lib import W
import solids_gen,solids_sewn_gen
for n,g in(("solids",solids_gen),("sewn",solids_sewn_gen)):
    for s in(3,8):
        S,z=g.generate(s); print(n,s,z,len(S)); draw(S,z,px=900).save(W/f"src-{n}-{s}.png")
