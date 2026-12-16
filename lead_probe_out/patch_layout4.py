import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old = """TITLE_MOVES = [
    (13, 2, 12, 0, 6),       # LEVEL:            -> vis 12 col 0
    (14, 2, 13, 0, 8),       # ADMIRAL / ENSIGN  -> vis 13 col 0
    (12, 12, 12, 11, 10),    # SEAWOLF II        -> vis 12 col 11 (centred)
    (12, 35, 12, 21, 4),     # HIGH              -> vis 12 col 21
    (13, 32, 13, 21, 7),     # SCORE:            -> vis 13 col 21
    (14, 32, 14, 21, 6),     # high-score digits -> vis 14 col 21
    (15, 12, 15, 8, 17),     # (C)(P) 1983 EPYX  -> vis 15 col 8 (centred)
    (17, 8, 17, 1, 26),      # BALLY/MIDWAY line -> vis 17 col 1 (centred)
]"""
new = """TITLE_MOVES = [
    (13, 2, 12, 0, 6),       # LEVEL:            -> vis 12 col 0
    (14, 2, 13, 0, 8),       # ADMIRAL / ENSIGN  -> vis 13 col 0
    (12, 12, 12, 11, 10),    # SEAWOLF II        -> vis 12 col 11 (centred)
    (12, 32, 12, 21, 7),     # HIGH (Atari 32-38) -> vis 12 col 21
    (13, 32, 13, 21, 7),     # SCORE: (32-38)     -> vis 13 col 21
    (14, 32, 14, 21, 6),     # high-score digits  -> vis 14 col 21
    (15, 12, 15, 8, 17),     # (C)(P) 1983 EPYX   -> vis 15 col 8 (centred)
    (17, 8, 17, 1, 26),      # BALLY/MIDWAY line  -> vis 17 col 1 (centred)
]"""
if old not in s:
    raise SystemExit("TITLE_MOVES not found")
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
