import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct, load_scenario, row_buffer
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
live = K.build_row_table(regions["disp"]); seq = K.row_lms_sequence(live)
for r in (10, 11, 20, 21, 22, 23):
    src = (r+1)%27; lms = seq[src]
    buf, off = row_buffer(regions, lms)
    codes = list(buf[off:off+40])
    nz = [(i, hex(c)) for i, c in enumerate(codes) if c]
    print("vis", r, "codes", nz)
