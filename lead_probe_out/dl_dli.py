import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
disp = regions["disp"]
# scan the DL for DLI entries (high nibble F) - print address & mode
for i, b in enumerate(disp):
    hi = b >> 4
    lo = b & 0x0F
    if hi == 0xF:
        print(f"${i:04X}: DLI word {b:02X} {disp[i+1]:02X} {disp[i+2]:02X} -> mode {lo}  LMS ${disp[i+1]|(disp[i+2]<<8):04X}" if lo in (2,4) else f"${i:04X}: DLI byte {b:02X}")
