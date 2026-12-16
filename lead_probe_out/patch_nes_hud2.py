# Rewrite HUD cell arrays + cell_tile() in src/nes/nes_hud.c for the corrected
# 32-col layout (64 cells):
#   i  0..22  row 20 cols  0..22  bonus message (text 0-18, digits 19-22)
#   i 23..29  row 25 cols  0.. 6  [SCORE] P0  (0x80 SCORE 0x80)
#   i 30..35  row 25 cols 13..18  [TIME]      (0x80 TIME 0x80)
#   i 36..42  row 25 cols 25..31  [SCORE] P1
#   i 43..50  row 26 cols  0.. 7  P0 score: 0x80, 6 digits, 0x80
#   i 51..56  row 26 cols  8..13  P0 pips (4) / RELOAD (6)
#   i 57..58  row 26 cols 14..15  timer (2 inverse digits)
#   i 59..64  row 26 cols 16..21  P1 pips (4) / RELOAD (6)
#   i 65..72  row 26 cols 22..29  P1 score: 0x80, 6 digits, 0x80
import io

p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\src\nes\nes_hud.c"
s = io.open(p, encoding="utf-8").read()

# --- arrays ---
start = s.index("/* Owned cells, in scan order")
end = s.index("/* Screen codes (ASCII - $20). */")
block = '''/* Owned cells, in scan order (mirror of tools/gen_nes_display.py
 * HUD_CELLS, same order).  32-column re-layout 2026-12-16 - every cell is
 * inside cols 0..31 (NT row = Atari visible row + 1):
 *   i  0..22  row 20 cols  0..22  bonus message: text 0-18, digits 19-22
 *   i 23..29  row 25 cols  0.. 6  [SCORE] P0 label
 *   i 30..35  row 25 cols 13..18  [TIME]      label
 *   i 36..42  row 25 cols 25..31  [SCORE] P1  label
 *   i 43..50  row 26 cols  0.. 7  P0 score: 0x80, 6 inverse digits, 0x80
 *   i 51..56  row 26 cols  8..13  P0 pips (4) + 2 blanks / RELOAD
 *   i 57..58  row 26 cols 14..15  round timer (2 inverse digits)
 *   i 59..64  row 26 cols 16..21  P1 pips (4) + 2 blanks / RELOAD
 *   i 65..72  row 26 cols 22..29  P1 score: 0x80, 6 inverse digits, 0x80 */
static const uint8_t hud_row[HUD_CELLS] = {
    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,
    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,
    25, 25, 25, 25, 25, 25, 25,
    25, 25, 25, 25, 25, 25,
    25, 25, 25, 25, 25, 25, 25,
    26, 26, 26, 26, 26, 26, 26, 26,
    26, 26, 26, 26, 26, 26,
    26, 26,
    26, 26, 26, 26, 26, 26,
    26, 26, 26, 26, 26, 26, 26, 26
};
static const uint8_t hud_col[HUD_CELLS] = {
     0,  1,  2,  3,  4,  5,  6,  7,  8,  9, 10, 11,
    12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22,
     0,  1,  2,  3,  4,  5,  6,
    13, 14, 15, 16, 17, 18,
    25, 26, 27, 28, 29, 30, 31,
     0,  1,  2,  3,  4,  5,  6,  7,
     8,  9, 10, 11, 12, 13,
    14, 15,
    16, 17, 18, 19, 20, 21,
    22, 23, 24, 25, 26, 27, 28, 29
};

'''
s = s[:start] + block + s[end:]

# --- cell_tile ---
cstart = s.index("static uint8_t cell_tile(uint8_t i) {")
cend = s.index("void hud_init(void)")
cell = '''static uint8_t cell_tile(uint8_t i) {
    uint8_t code;
    if (i < 23u) {                           /* bonus message row 20 */
        uint8_t c = i;
        if (!gs_msg) {
            code = BLANK_CODE;
        } else if (c < 19u) {
            code = msg_row[c];
        } else {                             /* threshold digits, e.g. 009500 */
            uint8_t d = (uint8_t)(c - 19u);
            uint8_t n;
            if (d < 2u) {
                n = bcd_nib(sw_st[ST_THR_LO + 1u], (uint8_t)(d == 0u));
            } else if (d < 4u) {
                n = bcd_nib(sw_st[ST_THR_LO], (uint8_t)(d == 2u));
            } else {
                n = 0u;
            }
            code = (uint8_t)(0x10 + n);
        }
    } else if (i < 30u) {                    /* [SCORE] P0 label, row 25 */
        uint8_t c = (uint8_t)(i - 23u);      /* 0..6 */
        code = (c == 0u || c == 6u) ? INV_BLANK : score_lbl[c - 1u];
    } else if (i < 36u) {                    /* [TIME] label, row 25 */
        uint8_t c = (uint8_t)(i - 30u);      /* 0..5 */
        code = (c == 0u || c == 5u) ? INV_BLANK : time_lbl[c - 1u];
    } else if (i < 43u) {                    /* [SCORE] P1 label, row 25 */
        uint8_t c = (uint8_t)(i - 36u);      /* 0..6 */
        code = (c == 0u || c == 6u) ? INV_BLANK : score_lbl[c - 1u];
    } else if (i < 51u) {                    /* P0 score, row 26 cols 0..7 */
        uint8_t c = (uint8_t)(i - 43u);      /* 0..7: pad, 6 digits, pad */
        if (c == 0u || c == 7u) {
            code = INV_BLANK;
        } else {
            uint8_t j = (uint8_t)(c - 1u);   /* 0..5 */
            uint8_t v = sw_os[OS_SCORE + 2u * (j >> 1)];
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(!(j & 1u))));
        }
    } else if (i < 57u) {                    /* P0 pips / RELOAD, row 26 8..13 */
        uint8_t c = (uint8_t)(i - 51u);      /* 0..5 */
        if (sw_st[ST_RELOAD]) {
            code = reload_word[c];
        } else if (c < 4u) {
            uint8_t a = sw_st[ST_AMMO];
            code = (c < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else {
            code = BLANK_CODE;
        }
    } else if (i < 59u) {                    /* round timer, row 26 14..15 */
        uint8_t c = (uint8_t)(i - 57u);      /* 0..1 */
        uint8_t v = sw_st[ST_TIMER];
        code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(c == 0u)));
    } else if (i < 65u) {                    /* P1 pips / RELOAD, row 26 16..21 */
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
    }
    return (uint8_t)(hud_gt_base + gd_text_map[code]);
}

'''
s = s[:cstart] + cell + s[cend:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("nes_hud.c updated")
