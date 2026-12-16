import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
pmg = regions["pmgmem"]
for name, off in (("P0",0x341C-0x3300),("P1",0x351C-0x3300),("P2",0x3620-0x3300),("P3",0x3720-0x3300)):
    b = pmg[off:off+8]
    print(name, " ".join(f"{x:02X}" for x in b), "".join(f"{x:08b} " for x in b))
# the sub in the capture (y160-174, x 64..127): draw the bits as seen: 9 rows of 64 px
