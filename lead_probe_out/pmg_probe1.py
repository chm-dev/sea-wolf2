import sys
from pathlib import Path
from collections import Counter
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct, load_scenario, _reg_table, row_buffer, decode_frame
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
blk = regions["blk"]
# HPOSP0-3 = $302F-$3032 in blk
print("blk 2F-32 (HPOSP):", [hex(b) for b in blk[0x2F:0x33]])
print("colt:", [hex(b) for b in regions["colt"]])
pmg = regions["pmgmem"]
print("pmgmem len", len(pmg))
# search for the sub/ship shape bytes: gold ship at $3620?
# dump non-zero chunks of pmgmem
nz = [(i, pmg[i]) for i in range(len(pmg)) if pmg[i]]
print("nonzero pmgmem bytes:", len(nz), nz[:40])
