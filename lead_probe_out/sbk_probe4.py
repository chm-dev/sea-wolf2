import sys
from pathlib import Path
from collections import Counter, defaultdict
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
import analyse_display as A
from analyse_display import reconstruct, load_scenario, _reg_table, row_buffer
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))
live = K.build_row_table(regions["disp"]); seq = K.row_lms_sequence(live)
regs = _reg_table()
rt = sc["row_table"]

# Build the same lms/counters decode_frame uses
counters=[0]*27; lms=list(seq)
hi=[r for r in range(27) if rt[r].get("hscrol_idx") is not None]
for i,r in enumerate(hi):
    lms[r]=fs["x"][i]; counters[r]=fs["c"][i]

# For capture-black pixels on rows 20-23: screen code, raw glyph idx, final ci
print("=== capture-black pixels rows 20-23: by screen-code band & indices ===")
band = defaultdict(Counter)
for r in range(20,24):
    src=(r+1)%27
    kind = live[src]["kind"]
    l = lms[src]
    buf,off = row_buffer(regions,l)
    line0=list(buf[off:off+40])
    hscrol_px = 2*counters[src] if kind=="mode4" else 0
    for y in range(r*8,r*8+8):
        ly=y-r*8
        for x in range(320):
            if ref.getpixel((x,y))==(0,0,0):
                fx=x+hscrol_px; k=fx>>3
                code = line0[k] if 0<=k<40 else -1
                glyph=code&0x7F
                # raw glyph index at this pixel (scanline ly)
                gb=K.CHARSET_MODE4[glyph*8+ly] if glyph<128 else 0
                lp=(fx&7)>>1
                raw=(gb>>(6-2*lp))&3
                inv=1 if code&0x80 else 0
                fci=3-raw if inv else raw
                band[(code&0xF0, raw, inv, fci)][r]+=1
for k in sorted(band):
    print(f"codeband=${k[0]:02X} raw={k[1]} inv={k[2]} fci={k[3]}: rows {dict(band[k])}")

# Also: what screen codes exist on rows 20-23 in the sub x-range (x 40-200)?
print("\n=== screen codes present rows 20-23 (x 40-200) ===")
codes=Counter()
for r in range(20,24):
    src=(r+1)%27; l=lms[src]; buf,off=row_buffer(regions,l)
    line0=list(buf[off:off+40])
    for k in range(40):
        x=k*8
        if 40<=x<200 and line0[k]:
            codes[line0[k]]+=1
print({hex(c):n for c,n in codes.most_common()})