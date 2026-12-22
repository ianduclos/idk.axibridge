import ink, exceptions_refusal as X
from exceptions_p5r import r2
r2("o-14-joint-0", 71, lots=6, legs=9, hearings=1, patience=None, vacancy=.1)
r2("o-14-joint-4", 71, lots=6, legs=9, hearings=1, patience=None, vacancy=.1, joint=4)
r2("o-14-joint-4-wind-one", 71, lots=6, legs=9, hearings=2, patience=4, vacancy=.1, joint=4, winding=1)
r2("o-14-joint-6-a", 72, lots=9, legs=12, hearings=2, patience=4, joint=6, winding=1)
r2("o-14-joint-6-b", 73, lots=3, legs=12, hearings=3, patience=6, joint=6, winding=1)
r2("o-14-joint-6-c", 74, lots=12, legs=12, hearings=1, patience=3, joint=6, winding=1)
r2("o-15-hearings-24", 75, lots=5, legs=6, hearings=24, adjournment=1.6, patience=None, joint=2)
r2("o-15-hearings-60", 76, lots=2, legs=5, hearings=60, adjournment=1.5, patience=None, joint=2)
r2("o-15-lots-60", 77, lots=60, legs=7, hearings=1, patience=None, setback=(1., 5.), joint=2)
r2("o-15-lots-150", 78, lots=150, legs=7, hearings=1, patience=None, setback=(.5, 2.), joint=1)
r2("o-15-long-legs", 79, lots=7, legs=6, hearings=1, patience=None, leg=(150., 700.), joint=3)
r2("o-15-short-legs", 80, lots=4, legs=60, hearings=1, patience=None, leg=(10., 60.), joint=30, vacancy=0)
