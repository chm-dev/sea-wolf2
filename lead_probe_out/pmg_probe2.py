import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
pmg = regions["pmgmem"]
# dump 8-byte groups per 128-byte block (player shapes)
for base in range(0, len(pmg), 128):
    chunk = pmg[base:base+128]
    nz = [(i,c) for i,c in enumerate(chunk) if c]
    if nz: print(hex(base), nz[:30])
# where are HPOSP values? $302F-$3032 zero → written by the DLI $1462 from $302F; check $303B-$303E
blk = regions['blk']
print("303B-3E:", [hex(b) for b in blk[0x3B:0x3F]])
print("blk 0x2B-0x33:", [hex(b) for b in blk[0x2B:0x33]])
