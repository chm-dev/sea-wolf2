import sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
import analyse_display as A
from analyse_display import reconstruct, load_scenario
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))
# candidate: for mode-4 boat rows (visible 20..23), the sub's hull = black (idx0->PF1=0)
img, meta = A.decode_frame(regions, sc["row_table"], fs)
# show what a "PF1=0 in those rows" change gives for the capture match
import copy
live = K.build_row_table(regions["disp"]); seq = K.row_lms_sequence(live)
regs = A._reg_table()
for r in (20,21,22,23):
    src=(r+1)%27; lms=seq[src]; buf,off = A.row_buffer(regions,lms); line0=list(buf[off:off+40])
    bad=0; tot=0; black=0
    for y in range(r*8, r*8+8):
        rl = dict(regs[y]); rl["PF1"]=0
        for x in range(320):
            ci, inv = K.mode4_pixel(line0, x, 0, y - r*8)
            if inv: ci = 3 - ci
            g = rl[("BK","PF0","PF1","PF2")[ci]]
            rgb = A.CMAP.get(g, (255,0,255))
            cr = ref.getpixel((x,y))
            tot += 1
            if rgb != cr: bad += 1
            if cr == (0,0,0): black += 1
    print("row", r, "mismatch", bad, "/", tot, "black px in capture", black)
