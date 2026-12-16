#!/usr/bin/env python3
"""Lead gameplay probe on the Atari: boot, START, joystick right/fire, dump state."""
import sys, time, json
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_live as al

import os
TOKEN = r"C:\Users\chm2\AppData\Local\Temp\dsh-7AMUZK\altirra-bridge-18976.token"
if len(sys.argv) > 1:
    TOKEN = sys.argv[1]
OUT = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out"

a = al.connect(TOKEN)
al.boot(a, 320)
def snap(tag):
    st = {
        "mode": a.peek(0x04C6, 1)[0],
        "player": a.peek(0x04C7, 1)[0],
        "level": a.peek(0x04CE, 1)[0],
        "tout": a.peek(0x04CC, 2).hex(),
        "s": a.peek(0x3000, 0x100).hex(),
        "z0": a.peek(0x1F00, 0x100).hex(),
    }
    print(tag, "mode", st["mode"], "player", st["player"], "level", st["level"], "tout", st["tout"])
    print(tag, "3000:", st["s"])
    print(tag, "1F00:", st["z0"])
    a.screenshot(path=OUT + "\\gp_" + tag + ".png")
    return st

snap("title")
al.press_consol(a, 'start')
a.frame(60)
snap("play60")
a.joy(0, 'right', False)
a.frame(30)
a.joy(0, 'centre', False)
snap("right30")
a.joy(0, 'right', True)
a.frame(20)
snap("rightfire20")
a.frame(15)
snap("rightfire35")
a.joy(0, 'centre', False)
a.frame(20)
snap("released")
a.close()
