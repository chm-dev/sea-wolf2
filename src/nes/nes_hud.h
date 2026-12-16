/* Seawolf II NES port - Stage 5 HUD text-row engine API (NES-only).
 * See nes_hud.c for the layout.  The ring queue is consumed by the NMI
 * asm (nes_nmi.s), which references hud_qhead/hud_qtail/hud_qa/hud_qt
 * directly.  The queue words are volatile: the NMI (ISR) advances
 * hud_qhead between any two instructions of hud_update(), and without
 * volatile SDCC may cache head/tail in registers across the loop -
 * which corrupts the ring bookkeeping (observed 2026-12-16: tiles
 * queued for one cell landed on another, other cells never written). */
#ifndef NES_HUD_H
#define NES_HUD_H

#include <stdint.h>

extern volatile uint8_t hud_qhead;        /* consumer index (NMI writes)   */
extern volatile uint8_t hud_qtail;        /* producer index (main writes)  */
extern volatile uint8_t hud_qa[];         /* PPU addr lo/hi per slot       */
extern volatile uint8_t hud_qt[];         /* glyph tile per slot           */
extern volatile uint8_t hud_overflow;     /* sticky: frame left cells out  */
extern uint8_t hud_gt_base;               /* HUD glyph tile base, per scene */

void hud_init(void);
void hud_update(void);                   /* call once per frame            */
void hud_invalidate(void);               /* scene switch: requeue all      */

#endif /* NES_HUD_H */