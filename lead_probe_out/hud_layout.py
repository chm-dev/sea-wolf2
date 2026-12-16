# New 32-column HUD layout (2026-12-16, user: "HUD must be squeezed and reorganized
# to fit ... it is still offscreen on the right side").
#
# NT row = visible row + 1.  All cells inside cols 0..31.
#   NT 20 (vis 19)  cols 0..18   "NEXT BONUS TIME AT "  (was 8..26)
#                   cols 19..22  threshold digits        (was 27..30)
#   NT 25 (vis 24)  cols 0..6    [SCORE] P0  (pad 0, SCORE 1-5, pad 6)
#                   cols 11..16  [TIME]      (pad 11, TIME 12-15, pad 16)
#                   cols 25..31  [SCORE] P1  (pad 25, SCORE 26-30, pad 31)
#   NT 26 (vis 25)  cols 1..6    P0 score digits (inverse, pad 1/6)
#                   cols 8..13   P0 pips (4) + 2 blanks / RELOAD
#                   cols 14..15  round timer (2 inverse digits; no pads)
#                   cols 18..23  P1 pips (4) + 2 blanks / RELOAD
#                   cols 25..31  P1 score digits (inverse, pad 25/31)
# Total: 23 + 7 + 6 + 7 + 6 + 6 + 2 + 6 + 6 = 69 cells (same count as before).
HUD = {
    "msg":    (20, 0, 22),      # text 0..18, digits 19..22 -> range(0,23)
    "lbl_p0": (25, 0, 6),       # [SCORE] = 7 cells
    "lbl_t":  (25, 11, 16),     # [TIME]  = 6 cells
    "lbl_p1": (25, 25, 31),     # [SCORE] = 7 cells
    "sc_p0":  (26, 1, 6),       # 6
    "pip_p0": (26, 8, 13),      # 6
    "timer":  (26, 14, 15),     # 2
    "pip_p1": (26, 18, 23),     # 6
    "sc_p1":  (26, 25, 31),     # 7
}
