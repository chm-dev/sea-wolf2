import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
IMG = K.load_image()
# search image for writes to D008..D00B / D01B / D01C: search bytes 8D 08 D0 etc.
data = IMG
for pat, name in ((b"\x8D\x08\xD0","SIZEP0"),(b"\x8D\x09\xD0","SIZEP1"),(b"\x8D\x0A\xD0","SIZEP2"),(b"\x8D\x0B\xD0","SIZEP3"),(b"\x8D\x1B\xD0","PRIOR"),(b"\x8D\x1C\xD0","GRACTL"),(b"\x8D\x01\xD0","HPOSP1")):
    i = data.find(pat)
    print(name, hex(i+0x400) if i>=0 else None)
