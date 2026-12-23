import sys
from r15_debt_lib import *
if sys.argv[1] == "1":
    from r15_debt_a1 import a01; keep("a01-what-was-refused-is-paid-later", a01(), "Every row owes the same ink all the way; where the pen may not land the debt grows, and it is paid at once behind the empty place.")
if sys.argv[1] == "2":
    from r15_debt_a2 import a02; keep("a02-three-pens-owe-one-colour", a02(), "Three pens owe the same brown all over the sheet; each is refused in one place, the others pay with the wrong ink and it pays late.", (420, 594))
if sys.argv[1] == "3":
    from r15_debt_a4 import wedge; keep("a03-with-interest", wedge(.012, 400.), "The debt earns interest: narrow gaps are paid back, wider ones never, the pen goes back over itself, and where the debt passes a limit the row stops for good.")
if sys.argv[1] == "4":
    from r15_debt_a6 import a06, LN; keep("a04-paid-in-one-fall", a06(LN, rate=1.0), "Each row is one unbroken line that owes length; at every deadline it spends all of it in one fall, exactly as long as it has owed.")
