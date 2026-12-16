import io
# generator HUD_CELLS: row26 moves (timer 15-16, P1 pips 18-23, P1 score 24-31); row25 unchanged ([TIME] 13-18 centred, P1 [SCORE] 25-31 right)
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old = """    + [(26, c) for c in range(0, 8)]    # P0 score: pad 0, 6 digits 1-6, pad 7
    + [(26, c) for c in range(8, 14)]   # P0 pips (4) + 2 blanks / RELOAD
    + [(26, c) for c in range(14, 16)]  # round timer (2 inverse digits)
    + [(26, c) for c in range(16, 22)]  # P1 pips (4) + 2 blanks / RELOAD
    + [(26, c) for c in range(22, 30)]  # P1 score: pad 22, 6 digits 23-28, pad 29"""
new = """    + [(26, c) for c in range(0, 8)]    # P0 score: pad 0, 6 digits 1-6, pad 7 (left edge)
    + [(26, c) for c in range(8, 14)]   # P0 pips (4) + 2 blanks / RELOAD
    + [(26, c) for c in range(15, 17)]  # round timer (2 inverse digits, centred under TIME)
    + [(26, c) for c in range(18, 24)]  # P1 pips (4) + 2 blanks / RELOAD
    + [(26, c) for c in range(24, 32)]  # P1 score: pad 24, 6 digits 25-30, pad 31 (right edge)"""
assert old in s
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("gen ok")
