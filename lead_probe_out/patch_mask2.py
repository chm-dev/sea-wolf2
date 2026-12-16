import io, re
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old = """    # title cells: use the 16x16 cell fill (the row fill for the text rows
    # is the same sea blue in both halves) so the cell's picture half matches
    # the engine palette fill chosen in build_palettes_engine.
    title_fill = {}
    for r in TITLE_ROWS_ENGINE:
        title_fill[r] = fills[r]
    for (nt_row, col) in TITLE_CELLS:
        y0 = (nt_row - 1) * 8
        fill = fills[nt_row - 1]
        for y in range(8):
            row = nes_img[y0 + y]
            for x in range(col * 8, col * 8 + 8):
                row[x] = fill
"""
new = """    # title cells: the paint colour must equal the 16x16 attribute cell's
    # dominant colour (= the cell palette's colour 0 in
    # build_palettes_engine); painting the text row's own colour left the
    # other 8-row half of the cell with a colour outside the cell palette
    # (the rendered title showed yellow/yellow stripes at the left/mid
    # columns on the first 32-col proof, 2026-12-16).
    for (nt_row, col) in TITLE_CELLS:
        y0 = (nt_row - 1) * 8
        cy = (y0 + 8) // 16
        cx = col // 2
        cellc = Counter()
        for yy in range(cy * 16, min(cy * 16 + 16, 216)):
            cellc.update(nes_img[yy][cx * 16:cx * 16 + 16])
        fill = cellc.most_common(1)[0][0]
        for y in range(8):
            row = nes_img[y0 + y]
            for x in range(col * 8, col * 8 + 8):
                row[x] = fill
"""
n = s.count(old)
assert n == 2, n
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("replaced", n)
