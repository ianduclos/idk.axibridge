"""Last turn: away from the contraption. No rings; readers may not say anything with wheels, blades or handles."""
import sys; import almost_6, almost_7; from almost_lib import *; from almost_7 import sheet, A, B, C, D, E_, BL, GR, RD, OR
MACH = """wheel tire rim bicycle tricycle cycling electric_fan whisk microphone cart shopping_cart stroller cage wagon mower barbell dumbbell tripod
light_bulb lamp headphones stethoscope gears airplane clock timepiece dial sundial frame computer phone luggage purse wheelchair golf_club wheelbarrow motorcycle
vehicle_toy scooter trombone saxophone guitar string_instrument brass_music musical_instrument woodwind circuit_board electric_guitar racquet syringe
axe sword scissors pen caliper hammer screwdriver razor eyeglasses train crane_construction diskette mailbox media portal megaphone lamppost ladder
engine_vehicle rocket helicopter car truck boat tennis bag chair stool table sofa bed desk keyboard piano drum camera television""".split()
almost_7.NAMES |= set(MACH)
K1 = ("plough", "wind", "spikes", "fuss", "sweep", "sweep", "sweep"); K2 = ("plough", "plough", "spikes", "sweep", "sweep", "fuss"); K3 = ("spikes", "sweep", "fuss", "sweep"); LONG = (420, 130)
J = {
 "1": lambda: sheet(81, "h81-no-machine", A, 3, 1.4, [.4, .4, 1.5], [ink.INK], [350, 500], 11, kinds=K1),
 "2": lambda: sheet(82, "h82-frieze", LONG, 4, 1.1, [.35, .35, .35, 1.8], [ink.INK], [350, 200], 13, kinds=K2),
 "3": lambda: sheet(83, "h83-spikes", B, 5, 1.3, [.4], [ink.INK, ink.INK, RD], [250, 400], 9, kinds=K3),
 "4": lambda: sheet(84, "h84-field", A, 2, 1.6, [.45, .45], [GR, ink.INK], [450, 150], 14, [None, (.42, .15, .66, .8)], kinds=K1),
 "5": lambda: sheet(85, "h85-spikes-one", E_, 1, 1, [.6], [ink.INK], [300], 16, kinds=K3),
 "6": lambda: sheet(86, "h86-tall", (130, 300), 3, 1.2, [.35, 1.2, .35], [ink.INK], [300], 10, [None, (.1, .3, .9, .55), None], kinds=K1)}
if __name__ == "__main__":
    for a in sys.argv[1:]: J[a]()
