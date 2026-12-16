import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
d, regions = reconstruct(Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tests\data\atari_trace_title_attract.json"), 1)
# The DL byte layout: decode rows and DLI flags to map row numbers to VCOUNT
disp = regions["disp"]
# use K.build_row_table to find rows with dli
rt = K.build_row_table(disp)
for i, r in enumerate(rt):
    print(i, r.get("dl"), r.get("kind"), "dli", r.get("dli"), "lms", r.get("lms"))
