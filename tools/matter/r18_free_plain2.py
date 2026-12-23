from r18_free_plain import *
def m1():   # l4: the wedge comes lower, the hollow is wider, the crumb lies on the wedge's own line, below its point
    return [con(2293, 470, (62, 306), 30), con(2844, 470, (500, 92), 200), con(1987, 30, (246, 372), 40)], L.A2
def m2():
    return [con(2293, 500, (50, 330), 22), con(2844, 440, (520, 80), 196), con(2834, 40, (330, 372), 160)], L.A2
def m3():   # l8: cut slid; foot piece farther, needle smaller
    a, b = half(con(2293, 600, (250, 150), 200), (225, 200), 96); a, b = sorted([a, b], key=lambda q: -q.area); return [slid(a, 96, -60), slid(b, 96, 215), con(2411, 96, (330, 520), 20)], ST
def m4():   # l3
    return [con(2826, 560, (196, 116), 170), con(1924, 74, (330, 540), 10), con(2567, 260, (70, 470), -20)], ST
def m5():   # l1, cleaner: notch deep from below, its piece far right low, a needle
    g = con(2201, 660, (170, 110), 12); b, c = bite(g, con(2834, 170, (300, 260), 20), (500, 330), 118); return [b, c, con(2465, 86, (520, 70), 40)], L.A2
def m6():   # l9
    return [con(2014, 740, (430, 400), -14), con(2834, 38, (62, 58), 10), con(2533, 150, (190, 170), 150)], L.A2
def m7():   # two halves of one cut at opposite corners of the same line, a crumb where they would have met
    a, b = half(con(2826, 620, (300, 210), 100), (300, 210), 28); return [slid(a, 28, 200), slid(b, 28, -200), con(1987, 26, (312, 196), 10)], L.A2
def m8():
    a, b = half(con(2014, 700, (210, 300), 60), (210, 300), 74); return [slid(a, 74, -230), slid(b, 74, 210), con(2782, 44, (330, 330), 0)], ST
def m9():   # standing: long straight side, a tiny one stands on its line far up
    a, b = half(con(2576, 640, (120, 420), 60), (175, 420), -80); g = a if a.centroid.x < b.centroid.x else b; return [g, con(1924, 60, (292, 96), -30), con(2533, 150, (340, 480), 60)], ST
def m10():  # big calm belly left, three times smaller each time towards the right edge, the last one turned
    return [con(2389, 620, (150, 250), 60), con(2332, 200, (440, 110), 160), con(1987, 40, (520, 340), 0)], L.A2
def m11():
    return [con(2887, 640, (430, 130), 160), con(2411, 300, (130, 330), 8), con(2834, 40, (80, 90), -30)], L.A2
def m12():
    return [con(2332, 700, (150, 120), 200), con(1996, 230, (330, 440), 20), con(2782, 40, (90, 500), 0)], ST
if __name__ == "__main__": draw([m1, m2, m3, m4, m5, m6, m7, m8, m9, m10, m11, m12], SC + "plain.png")
