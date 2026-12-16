import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old = """def layout_title_rows(nes):
    \"\"\"Apply TITLE_MOVES to the resampled 256x216 title frame (GTIA values
    before quantisation).  Rows touched by a move are cleared to their
    dominant colour first, then the glyph blocks are copied pixel-for-pixel.\"\"\"
    from collections import Counter
    out = [row[:] for row in nes]
    for r in sorted({m[2] for m in TITLE_MOVES}):
        bg = Counter(nes[r * 8 + y][x] for y in range(8) for x in range(256)) \\
            .most_common(1)[0][0]
        for y in range(8):
            out[r * 8 + y] = [bg] * 256
    for (srow, scol, drow, dcol, n) in TITLE_MOVES:
        for c in range(n):
            for y in range(8):
                for x in range(8):
                    sx = (scol + c) * 8 + x
                    dx = (dcol + c) * 8 + x
                    if 0 <= sx < 320 and 0 <= dx < 256:
                        out[drow * 8 + y][dx] = nes[srow * 8 + y][sx] if sx < 256 else 0
    return out
"""
new = """def layout_title_rows(nes, img):
    \"\"\"Apply TITLE_MOVES to the resampled 256x216 title frame (GTIA values
    before quantisation).  Source pixels come from the DECODED 320-px frame
    `img` (the text rows are 1:1 there); destination is the 256-px NES row.
    Rows touched by a move are cleared to their dominant colour first, then
    the glyph blocks are copied pixel-for-pixel.\"\"\"
    from collections import Counter
    out = [row[:] for row in nes]
    for r in sorted({m[2] for m in TITLE_MOVES}):
        bg = Counter(nes[r * 8 + y][x] for y in range(8) for x in range(256)) \\
            .most_common(1)[0][0]
        for y in range(8):
            out[r * 8 + y] = [bg] * 256
    for (srow, scol, drow, dcol, n) in TITLE_MOVES:
        for c in range(n):
            for y in range(8):
                for x in range(8):
                    sx = (scol + c) * 8 + x
                    dx = (dcol + c) * 8 + x
                    if 0 <= sx < 320 and 0 <= dx < 256:
                        out[drow * 8 + y][dx] = img[srow * 8 + y][sx]
    return out
"""
if old not in s:
    raise SystemExit("old not found")
s = s.replace(old, new)
s = s.replace("        nes = layout_title_rows(nes)", "        nes = layout_title_rows(nes, img)")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
