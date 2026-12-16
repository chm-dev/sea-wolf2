import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old = "def build_palettes_engine(nes_idx, bgs, mask_rows):"
new = "def build_palettes_engine(nes_idx, bgs, mask_rows, pre_mask=None):"
assert old in s
s = s.replace(old, new)
old2 = """    row_ink = {}
    for r in title_text_rows:
        fill = bgs[r]
        allc = Counter()
        for y in range(8):
            allc.update(nes_idx[r * 8 + y])
        allc.pop(fill, None)
        row_ink[r] = allc.most_common(1)[0][0] if allc else None
"""
new2 = """    ink_src = pre_mask if pre_mask is not None else nes_idx
    row_ink = {}
    for r in title_text_rows:
        fill = bgs[r]
        allc = Counter()
        for y in range(8):
            allc.update(ink_src[r * 8 + y])
        allc.pop(fill, None)
        row_ink[r] = allc.most_common(1)[0][0] if allc else None
"""
assert old2 in s
s = s.replace(old2, new2)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
