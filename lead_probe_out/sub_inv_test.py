import sys
from pathlib import Path
from collections import Counter
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct, load_scenario, _reg_table, row_buffer, CMAP
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))
live = K.build_row_table(regions["disp"]); seq = K.row_lms_sequence(live)
regs = _reg_table()
# Test: for boat rows, is the capture explained by index 0 -> PF1(0x00?) i.e. the codes are the inverse of what we read?
for r in (20, 21):
    src=(r+1)%27; lms=seq[src]; buf,off = row_buffer(regions,lms); line0=list(buf[off:off+40])
    for inv_mode in (0, 1):
        mism=0; tot=0
        for y in range(r*8, r*8+8):
            rl = regs[y]
            for x in range(320):
                ci, inv = K.mode4_pixel(line0, x, 0, y - r*8)
                if inv ^ inv_mode: ci = 3 - ci
                g = rl[("BK","PF0","PF1","PF2")[ci]]
                rgb = CMAP.get(g, (255,0,255))
                tot += 1
                if rgb != ref.getpixel((x,y)): mism += 1
        print("row", r, "invert-codes", inv_mode, "mismatch", mism, "/", tot)
