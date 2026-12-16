import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old = """    for (nt_row, col) in TITLE_CELLS:
        y0 = (nt_row - 1) * 8
        fill = fills[nt_row - 1]
        for y in range(8):
            row = nes_img[y0 + y]
            for x in range(col * 8, col * 8 + 8):
                row[x] = fill
"""
new = """    # title cells: use the 16x16 cell fill (the row fill for the text rows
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
assert old in s
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
