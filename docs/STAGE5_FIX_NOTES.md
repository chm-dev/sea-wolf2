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

## Implementation record — NMI upload path (implemented 2026-12-16)

The fix direction above is implemented and verified on the emulator. Everything in this
section was re-checked against the built ROM (readbacks, drains, screenshots/composites),
not just asserted.

### Design

- **Own NMI handler** `src/nes/nes_nmi.s` (`_nes_nmi_isr`). `build.ps1` assembles it with
  `sdas6500 -g`, links it as a `.rel`, and patches the NMI vector `$FFFA` after linking
  (validating the previous GBDK vector layout first: old NMI `$C1F0`, RESET `$C39A`,
  IRQ `$C322`). Per vblank, in order:
  1. OAM DMA from `shadow_OAM` (`$0200`) when `oam_dirty`;
  2. drain up to **6** entries of the HUD ring (below);
  3. drain the active scene plan up to `up_budget` **bytes** (default 144);
  4. `sys_time++` (`$22`/`$23`) so GBDK `vsync()` consumers keep working.
  It never touches `$0100-$01FF`; scratch is zero-page `$5E-$66` (module-local labels in
  the `_ZP` area). A/X/Y restored, `RTI`.
- **Upload plans** (`src/nes/nes_upload.{c,h}`): `up_chunk_t {ppu, src, len, bank}` =
  7 packed bytes; static ROM tables `up_plan_title`, `up_plan_play`, `s_boot_plan`. The
  NMI walks chunks by index and keeps `up_off/up_ppu` across vblanks; mapper bank is
  switched per chunk (`$C000+bank` write + `$21` mirror, same as GBDK `_switch_prg0`).
  `up_active/up_done` let the main loop wait (`nes_disp_init`, scene switch).
- **HUD dirty queue** (`src/nes/nes_hud.{c,h}`): 16-slot ring (`hud_qa` address pairs +
  `hud_qt` tile bytes), free-running `hud_qhead/hud_qtail`; producer `hud_update()`
  (main), consumer the NMI. All ring globals are `volatile` — SDCC cached
  head/tail across the queue loop otherwise and dropped entries. Ring full → the shadow
  tile is left un-updated so the next frame retries.
- **Attribute table**: both scenes' `$23C0` attributes were captured at runtime
  (48×`0x55` + 16×`0x00`) into `src/nes/gfx_attr_hw.c` and upload as part of each plan;
  the generated scene tables carry no attributes of their own.

### Measured throughput (Mesen, step-exact)

- Boot plan = 4,992 B (title CHR 3,200 + map 960 + attr 64 + glyphs 768): **~35
  vblanks** at budget 144 B/vblank (~142 B/vblank observed incl. HUD drain sharing the
  frame). Play scene = 4,384 B: **~29-30 vblanks**.
- HUD-only changes drain 6 tiles/vblank; a full 76-cell requeue ≈ 13 vblanks.
- `up_budget` (RAM) trades fill speed against frame slack if ever needed.

### Two render bugs found while verifying (both fixed)

1. **Scene flood overwrote mid-upload HUD tiles.** The map chunk covers every HUD row;
   HUD tiles drained before the map chunk finished were erased, and since `hud_shadow`
   already said "written" they were never re-queued (flow test saw permanent scene bytes
   under the HUD). Fix: `finish_scene_upload()` calls `hud_invalidate()` so every owned
   cell is re-queued against the finished scene (`nes_display.c`).
2. **Gray screen: GBDK's palette/sprite path is queue-based.** `set_bkg_palette`,
   `set_sprite_palette` and `set_sprite_data` append to the same `$0100-$01FF` queue this
   design bypasses, so nothing ever reached `$3F00+`/sprite CHR. In addition PPUMASK bit 4
   puts the *background* pattern base at `$1000`: the scene CHR chunks originally targeted
   `$0000` — the *sprite* table — so scene art rendered as sprite garbage over a blank
   background. Fix: scene CHR → `$1000`, HUD glyphs → `$1C80` (tiles 200-247), sprite CHR
   → `$0000`; palettes and sprite data ride as ordinary plan chunks (`$3F04`/`$3F14`/
   `$0000`); the queue-dependent calls were removed. Attract mode now queues **nothing**
   (`hud_update` early-return): the title scene's art occupies the HUD rows and blanking
   them punched holes in it.

### SDCC / sdas6500 gotchas hit (keep for the next person)

- `volatile` is mandatory on every ISR-shared global the main loop polls.
- sdas6500: hex must be `0xNN` (`$NN` parses as a symbol name); zero-page indirect-indexed
  is `[label],y` — `(label),y` and `(0xNN),y` silently assemble as absolute indexed;
  unindexed `[label]` is a syntax error; branches are ±128 B (the chunk walk uses a
  `jmp` trampoline); `-g` is needed for undefined symbols.
- mos6502 structs pack; pointer→int casts are illegal in static initializers.

### Test-harness notes

- `nes_flow.mjs` HUD checks compute expectations from **live state read back after
  settling**: the game re-derives score bytes `$043E`/`$0440` and clears the reload flag
  between poke and check (observed), so poked values are not stable.
- `nes_display.mjs` masks NT rows 16/21/26/27 (HUD-owned) in the play-scene nametable
  compare; `nes_smoke.mjs` parses the generated C arrays as decimal (they are decimal).

### Screenshot caveat (this host)

`mesen_take_screenshot` returns corrupted frames on this machine (uniform/aliased fills,
paused and running, D3D and OpenGL renderer): the emulator capture path is broken here,
not the ROM (PPU memory readbacks are correct). Visual evidence is therefore a
**PPU-state composite**: `tools/ppu_composite.mjs` reads nametable+attributes, CHR and
palette RAM through MCP and renders exactly what the PPU fetches
(`shots/stage5/composite_*.png`); HUD text (rank word, high score, SCORE/TIME labels,
score digits) is visible in the play composite. Emulator-native screenshots still need a
host with a working capture path.

### Remaining limits

- Scene switch blanks the picture (`PPUMASK=0`) for the flood duration (~0.5 s) —
  accepted trade-off.
- No automated pixel assertions until the capture path works elsewhere (see above).

---

Lead verification (2026-12-16): rebuilt from the working tree - `build.ps1` BUILD OK (ROM
65,552 B, free RAM 755 B, NMI vector C1F0 -> E4CA logged). Re-ran on a fresh Mesen:
`nes_flow.mjs` 18/18 FLOW PASS (the six HUD nametable checks re-enabled and passing:
row 26 score digits / timer / ammo pips / RELOAD word, row 25 SCORE/TIME labels, row 15
rank word + high score, row 20 message + threshold), `nes_gameplay.mjs` 21/21,
`nes_display.mjs` 13/13, `nes_smoke.mjs` 5/5, host parity 340 frames 0 mismatches.
The repaired composite screenshot `shots/stage5/composite_play_hud.png` was viewed by the
lead: rank word, high score, SCORE/TIME labels and digits visible. Mesen screenshot
capture is broken on this host (uniform/aliased frames) -> the PPU-state composite
(``tools/ppu_composite.mjs``) is the visual evidence; note it in playtest reviews.
