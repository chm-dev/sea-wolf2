# PRIOR may be set by the OS/SDK init. Search the whole 400-BFFF image for 8D 1B D0 / D40F etc.
from pathlib import Path
import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
IMG = K.load_image()
base = 0x400
for pat, name in ((b"\x8D\x1B\xD0","PRIOR"),(b"\x8D\x1C\xD0","GRACTL"),(b"\x8D\x08\xD0","SIZEP0")):
    i = IMG.find(pat)
    print(name, hex(i+base) if i>=0 else None)
