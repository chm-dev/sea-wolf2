# Final HUD tweak (2026-12-16, user): P1 score pushed all the way right (cols
# 24..31), timer centred under TIME (cols 15..16), P1 pips 18..23.
# New HUD_CELLS order (73 cells):
#   i  0..22  row 20 cols  0..22  bonus message
#   i 23..29  row 25 cols  0.. 6  [SCORE] P0
#   i 30..35  row 25 cols 13..18  [TIME]      (centred)
#   i 36..42  row 25 cols 25..31  [SCORE] P1  (right edge)
#   i 43..50  row 26 cols  0.. 7  P0 score
#   i 51..56  row 26 cols  8..13  P0 pips / RELOAD
#   i 57..58  row 26 cols 15..16  timer
#   i 59..64  row 26 cols 18..23  P1 pips / RELOAD
#   i 65..72  row 26 cols 24..31  P1 score (right edge)
import io

p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\src\nes\nes_hud.c"
s = io.open(p, encoding="utf-8").read()

# Replace only the two arrays (rows/cols)
import re
m = re.search(r"(static const uint8_t hud_row\[HUD_CELLS\] = \{)(.*?)(\};)", s, re.S)
rows = ("\n"
        "    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,\n"
        "    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,\n"
        "    25, 25, 25, 25, 25, 25, 25,\n"
        "    25, 25, 25, 25, 25, 25,\n"
        "    25, 25, 25, 25, 25, 25, 25,\n"
        "    26, 26, 26, 26, 26, 26, 26, 26,\n"
        "    26, 26, 26, 26, 26, 26,\n"
        "    26, 26,\n"
        "    26, 26, 26, 26, 26, 26,\n"
        "    26, 26, 26, 26, 26, 26, 26, 26\n")
s = s[:m.start()] + m.group(1) + rows + m.group(3) + s[m.end():]
m2 = re.search(r"(static const uint8_t hud_col\[HUD_CELLS\] = \{)(.*?)(\};)", s, re.S)
cols = ("\n"
        "     0,  1,  2,  3,  4,  5,  6,  7,  8,  9, 10, 11,\n"
        "    12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22,\n"
        "     0,  1,  2,  3,  4,  5,  6,\n"
        "    13, 14, 15, 16, 17, 18,\n"
        "    25, 26, 27, 28, 29, 30, 31,\n"
        "     0,  1,  2,  3,  4,  5,  6,  7,\n"
        "     8,  9, 10, 11, 12, 13,\n"
        "    15, 16,\n"
        "    18, 19, 20, 21, 22, 23,\n"
        "    24, 25, 26, 27, 28, 29, 30, 31\n")
s = s[:m2.start()] + m2.group(1) + cols + m2.group(3) + s[m2.end():]

# cell_tile: change P1 pips range (59..64) and P1 score (65..72)
old = """    } else if (i < 65u) {                    /* P1 pips / RELOAD, row 26 16..21 */
        uint8_t c = (uint8_t)(i - 59u);      /* 0..5 */
        if (sw_st[ST_RELOAD + 1u]) {
            code = reload_word[c];
        } else if (c < 4u) {
            uint8_t a = sw_st[ST_AMMO + 1u];
            code = (c < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else {
            code = BLANK_CODE;
        }
    } else {                                 /* P1 score, row 26 cols 22..29 */
        uint8_t c = (uint8_t)(i - 65u);      /* 0..7 */
        if (c == 0u || c == 7u) {
            code = INV_BLANK;
        } else {
            uint8_t j = (uint8_t)(c - 1u);
            uint8_t v = sw_os[OS_SCORE + 2u * (j >> 1) + 2u];
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(!(j & 1u))));
        }
    }"""
assert old in s
# same code works for the new columns (indices unchanged); only comments change
s = s.replace(old, old.replace("row 26 16..21", "row 26 18..23").replace("row 26 cols 22..29", "row 26 cols 24..31"))
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("nes_hud.c arrays updated")
