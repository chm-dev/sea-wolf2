/* Seawolf II NES port - host parity harness (NOT shipped in the ROM).
 *
 * Compiles the *same* shared logic the NES build ships (src/game.c,
 * src/game_state.c, src/objects.c, src/rng.c) against a scripted input
 * timeline and dumps the mirrored Atari state per frame, so
 * tools/port_parity.py can compare it byte-for-byte against the validated
 * Python models (docs/atari_models.md 4a-4d).  Build/run via
 * tests/host_gameplay.ps1 or tools/port_parity.py directly (zig cc).
 *
 * Input timeline file: first line = frame count, then one line per frame
 * with 9 decimal fields:  p0left p0right p0fire p1left p1right p1fire
 *                         start select option
 */
#include <stdio.h>
#include <stdlib.h>

#include "game_logic.h"

#define MAXF 4096
static unsigned char tl[MAXF][9];
static int tl_n = 0;
static int tl_pos = 0;

/* offsets dumped per frame (sw_st / sw_os indices) */
static const unsigned char dump_st[] = {
    0x00, 0x01,                                   /* init/start flags      */
    0x13,0x14,0x15,0x16,0x17,0x18,0x19,0x1A,     /* shadow lives          */
    0x23,0x24,0x25,0x26,0x27,0x28,0x29,0x2A,     /* shot lives            */
    0x2B,0x2C,0x2D,0x2E,0x2F,0x30,0x31,0x32,     /* shot X                */
    0x3B,0x3C,0x3D,0x3E,                         /* surface boats         */
    0x3F,0x40,0x41,0x42,0x43,0x44,               /* guns                 */
    0x45,0x46,0x47,0x48,0x49,0x4A,0x4B,0x4C,0x4D,0x4E,0x4F,0x50,
    0x51,0x52,0x53,0x54,0x55,0x56,0x57,0x58,0x59, /* targets */
    0x6A,0x6B,0x6C,0x6D,0x6E,0x6F,0x70,0x71,     /* explosion buckets    */
    0x72,0x73,0x74,0x75,0x76,0x77,0x78,0x79,     /* explosion lives      */
    0x7A,0x7B,                                   /* presentation         */
    0x84,0x85,                                   /* sfx counters         */
    0x87,0x88,0x89,                             /* timer                */
    0x8D,0x8E,                                   /* player X             */
    0x95,0x96,0x97,0x98,0x99,0x9A,0x9B,0x9C,     /* latch bytes          */
    0xA5,0xA6,0xA8,0xA9,0xAE,0xAF,0xB0,0xB1,0xB2
};
static const unsigned char dump_os[] = {
    0x00,0x01,0x02,0x03,0x04,0x05,               /* scores               */
    0x06,0x07,0x08,0x09,0x0A,0x0B,               /* mode/sel/best/cb     */
    0x0C,0x0D,0x0E,0x0F                         /* timeout/level/-      */
};

void game_input_sample(void) {
    if (tl_pos < tl_n) {
        game_stick[0].left  = tl[tl_pos][0];
        game_stick[0].right = tl[tl_pos][1];
        game_stick[0].fire  = tl[tl_pos][2];
        game_stick[1].left  = tl[tl_pos][3];
        game_stick[1].right = tl[tl_pos][4];
        game_stick[1].fire  = tl[tl_pos][5];
        game_start_edge   = tl[tl_pos][6];
        game_select_edge  = tl[tl_pos][7];
        game_option_edge  = tl[tl_pos][8];
        tl_pos++;
    } else {
        unsigned char i2;
        for (i2 = 0; i2 < 2; i2++) {
            game_stick[i2].left = 0;
            game_stick[i2].right = 0;
            game_stick[i2].fire = 0;
        }
        game_start_edge = 0;
        game_select_edge = 0;
        game_option_edge = 0;
    }
}

void game_render(void) { }

/* round 3: the NES build calls the bank-1 latch predictor through this
 * platform hook (src/nes/nes_display.c: game_latch_compute); the host build
 * links src/nes/gfx_display_collide.c directly (port_parity.py). */
void po_collide_latch(void);
void game_latch_compute(void) { po_collide_latch(); }

int main(int argc, char **argv) {
    FILE *fp;
    int f, i, n;
    unsigned char line[256];

    if (argc < 2) {
        fprintf(stderr, "usage: host_parity <timeline> [dump]\n");
        return 2;
    }
    fp = fopen(argv[1], "r");
    if (!fp) {
        fprintf(stderr, "cannot open %s\n", argv[1]);
        return 2;
    }
    if (fgets(line, sizeof(line), fp)) tl_n = atoi(line);
    if (tl_n > MAXF) tl_n = MAXF;
    for (f = 0; f < tl_n; f++) {
        char *p;
        if (!fgets(line, sizeof(line), fp)) { tl_n = f; break; }
        n = 0;
        p = line;
        while (n < 9 && *p) {
            while (*p == ' ' || *p == '\t') p++;
            if (!*p) break;
            if (*p >= '0' && *p <= '9') tl[f][n++] = (unsigned char)(*p - '0');
            p++;
        }
        while (n < 9) tl[f][n++] = 0;
    }
    fclose(fp);

    game_init();
    for (f = 0; f < tl_n; f++) {
        game_frame();
        if (argc > 2) {
            for (i = 0; i < (int)sizeof(dump_st); i++)
                printf("%02X", sw_st[dump_st[i]]);
            for (i = 0; i < (int)sizeof(dump_os); i++)
                printf("%02X", sw_os[dump_os[i]]);
            printf("\n");
        }
    }
    return 0;
}