from nottext_core import look, ink
import sys
SC = "/private/tmp/claude-501/s/102515186205/scratchpad/"
look([n for n in sys.argv[2:] if (ink.ROOT/"nottext/all"/f"{n}.jpg").exists() or print("missing", n)], SC+sys.argv[1])
