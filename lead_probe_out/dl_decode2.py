import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
disp = regions["disp"]
print(len(disp))
print(" ".join(f"{b:02X}" for b in disp[:96]))
print(" ".join(f"{b:02X}" for b in disp[0x100:0x160]))
