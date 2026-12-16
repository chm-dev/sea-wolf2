;-------------------------------------------------------------
; nes_nmi.s - Seawolf II NES port: own NMI handler (Stage 5).
;
; Installed at the NMI vector (0xFFFA) by build.ps1 after linking;
; replaces GBDK's crt0 NMI.  Runs once per vblank and does, in order:
;
;   1. OAM DMA from shadow_OAM (0x0200, page 0x02) when oam_dirty is
;      set (nes_display.c builds the object layer, then flags it).
;   2. HUD dirty-tile drain: up to 6 entries of the ring queue
;      (nes_hud.c) - one PPUADDR pair + one PPUDATA write each.
;   3. Scene-plan drain (nes_upload.c): up to up_budget bytes of the
;      active chunk array, PPUADDR/PPUDATA direct writes, with mapper
;      bank switching for bank-1 sources (same register write as
;      GBDK's _switch_prg0: value to 0xC000+value, 0x21 updated).
;      Palettes/sprite CHR ride along as plain plan chunks - GBDK's
;      set_bkg_palette/set_sprite_* queue through its VRAM transfer
;      buffer, which this handler never drains.
;   4. sys_time++ (0x22/0x23) - GBDK's vsync() and the test harness
;      poll this counter.
;
; The handler never touches 0x0100-0x01FF (GBDK vram transfer buffer /
; attribute shadow; the hardware stack grows down from 0x01FF and must
; stay clear).  Zero-page scratch lives in the _ZP area below (linker-
; allocated, no collisions).  All C symbols are referenced with the SDCC
; underscore prefix.  NOTE: sdas6500 quirks observed 2026-12-16 - hex is
; 0xNNNN (a bare $NN is a symbol name), and zero-page indirectindexed
; addressing is written [label],y (B1/91); (label),y or (0xNN),y silently
; assembles as absolute,indexed instead!  Assembled with: sdas6500 -g.
;-------------------------------------------------------------
        .module nes_nmi

        .area   _ZP
_nmi_chunk:                      ; chunk descriptor base (lo/hi)
        .ds 2
_nmi_src:                        ; source data pointer (lo/hi)
        .ds 2
_nmi_sbud:                       ; byte budget remaining this vblank
        .ds 1
_nmi_srem:                       ; chunk remainder (lo/hi)
        .ds 2
_nmi_sn:                         ; copy count for this pass
        .ds 1
_nmi_shud:                       ; HUD drain counter
        .ds 1

        .area   _CODE

        .globl  _nes_nmi_isr
_nes_nmi_isr:
        pha
        txa
        pha
        tya
        pha
        ;---- 1. OAM DMA when flagged ----
        lda     _oam_dirty
        beq     L_no_oam
        lda     #0x00
        sta     _oam_dirty
        lda     #0x00
        sta     0x2003
        lda     #0x02                ; shadow_OAM lives on page 0x02
        sta     0x4014
L_no_oam:
        ;---- 2. HUD ring + scene plan drain ----
        jsr     L_step
        ;---- 2b. restore the PPU scroll/address latch ----
        ; The drain above writes PPUADDR ($2006) for every HUD tile and
        ; every plan chunk, which leaves the PPU's t/v address latch
        ; pointing at the last VRAM address (palette $3F00 etc.).  The
        ; PPU copies t into v at the pre-render line, so without this
        ; the next frame renders from a garbage address: the whole
        ; picture collapses to the backdrop colour and any later PPU
        ; write (input-driven HUD updates, uploads) visibly shifts the
        ; screen.  Standard end-of-vblank sequence: $2006 x2 selects
        ; nametable 0 / address 0 (sets t), then $2005 x2 = 0 sets
        ; coarse X and coarse Y/fine Y scroll to 0.
        lda     #0x00
        sta     0x2006
        sta     0x2006
        sta     0x2005
        sta     0x2005
        ;---- 5. sys_time++ ----
        inc     0x0022
        bne     L_time
        inc     0x0023
L_time:
        pla
        tay
        pla
        tax
        pla
        rti

;-------------------------------------------------------------
; One vblank of upload work.  Scratch (see the _ZP block above):
;   _nmi_chunk  chunk descriptor base   _nmi_src   source data pointer
;   _nmi_sbud   byte budget             _nmi_srem  chunk remainder
;   _nmi_sn     copy count              _nmi_shud  HUD drain counter
; HUD ring: hud_qhead/hud_qtail are free-running bytes; slot =
; value & 0x0F (HUDQ_MAX=16 - keep in sync with nes_hud.c/nes_hud.h).
;-------------------------------------------------------------
L_step:
        ;---- HUD ring drain (<= 6 tiles) ----
        lda     _hud_qhead
        cmp     _hud_qtail
        beq     L_s_nohud
        lda     #0x06
        sta     _nmi_shud
L_s_hloop:
        lda     _nmi_shud
        beq     L_s_nohud
        lda     _hud_qhead
        cmp     _hud_qtail
        beq     L_s_nohud
        and     #0x0F
        tay
        asl     a
        tax
        lda     _hud_qa+1,x             ; PPUADDR hi
        sta     0x2006
        lda     _hud_qa,x               ; PPUADDR lo
        sta     0x2006
        lda     _hud_qt,y               ; glyph tile
        sta     0x2007
        inc     _hud_qhead
        dec     _nmi_shud
        jmp     L_s_hloop
L_s_nohud:
        ;---- scene plan drain ----
        lda     _up_active
        bne     L_s_x1
        jmp     L_s_ret
L_s_x1:
        inc     _up_vblanks
        bne     L_s_v2
        inc     _up_vblanks+1
L_s_v2:
        lda     _up_budget
        sta     _nmi_sbud
L_s_chunk:
        lda     _nmi_sbud
        bne     L_s_x2
        jmp     L_s_ret
L_s_x2:
        ; chunk base = up_plan + up_plan_idx*7 (loop; idx <= ~4).
        ; NOTE: LDA first, then LDY idx - LDY sets Z for the idx==0
        ; test and must NOT be clobbered by a TAY (an earlier version
        ; did "lda #0 / tay / beq", which zeroed the counter and made
        ; every chunk re-read descriptor 0 - found via per-frame trace
        ; 2026-12-16, see docs/STAGE5_FIX_NOTES.md).
        lda     #0x00
        ldy     _up_plan_idx
        beq     L_s_off0
L_s_offl:
        clc
        adc     #0x07
        dey
        bne     L_s_offl
L_s_off0:
        clc
        adc     _up_plan
        sta     _nmi_chunk
        lda     #0x00
        adc     _up_plan+1
        sta     _nmi_chunk+1
        ; bank check/switch (field +6); same write as GBDK _switch_prg0
        ldy     #0x06
        lda     [_nmi_chunk],y
        cmp     _up_bank
        beq     L_s_bok
        tay
        sta     0x0021                   ; __current_bank
        sta     0xC000,y                 ; mapper register
        tya
        sta     _up_bank
L_s_bok:
        ; rem = len(+4,+5) - up_off   (16-bit)
        ldy     #0x04
        lda     [_nmi_chunk],y
        sec
        sbc     _up_off
        sta     _nmi_srem
        ldy     #0x05
        lda     [_nmi_chunk],y
        sbc     _up_off+1
        sta     _nmi_srem+1
        ; n = min(budget, rem)
        lda     _nmi_srem+1
        bne     L_s_nb
        lda     _nmi_srem
        cmp     _nmi_sbud
        bcs     L_s_nb
        lda     _nmi_srem
        jmp     L_s_ns
L_s_nb:
        lda     _nmi_sbud
L_s_ns:
        sta     _nmi_sn
        ; PPUADDR: from the plan at chunk start, else the saved resume
        lda     _up_off
        ora     _up_off+1
        bne     L_s_addr
        ldy     #0x00
        lda     [_nmi_chunk],y
        sta     _up_ppu
        iny
        lda     [_nmi_chunk],y
        sta     _up_ppu+1
L_s_addr:
        lda     _up_ppu+1
        sta     0x2006
        lda     _up_ppu
        sta     0x2006
        ; src = chunk.src(+2,+3) + up_off
        ldy     #0x02
        lda     [_nmi_chunk],y
        clc
        adc     _up_off
        sta     _nmi_src
        iny
        lda     [_nmi_chunk],y
        adc     _up_off+1
        sta     _nmi_src+1
        ; copy _nmi_sn bytes (n <= up_budget <= 255)
        ldy     #0x00
        ldx     _nmi_sn
L_s_cp:
        lda     [_nmi_src],y
        sta     0x2007
        iny
        dex
        bne     L_s_cp
        ; up_off += n; up_ppu += n; budget -= n
        clc
        lda     _up_off
        adc     _nmi_sn
        sta     _up_off
        bcc     L_s_p1
        inc     _up_off+1
L_s_p1:
        clc
        lda     _up_ppu
        adc     _nmi_sn
        sta     _up_ppu
        bcc     L_s_p2
        inc     _up_ppu+1
L_s_p2:
        sec
        lda     _nmi_sbud
        sbc     _nmi_sn
        sta     _nmi_sbud
        ; chunk finished?  (n == rem  <=>  off == len)
        lda     _nmi_sn
        cmp     _nmi_srem
        beq     L_s_fin
        jmp     L_s_chunk
L_s_fin:
        lda     _nmi_srem+1
        beq     L_s_idx
        jmp     L_s_chunk
L_s_idx:
        inc     _up_plan_idx
        lda     #0x00
        sta     _up_off                ; new chunk starts at offset 0
        sta     _up_off+1              ; (up_ppu is reloaded from the plan
                                       ;  by the off==0 check below)
        lda     _up_plan_idx
        cmp     _up_nchunks
        beq     L_s_done
        jmp     L_s_chunk
L_s_done:
        ; plan complete: done first, then active (see nes_display.c
        ; game_render ordering note)
        lda     #0x01
        sta     _up_done
        lda     #0x00
        sta     _up_active
        lda     _up_bank
        beq     L_s_ret
        lda     #0x00
        tay
        sta     0x0021
        sta     0xC000,y                 ; back to bank 0
        sta     _up_bank
L_s_ret:
        rts