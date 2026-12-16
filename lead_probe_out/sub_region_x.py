import sys
from pathlib import Path
from collections import Counter
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct, load_scenario, _reg_table, row_buffer
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))
live = K.build_row_table(regions["disp"]); seq = K.row_lms_sequence(live)
regs = _reg_table()
# For rows 20-23: the boat glyphs occupy cols 12..19 -> x 96..159. The capture black extends x 64..127 (left of glyphs).
# What is at x 64..96 on rows 20-21? It is sea (BK) per decode. In the capture it is BLACK. That region is not glyph!
# -> it must be a PMG player pixel (sphere shape rows above?) or...
# Check the capture rows 20-23 x 64..96 colour
for y in (160,162,166,170,174):
    print(y, [ref.getpixel((x,y)) for x in (66,70,80,90,94,98,102)])
