import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
i = s.index("# Title-page 32-column layout (user directive 2026-12-16")
j = s.index("# ------------------------------------------------------------------ palettes")
new = '''# Title-page 32-column layout (user directive 2026-12-16: "center
# horizontally what was already there. Nice graphical title. And move that
# LEVEL thingy out of the way.").  The title page stays BAKED (art and 1:1
# glyphs untouched); only the text LINE POSITIONS change so the whole text
# block fits 32 columns.  Glyph columns are copies of the decoded 320-px
# frame (Atari $2000 glyphs, 8 px each; the NES text rows are 1:1).
#
# Rows from the decoded title frame (tools/lead_probe_out/title_rows_probe.py):
#   vis 12: "SEAWOLF II" cols 12-21 ; "HIGH" 32-35 ; (HIGH 35-38?)
#   vis 13: "LEVEL:" 2-7             ; "SCORE:" 32-38
#   vis 14: "ADMIRAL" 2-8            ; high-score digits 32-37
#   vis 15: "(C)(P) 1983 EPYX" 12-28
#   vis 17: "(C)(P) 1983 BALLY/MIDWAY" 8-33
# 32-column target:
#   vis 12: LEVEL: 0-5 | SEAWOLF II 11-20 (centred) | HIGH 21-24
#   vis 13: ADMIRAL 0-7 | SCORE: 21-27 (completes HIGH SCORE)
#   vis 14: high-score digits 21-26
#   vis 15: EPYX 8-24 (centred) ; vis 17: BALLY/MIDWAY 1-26 (centred)
# Each move: (src visible row, src Atari col, dst visible row, dst NES col,
# n glyph columns).  Destination rows are cleared to their dominant colour
# first.  The source pixels come from the DECODED frame `img` (320 px).
TITLE_MOVES = [
    (13, 2, 12, 0, 6),        # LEVEL:             2-7  -> vis 12 col 0
    (14, 2, 13, 0, 8),        # ADMIRAL            2-9  -> vis 13 col 0
    (12, 12, 12, 11, 10),     # SEAWOLF II         12-21 -> vis 12 col 11 (centred)
    (12, 32, 12, 21, 7),      # HIGH SCORE row     32-38 -> vis 12 col 21
    (13, 32, 13, 21, 7),      # SCORE: row         32-38 -> vis 13 col 21
    (14, 32, 14, 21, 6),      # high-score digits  32-37 -> vis 14 col 21
    (15, 12, 15, 8, 17),      # (C)(P) 1983 EPYX   12-28 -> vis 15 col 8 (centred)
    (17, 8, 17, 1, 26),       # BALLY/MIDWAY       8-33  -> vis 17 col 1 (centred)
]


def layout_title_rows(nes, img):
    """Apply TITLE_MOVES to the resampled 256x216 title frame (GTIA values
    before quantisation).  Source pixels come from the DECODED 320-px frame
    `img` (its text rows are 1:1); destination is the 256-px NES row."""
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


'''
s = s[:i] + new + s[j:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("rewritten")
