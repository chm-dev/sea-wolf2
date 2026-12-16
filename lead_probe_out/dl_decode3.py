import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
disp = regions["disp"]
# format from docs: $054C-$054F = DL entries; the display list starts at $054C? disp region = $0500-$05FF → index 0x4C
i = 0x4C; row=0
while i < 0x100 and row < 40:
    b = disp[i]
    if b in (0x41, 0x42, 0x70):  # JVB, JMP, 8-blank
        print(f"${0x500+i:04X} {b:02X} {disp[i+1]:02X} {disp[i+2]:02X}  {'JVB' if b==0x41 else ('JMP' if b==0x42 else '8BLANK')}")
        i+=3 if b!=0x70 else 1
        if b==0x41: break
        continue
    if b&0x0F in (2,4) and b&0x40==0:
        print(f"${0x500+i:04X} mode{b&0x0F}{' dli' if b&0x80 else ''} lms=${disp[i+1]+(disp[i+2]<<8):04X}")
        i+=3
    else:
        print(f"${0x500+i:04X} {b:02X}"); i+=1
