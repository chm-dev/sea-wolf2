# Stage 5 — HUD text rows: root cause and fix (lead note, 2026-12-16)

## The verified root cause (from `docs/STAGE5_FLOW.md` §3)

GBDK-NES keeps its VRAM transfer buffer at `$0100-$01FF`
(`__vram_transfer_buffer = 0x100`, `gbdk/lib/nes/global.s`) — the lower half of the 6502
hardware stack. Every `set_bkg_data` / `set_bkg_tiles` / `set_vram_byte` call appends to
that buffer in main context and the deferred handler (called from the NMI-side vblank
routine) drains it. Any deep call stack (or the single-burst overflow of the buffer)
between queueing and the drain corrupts or drops the queued bytes — the Stage 5 probe
matrix (C/C4/C5/D/D1/E) demonstrated exactly that.

## The fix direction (not yet implemented)

Do not use GBDK's VRAM transfer queue for the scene or the HUD text rows:

1. **Own NMI path.** Replace/add an NMI (`nmi` vector via a custom CRT0 or an
   `add_VBL` handler that does the work directly) that writes **PPUADDR/PPUDATA
   directly** — i.e. does not go through `$0100-$01FF`. The GBDK runtime's `vsync()`
   must keep working (or the main loop must poll the NMI flag itself).
2. **Flood-fill upload.** A scene (≈200 tiles = 3.2 KB CHR + 960 B nametable + 240 B
   attributes) is far too large for one vblank: keep a static upload plan
   (list of (ADDR, LEN, pointer) chunks) and let the NMI upload as many bytes as fit in
   the remaining vblank (budget ~2,000-2,300 PPU cycles after OAM DMA; each PPUDATA
   write costs ~8 dots) and continue the next vblank; the main loop waits for
   `upload_done` before showing the scene. Between frames only dirty tiles are queued.
3. **Per-frame HUD row updates.** The score/timer/ammo/message rows change rarely
   (digits when the score changes); queue the changed tiles in a small static
   pending-tile table and let the NMI write at most N of them per vblank (e.g. 4-8
   tiles). Keep the change generation on the main side.
4. **OAM:** keep GBDK's OAM DMA (it is a fixed 256-byte copy with the sprite page
   constant, unaffected by the stack), or DMAs the shadow page directly in the same NMI.

The alternative — avoiding deep call stacks so that GBDK's queue survives — was tried
in the Stage 5 probes and is not reliable (the stack depth is compiler-dependent and
the buffer is only 256 bytes, smaller than a scene burst anyway).

## Verification once implemented

- `tests/nes_display.mjs` and `tests/nes_flow.mjs` with the HUD nametable-mirror checks
  enabled (the 6 documented SKIPs in `tests/data/nes_flow.json` should become PASS),
- the HUD rows visible in the play screenshot (`shots/stage5/` reference),
- byte-compare of the uploaded CHR/nametable against the generated scene after a flip
  (Mesen readback: `NesPpuMemory` works for nametable/attribute addresses; CHR-RAM
  readback is not exposed — compare the nametable and the rendered screenshot).

## Record/splash latch path (decision, 2026-12-16)

The collision **record** path (latch bit 3) cannot be reduced to a software rule from
the current goldens: the Atari latch bit 3 is a GTIA pixel-overlap result between the
PMG shape and the playfield (colour 3 / pattern), and the golden frames show latch=8
frames with no record and record-creating frames at life values no band rule yields.
Stage 4's collision follows the hit path (latch bit 0, consumed slot, one-shot); the
record arrays/blit/SFX stay in place but are not triggered. Closing this needs a
targeted Altirra capture of the GTIA collision registers (`$D01E-$D01F`) per frame, or a
pixel-level model of the shown PMG + playfield shapes (Stage 4's sprite shapes and the
playfield rows are known) — do it before claiming splash/record fidelity.
