import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
IMG = K.load_image()
for a in range(0x1F6A, 0x1F76):
    print(hex(a), hex(IMG[a-0x400]))
