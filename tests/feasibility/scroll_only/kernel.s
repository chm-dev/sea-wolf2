; Scratch optimized scroll-only kernel: sprite-0 sync at line 79, X-only
; hblank writes every line (coarse X stays 0), 38 groups x 3 lines = 114 lines.
        .module kernel
        .globl  _spike_kernel, _k_hit, _k_done, _kt_x
        .area KCODE (ABS)
        .org 0xF000
_spike_kernel:
        ldx     #0
        ldy     #38
1$:     bit     0x2002
        bvs     1$
2$:     bit     0x2002
        bvc     2$
_k_hit:
        lda     #10             ; D(10)=71, then write completes 12 cycles later
3$:     sec
        sbc     #1
        bne     3$
line_a:
        bit     0x2002          ; reset w
        lda     _kt_x,x
        sta     0x2005          ; fine X only
        inx
        lda     #13
4$:     sec
        sbc     #1
        bne     4$
        nop
        nop
        nop
        nop
        ; line B
        bit     0x2002
        lda     _kt_x,x
        sta     0x2005
        inx
        lda     #13
5$:     sec
        sbc     #1
        bne     5$
        nop
        nop
        nop
        nop
        ; line C
        bit     0x2002
        lda     _kt_x,x
        sta     0x2005
        inx
        lda     #13
6$:     sec
        sbc     #1
        bne     6$
        dey
        beq     _k_done
        jmp     line_a
_k_done:
        rts
