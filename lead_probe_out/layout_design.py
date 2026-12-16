# 32-column re-layout for the runtime text (title page + HUD + bonus message)
# Design (lead, 2026-12-16): glyphs stay 1:1 (gate G1); only positions change.
# NT row = Atari visible row + 1.
#   Title (visible rows 12-17):
#     12: LEVEL:            cols 0-5   | SEAWOLF II      cols 7-16
#     13: rank ("ADMIRAL " / "ENSIGN  ") cols 0-7 | HIGH SCORE cols 19-28
#     14: (picture only; rank/hs leave this row empty)
#     15: high score digits cols 19-24 (6 BCD digits)
#     16: (C)(P) 1983 EPYX  centred: 8-23
#     17: (C)(P) 1983 BALLY/MIDWAY centred: 1-30
#   HUD (visible rows 24/25):
#     24: [SCORE] 0-6 | [TIME] 12-17 | [SCORE] 25-31    (brackets = 0x80 pad)
#     25: P0 score 1-6 | P0 pips/RELOAD 8-13 | timer 14-15 |
#         P1 pips/RELOAD 20-25 | P1 score 26-31
#   Bonus message (visible row 19): text cols 0-18, threshold digits 19-22.
#   Total runtime-streamed cells: title 96 + HUD 69 + msg 23 = 188.
TITLE_TEXT = {
    12: (0, "LEVEL:"),
    13: (0, "ADMIRAL "),          # rank (runtime, 8 cells incl. pad)
}
SEAWOLF_IDX = (12, 7)            # title
HIGHSCORE_LBL_IDX = (13, 19)     # "HIGH SCORE" (10)
HIGHSCORE_VAL_IDX = (15, 19)     # 6 digits
EPYX_IDX = (16, 8)
BALLY_IDX = (17, 1)
RANK_IDX = (13, 0)               # 8 chars
HUD_BLOCKS = {
    "label_p0": (25, 0, 6), "label_time": (25, 12, 17), "label_p1": (25, 25, 31),
    "score_p0": (26, 1, 6), "pips_p0": (26, 8, 13), "timer": (26, 14, 15),
    "pips_p1": (26, 20, 25), "score_p1": (26, 26, 31),
}
MSG_TEXT_IDX = (20, 0)           # 19 chars
MSG_DIGITS_IDX = (20, 19)        # 4 digits
