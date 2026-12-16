# Seawolf II — Atari asset extraction summary (Stage 1 step 5)

Pipeline: `tools/extract_atari_assets.py` (deterministic, re-runnable;
`--verify` re-checks everything below). Source of truth:
`assets/atari/extracted/mem_0400_3BFF.bin` (game image `$0400-$3BFF`,
SHA-256 `c844b16376705f2bf60398a4b31d9b247e17453cec18b969dea41fd560364e5d`,
matches the XEX load segment `$6380-$9C00` payload — provenance check PASS).
No pixel art is redrawn: every extracted byte comes from the image or from
the golden traces.

## 1. What was extracted (see `assets/atari/extracted/manifest.json`)

- **`tables/`** — 37 byte-exact table regions with source address/length/disasm
  refs in the manifest: music pitch tables (`$08C1`..), boat X init, the four
  PMG player-glyph sources (`$0945/$094D/$0955/$095D` → copied to
  `$341C/$351C/$3620/$3720`), score tables, message/rank/label strings
  (`$11DF-$1243`), HUD labels (`$1F86`), DLI colour-mix tables (`$15AC-$15B7`),
  DLI chain tables (`$15B8`), row offsets, type delay/dir tables, shot/explosion
  shape tables (`$1F42/$1F4A/$1F52`), PM lane masks (`$1F76`), pointer tables
  (`$1E80`), slot lookup (`$1F8F`), colour init (`$1F61`), DLI colour sources
  (`$1F6A`), SFX envelopes/patterns (`$1EA2-$1F41`), DL template (`$2512`),
  boot DL window (`$051F`), page-flip source (`$2500`), copy source (`$2D26`),
  and full screen RAM (`$2500-$2FFF`).
- **`screens/`** — `screenram_2500_2fff.bin`, `boot_rows.json` (DL walk of the
  load image + decoded mode-2 rows), `live_text_rows.json` (mode-2 rows decoded
  at frame 0 of title/play/bonus goldens).
- **`pmg/`** — `pmg_glyph_sources.png` (the 4 player shapes),
  `pmg_live_observations.json` (per-cell write timelines of `$3300-$37FF`
  reconstructed from every golden's `pmgmem` region diffs).
- **`charset_mode2.bin/.png`, `charset_mode4.bin/.png`, `charset_info.json`**
  — 1024 B each (`$2000-$23FF`, `$3800-$3BFF`); high codes are inverse flags
  (glyph = code & 0x7F), verified against on-screen inverse text.
- **`font_glyph_sheet.png`, `font_ascii_map.json`** — 1:1 font sheet + glyph→ASCII
  map with per-glyph basis (verified / visual / graphics). See
  `docs/atari_text_fit.md`.
- **`display_variants.json`** — measured fine-X/coarse tile-variant workload
  for G0 option A (see `tools/count_display_variants.py`): per row-pair, the
  observed (coarse=LMS&3, fine=HSCROL counter) combinations with frame counts,
  distinct 0.8x-resampled 8×8 tiles and distinct source cells per variant,
  totals vs the 256/table and 512/8 KiB-CHR budgets, state coverage
  (mode/level/player), and the LMS/counter cross-check against
  `docs/display_model_state.json` (21 910 frames, 36 mismatches — all at
  INIT/boundary-frame capture-timing edges, e.g. `p2_fire` f28,
  `bonus_two_player_highscore` f28/f7818).
- **`palette_fit.json`** — measured Atari→RGB table, band/cell colour sets,
  NES feasibility (see `docs/atari_palette_fit.md`).

## 2. Verification (all re-runnable)

`python tools/extract_atari_assets.py --verify`:
- manifest sha256/size vs files on disk: **PASS** (48 files)
- byte-exact round-trip of every image_range entry vs the image: **PASS** (37)
- XEX segment provenance (`$6400-$9BFF` → `$0400-$3BFF`): **PASS**
- determinism (re-extract into temp dir, byte-compare incl. manifest): **PASS**

`count_display_variants.py` and `check_palette_fit.py` are deterministic by
construction (fixed iteration, no randomness/timestamps); their JSON outputs
were observed identical across re-runs.

## 3. Open items / flags

1. `$1E80` pointer-pair tables extracted byte-exact, but the stored values are
   not coherent RAM pointers as-is — identity unresolved (may be relative or
   transformed by the copy routine at `$13A6-$13E0`). Kept as-is; do not assume.
2. `$1F52` (8 B) has no reference found in the reachable image; extracted and
   flagged, likely unused padding/alias.
3. Missile vertical positions were never captured in the goldens (PMG VPOS not
   sampled); missile-lane placement for the port remains a design input, not a
   measurement.
4. Boot-image rows 19-20 contain non-text pattern bytes (`$C0-$CF` block
   glyphs + stray codes); their rendered appearance in the title state is
   consistent with block-letter title art (see text-fit doc), but a
   row-by-row visual confirmation against a fresh capture was not performed.
5. PMG player-page control bytes (`$3400/$3500/$3600/$3700` +0..3 =
   `80 80 80 80`) are written at runtime by an unidentified writer; the
   shapes themselves are extracted.
6. HUD row 26 / score digits not captured (trace disp window ends at `$05FF`);
   re-capture with a wider window recommended in Stage 3 (see text-fit doc).
7. Three GTIA values (`$04/$24/$2A`) unresolved to RGB from the sampled
   screenshots — one Altirra probe recommended before G4 sign-off (see
   palette-fit doc).
---

Lead verification (2026-12-16, step 5): `python tools/extract_atari_assets.py --verify` re-run by
the lead: manifest sha256/size PASS (48 files), byte-exact round-trip vs image PASS (37
image_range files), XEX segment provenance PASS, determinism PASS, OVERALL PASS, exit 0.
`tools/count_display_variants.py` and `tools/check_palette_fit.py` re-run: the variant
script exits 1 after writing display_variants.json because of the 36 documented
capture-timing boundary mismatches (INIT/stall edges; the JSON is written) - treated as a
diagnostic count, not a pass/fail gate; palette script prints "FEASIBLE on the measured
subset" (186/280 cells conditional on the 3 unresolved GTIA values). Accepted. Open G4
items for the user: the 3 value probe, sprite-per-line zero margin (8/line), per-position
tiling infeasible (10,524 moving tiles) - the option-A pre-shifted strip design is the
plan, now measured.
