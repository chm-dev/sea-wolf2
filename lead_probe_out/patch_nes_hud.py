# Rewrite the HUD cell arrays + cell_tile() in src/nes/nes_hud.c for the
# 32-column layout (mirror of tools/gen_nes_display.py HUD_CELLS, same order).
import io, re

p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\src\nes\nes_hud.c"
s = io.open(p, encoding="utf-8").read()

# --- 1. comment + arrays ---
start = s.index("/* Owned cells, in scan order")
end = s.index("/* Screen codes (ASCII - $20). */")
new_block = '''/* Owned cells, in scan order (mirror of tools/gen_nes_display.py
 * HUD_CELLS, same order).  32-column re-layout (2026-12-16): every cell
 * is inside cols 0..31 (NT row = Atari visible row + 1):
 *   i  0..22  row 20 cols  0..22  bonus message: text 0-18, digits 19-22
 *   i 23..29  row 25 cols  0.. 6  [SCORE] P0 label (pad 0 / pad 6)
 *   i 30..35  row 25 cols 11..16  [TIME]      label (pad 11 / pad 16)
 *   i 36..42  row 25 cols 25..31  [SCORE] P1  label (pad 25 / pad 31)
 *   i 43..48  row 26 cols  1.. 6  P0 score digits (inverse, pad 1 / pad 6)
 *   i 49..54  row 26 cols  8..13  P0 pips (4) + 2 blanks / RELOAD
 *   i 55..56  row 26 cols 14..15  round timer (2 inverse digits)
 *   i 57..62  row 26 cols 18..23  P1 pips (4) + 2 blanks / RELOAD
 *   i 63..69  row 26 cols 25..31  P1 score digits (inverse, pad 25 / pad 31) */
static const uint8_t hud_row[HUD_CELLS] = {
    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,
    20, 20, 20, 20, 20, 20, 20, 20, 20, 20, 20,
    25, 25, 25, 25, 25, 25, 25,
    25, 25, 25, 25, 25, 25,
    25, 25, 25, 25, 25, 25, 25,
    26, 26, 26, 26, 26, 26,
    26, 26, 26, 26, 26, 26,
    26, 26,
    26, 26, 26, 26, 26, 26,
    26, 26, 26, 26, 26, 26, 26
};
static const uint8_t hud_col[HUD_CELLS] = {
     0,  1,  2,  3,  4,  5,  6,  7,  8,  9, 10, 11,
    12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22,
     0,  1,  2,  3,  4,  5,  6,
    11, 12, 13, 14, 15, 16,
    25, 26, 27, 28, 29, 30, 31,
     1,  2,  3,  4,  5,  6,
     8,  9, 10, 11, 12, 13,
    14, 15,
    18, 19, 20, 21, 22, 23,
    25, 26, 27, 28, 29, 30, 31
};

'''
s = s[:start] + new_block + s[end:]

# --- 2. cell_tile(): new index ranges ---
cstart = s.index("static uint8_t cell_tile(uint8_t i) {")
cend = s.index("void hud_init(void)")
new_cell = '''static uint8_t cell_tile(uint8_t i) {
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
    } else if (i < 49u) {                    /* P0 score digits, row 26 (1..6) */
        uint8_t c = (uint8_t)(i - 43u);      /* 0..5 */
        if (c == 0u || c == 5u) {
            code = INV_BLANK;
        } else {
            uint8_t j = (uint8_t)(c - 1u);
            uint8_t v = sw_os[OS_SCORE + 2u * (j >> 1)];
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(!(j & 1u))));
        }
    } else if (i < 55u) {                    /* P0 pips / RELOAD, row 26 (8..13) */
        uint8_t c = (uint8_t)(i - 49u);      /* 0..5 */
        if (sw_st[ST_RELOAD]) {
            code = reload_word[c];
        } else if (c < 4u) {
            uint8_t a = sw_st[ST_AMMO];
            code = (c < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else {
            code = BLANK_CODE;
        }
    } else if (i < 57u) {                    /* round timer, row 26 (14..15) */
        uint8_t c = (uint8_t)(i - 55u);      /* 0..1 */
        {
            uint8_t v = sw_st[ST_TIMER];
            code = (uint8_t)(0x90 + bcd_nib(v, (uint8_t)(c == 0u)));
        }
    } else if (i < 63u) {                    /* P1 pips / RELOAD, row 26 (18..23) */
        uint8_t c = (uint8_t)(i - 57u);      /* 0..5 */
        if (sw_st[ST_RELOAD + 1u]) {
            code = reload_word[c];
        } else if (c < 4u) {
            uint8_t a = sw_st[ST_AMMO + 1u];
            code = (c < (a > 4u ? 4u : a)) ? 0x01 : BLANK_CODE;
        } else {
            code = BLANK_CODE;
        }
    } else {                                 /* P1 score digits, row 26 (25..31) */
        uint8_t c = (uint8_t)(i - 63u);      /* 0..6 */
        if (c == 0u || c == 6u) {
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
s = s[:cstart] + new_cell + s[cend:]

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("nes_hud.c updated")
