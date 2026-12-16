import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old_start = s.index("HUD_CELLS = (")
old_end = s.index(")\n", s.index("    + [(26, c) for c in range(25, 32)]  # P1 score digits (pad 25/31)")) + 2
new = """HUD_CELLS = (
    [(20, c) for c in range(0, 23)]     # bonus message row: text 0-18, digits 19-22
    + [(25, c) for c in range(0, 7)]    # [SCORE] P0  (pad 0, SCORE 1-5, pad 6)
    + [(25, c) for c in range(13, 19)]  # [TIME]      (pad 13, TIME 14-17, pad 18)
    + [(25, c) for c in range(25, 32)]  # [SCORE] P1  (pad 25, SCORE 26-30, pad 31)
    + [(26, c) for c in range(0, 8)]    # P0 score: pad 0, 6 digits 1-6, pad 7
    + [(26, c) for c in range(8, 14)]   # P0 pips (4) + 2 blanks / RELOAD
    + [(26, c) for c in range(14, 16)]  # round timer (2 inverse digits)
    + [(26, c) for c in range(16, 22)]  # P1 pips (4) + 2 blanks / RELOAD
    + [(26, c) for c in range(22, 30)]  # P1 score: pad 22, 6 digits 23-28, pad 29
)
"""
s = s[:old_start] + new + s[old_end:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("gen HUD_CELLS updated")
