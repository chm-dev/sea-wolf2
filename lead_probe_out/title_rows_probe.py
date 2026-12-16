import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct, row_buffer
from pathlib import Path
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
trace = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(trace, 1)
live = K.build_row_table(regions["disp"])
seq = K.row_lms_sequence(live)
for r in range(10, 20):
    src = (r+1)%27
    lms = seq[src]
    buf, off = row_buffer(regions, lms)
    codes = list(buf[off:off+40]) if buf else []
    kind = live[src]["kind"]
    # print modes and the raw codes
    print(f"vis {r} <- dl {src} {kind} lms={('$%04X' % lms) if lms else '-'}")
    print("   ", " ".join(f"{c:02X}" for c in codes))
