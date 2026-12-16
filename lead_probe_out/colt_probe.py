import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
colt = regions.get("colt")
print("colt len", len(colt) if colt else None)
if colt:
    for a in range(0, min(len(colt), 64)):
        pass
    # print first bytes
    print(" ".join(f"{b:02X}" for b in colt[:64]))
# also check pmgmem
pmg = regions.get("pmgmem")
print("pmgmem len", len(pmg) if pmg else None)
if pmg: print(" ".join(f"{b:02X}" for b in pmg[:64]))
