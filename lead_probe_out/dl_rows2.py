import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct, load_scenario, row_buffer, _reg_table
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
live = K.build_row_table(regions["disp"]); seq = K.row_lms_sequence(live)
rt = K.build_row_table(regions["disp"])
for i, r in enumerate(rt):
    print(i, r.get("dl"), r.get("kind"), "lms", r.get("lms"))
