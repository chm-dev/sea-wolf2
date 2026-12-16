import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
d, regions = reconstruct(Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tests\data\atari_trace_title_attract.json"), 1)
disp = regions["disp"]
for i in range(0, 96, 16):
    print(f"{i:04X}: " + " ".join(f"{b:02X}" for b in disp[i:i+16]))
# find DLI-ing rows
row = K.build_row_table(disp)
for i, r in enumerate(row):
    if r.get("dli"):
        print("DLI row", i, r)
