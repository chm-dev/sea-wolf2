#ifndef TITLE_FAMS_H
#define TITLE_FAMS_H

#include <stdint.h>

/* Title boat/wake art-family runtime (bank 2, title scene only).
 * RAM copies of the current family's sprite descriptors; the fixed-bank
 * title OAM builder reads them directly (no bank-2 access in the asm). */
extern uint8_t title_desc_ram[3 * 42];   /* 3 boats x 42-byte stride */
extern uint8_t title_desc_count[3];
extern uint8_t title_artmin[3];
extern uint8_t title_artmax[3];
extern uint8_t title_fam[3];             /* 0=A(f1) 1=B 2=C 3=D */
extern int16_t title_boat_x[3];           /* driven by the Atari trace (bank 2) */

/* Call only from main code while no scene upload is active (the functions
 * live in bank 2; the caller switches SWITCH_ROM(2) around them). */
void tf_reset(void);
void tf_step(void);

#endif
