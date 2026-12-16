import sys, json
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

print("=== frame_state rows 19-24 ===")
rt = sc["row_table"]
for r in range(19,25):
    print(f"row {r}: dl={rt[r]['dl']} kind={rt[r]['kind']} hscrol_idx={rt[r].get('hscrol_idx')}")
print("fs x:", fs.get("x"))
print("fs c:", fs.get("c"))

# glyph bytes for glyphs 0x38-0x40 and 0x00
print("\n=== CHARSET_MODE4 glyphs ===")
for g in [0x00, 0x38,0x39,0x3A,0x3B,0x3C,0x3D,0x3E,0x3F,0x40]:
    rows = [K.CHARSET_MODE4[g*8+ly] for ly in range(8)]
    print(f"glyph ${g:02X}:", ' '.join(f'{b:02X}' for b in rows))

# decode glyph byte -> 4 logical color indices
def glyph_indices(byte):
    return [(byte >> (6-2*lp)) & 3 for lp in range(4)]

# For sub rows 20-21, show per-logical-pixel: glyph index, capture colour
print("\n=== sub region rows 20-21: logical pixel -> capture colour ===")
for r in range(20,22):
    src=(r+1)%27; lms=seq[src]; buf,off = row_buffer(regions,lms)
    line0=list(buf[off:off+40])
    # find non-zero codes
    nz = [(i,c) for i,c in enumerate(line0) if c]
    print(f"row {r}: non-zero codes {[(i,hex(c)) for i,c in nz]}")
    # for each non-zero code position, show the 4 logical pixels across 2 scanlines
    for (i,code) in nz:
        glyph = code & 0x7F
        inv = 1 if code & 0x80 else 0
        # logical pixels at x = i*8 .. i*8+7 (4 logical px, 2 phys each)
        x0 = i*8
        # use scanline 0 of the row for glyph fetch (line0 model)
        gb = K.CHARSET_MODE4[glyph*8 + 0]
        idxs = glyph_indices(gb)
        # capture colours at those physical pixels (scanline y=r*8)
        y = r*8
        caps = [ref.getpixel((x0+2*lp*2+1, y)) for lp in range(4)]  # sample middle of each logical px
        print(f"  pos{i} code=${code:02X} glyph=${glyph:02X} inv={inv} gb0=${gb:02X} idx={idxs} caps={caps}")