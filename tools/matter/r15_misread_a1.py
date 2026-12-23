"""a, question 1: does the reader read? Six bars, honestly drawn, then four lines rubbed out and one bar on top at one end only."""
from r15_misread_lines import *
def bars():
    it = [((180, 130), (150, 26, 40), rot(.5, .6, .35)), ((390, 250), (165, 30, 30), rot(-.6, .75, -.5)), ((250, 280), (130, 38, 26), rot(.4, -.7, -.15)), ((420, 130), (95, 44, 34), rot(.7, .5, .9)), ((300, 190), (60, 48, 50), rot(.6, .65, .2))]
    return Graph(boxes(it))
if __name__ == "__main__":
    G = bars(); D, n = G.waltz(); print(len(G.V), len(G.E), len(G.R), "rounds", n, "empty", sum(not d for d in D.values()), "left", [len(d) for d in D.values()], G.kind)
    r = G.read(); print("split", r.split); r.debug("a1-honest")
