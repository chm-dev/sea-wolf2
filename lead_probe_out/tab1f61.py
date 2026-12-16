import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
IMG = K.load_image()
# $1F61 table 9 bytes (index 8..0): the OS colour shadows $02C0-$02C8 = COLPM0..3, COLPF0..2, COLBK?
print("1F61-1F69:", [hex(IMG[a-0x400]) for a in range(0x1F61, 0x1F6A)])
