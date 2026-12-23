from r15_debt_a4 import *
k = sys.argv[1]; show("a4" + k, wedge(*dict(b=(.012, 400.), c=(.0135, 1500.), d=(.017, 160.))[k]), boxes=[(200, 200, 120, 85), (420, 290, 120, 85)])
