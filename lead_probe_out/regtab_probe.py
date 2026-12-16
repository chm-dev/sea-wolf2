import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
d, regions = reconstruct(Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tests\data\atari_trace_title_attract.json"), 1)
blk = regions["blk"]
for a in range(0x15B2, 0x15C0):
    print(f"${a:04X} = ${blk[a-0x3000] if False else 0:02X}")
# regions keys
print(regions.keys())
# read from image memory: atari_dlkit load_image
IMG = K.load_image()
for a in range(0x15B2, 0x15C0):
    print(f"${a:04X} = ${IMG[a-0x400]:02X}")
