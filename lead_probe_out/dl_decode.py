import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
disp = regions["disp"]
# decode instructions starting at 0 (guess) using simple ANTIC decode with dli bit 7
i = 0
row = 0
while i < len(disp) and row < 30:
    b = disp[i]
    if b == 0: print(f"DL ${i:04X} blank(0) rows..."); break
    if b in (0x70,): print(f"${i:04X} 70 (8 blanks) dli={b>>7}"); i+=1; continue
    if b & 0x0F in (2,4) and (b & 0x40) == 0:
        mode = b & 0x0F
        lms = disp[i+1] + (disp[i+2]<<8)
        dli = bool(b & 0x80)
        print(f"${i:04X}: mode{mode} lms=${lms:04X} dli={dli}")
        i += 3
    else:
        print(f"${i:04X}: {b:02X}")
        i += 1
