; Seawolf II NES port - Stage 0 feasibility spike: timed raster kernel.
;
; Technique (proven in road-race/tests/feasibility/kernel.s, Mesen-verified):
; sprite-0 hit on line 31 + a 43-cycle phase delay, then a cycle-counted
; per-line block. 183 lines (31..213) = 61 groups of 3-line blocks totalling
; 114+114+113 = 341 cycles = exactly 3 scanlines.
;
; Per line (48 cycles):
;   $2006 #$3F / $2006 #0 / $2007 tbl_pal   backdrop colour for this line
;       (palette RAM is only writable through $2007; $3F00 from the CPU is a
;        mirror of $2000, NOT palette - verified against nesdev map)
;   $2006 #0        scroll hi byte: nametable 0, resets the $2005 pair
;   $2005 tbl_x     X write: fine scroll applies immediately (band shift)
;   $2005 #232      Y write: coarse 29, fine 0 (NT row 0 at screen y=8)
;   $2006 #$A0      lo byte: t[7:5]=5 (row&7), t[4:0]=0 (column); v<-t
;   inx
; With the 43-cycle delay the block starts at dot ~155-169: the $2007 write
; lands mid-render (palette writes are immediate, no tearing), the X write
; ~dot 245-271 and the lo write ~dot 281-307 land in/near hblank; the whole
; 144-dot block fits inside the line (end <= dot 313).
; After line 213: restore the default scroll (row 29, X=0) and rts.
;
; Tables (page-aligned, one page each - indexed loads never cross a page):
;   _kt_x   0xF100   fine X per line (0/1/3/4 at the event lines)
;   _kt_pal 0xF200   backdrop colour per line (cycles 0x16/0x2A/0x30/0x0F)
;
; Probe hooks: _k_hit (first kernel line, line 31), _k_done (after restore).

        .module kernel
        .globl  _spike_kernel
        .globl  _k_hit
        .globl  _k_done
        .globl  _kt_x
        .globl  _kt_pal

        .area KCODE (ABS)
        .org 0xF000
_spike_kernel:
        ldx     #0
        ldy     #61             ; 61 groups x 3 lines = 183 lines (31..213)
1$:     bit     0x2002          ; wait for the previous frame's hit flag to clear
        bvs     1$
2$:     bit     0x2002          ; wait for this frame's sprite-0 hit (line 31)
        bvc     2$
_k_hit:                         ; probe hook: first kernel line
        lda     #6              ; phase calibration: D(6) = 43 cycles
3$:     sec
        sbc     #1
        bne     3$
        jmp     kernel_loop     ; 3  -> 46 cycles after _k_hit
kernel_loop:
        ; ---- line A: 48 + 66 = 114 cycles
        lda     #0x3F           ; 2
        sta     0x2006          ; 4   VRAM addr hi: $3F..
        lda     #0              ; 2
        sta     0x2006          ; 4   VRAM addr lo: $3F00 (backdrop)
        lda     _kt_pal,x       ; 4
        sta     0x2007          ; 4   backdrop colour (immediate, no tearing)
        lda     #0              ; 2
        sta     0x2006          ; 4   scroll hi: NT0, resets the $2005 pair
        lda     _kt_x,x         ; 4
        sta     0x2005          ; 4   fine X applies immediately
        lda     #232            ; 2
        sta     0x2005          ; 4
        lda     #0xA0           ; 2
        sta     0x2006          ; 4   lo: v <- t at next line start
        inx                     ; 2
        lda     #9              ; 2
4$:     sec                     ; D(9) = 64 cycles
        sbc     #1
        bne     4$
        nop                     ; 2   -> 48 + 66 = 114
        ; ---- line B: 48 + 66 = 114 cycles
        lda     #0x3F
        sta     0x2006
        lda     #0
        sta     0x2006
        lda     _kt_pal,x
        sta     0x2007
        lda     #0
        sta     0x2006
        lda     _kt_x,x
        sta     0x2005
        lda     #232
        sta     0x2005
        lda     #0xA0
        sta     0x2006
        inx
        lda     #9
5$:     sec
        sbc     #1
        bne     5$
        nop                     ; -> 114
        ; ---- line C: 48 + 60 + 5 = 113 cycles (group = 341)
        lda     #0x3F
        sta     0x2006
        lda     #0
        sta     0x2006
        lda     _kt_pal,x
        sta     0x2007
        lda     #0
        sta     0x2006
        lda     _kt_x,x
        sta     0x2005
        lda     #232
        sta     0x2005
        lda     #0xA0
        sta     0x2006
        inx
        lda     #7              ; D(7) = 50 cycles
6$:     sec
        sbc     #1
        bne     6$
        nop
        nop
        nop
        nop                     ; 8   -> 48 + 50 + 8 = 106
        dey                     ; 2
        beq     kernel_done     ; 2 (not taken) / 3 on the last group
        jmp     kernel_loop     ; 3   -> 113 (the loop is >127 bytes, so jmp)
kernel_done:
        ; ---- restore the default scroll after the last event line
        lda     #0
        sta     0x2006
        lda     #0
        sta     0x2005          ; X = 0
        lda     #232
        sta     0x2005          ; Y = 232
        lda     #0xA0
        sta     0x2006
_k_done:
        rts