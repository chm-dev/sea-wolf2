# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-15 · **Branch:** `main` (nothing staged or committed) ·
**Phase:** NES port plan written, awaiting user review; no source, build or tests yet.

## Current state: NES port plan written

Done this session:
- **`PORTING_PLAN.md`** - NES-only phase 1 plan (user: Game Boy comes after NES), with working
  decisions D1-D14, 7 stages, gates G0-G4, hardware mapping, verification and risks.
- Recon only: XEX relocator reconstructed; relocated image at `$0400-$3BFF`; linear
  disassembly in `docs/atari_disasm_0400.txt` / `docs/atari_disasm_linear.txt`; live Altirra
  captures and RAM dumps under `assets/atari/runtime/boot/`.
- Recon findings and open questions are in `PORTING_PLAN.md` section 2. The final spec still
  has to be written in Stage 1; nothing is implemented yet.

Not done: `docs/ATARI_RE_SPEC.md`, source, `build.ps1`, tests, ROMs. The port plan is the
current deliverable.

## Key verified Atari facts (details in the plan)

- `xex/Seawolf II.xex` is 14,477 bytes, SHA-256 `70ab5622...3914603`. The `$6380` code copies
  `$6400-$9BFF` to `$0400-$3BFF` (56 x 256 bytes) and jumps to `$0600`; the `$9C00` byte is not
  copied. Run vector is `$6380`.
- Gameplay runs in the **deferred VBI at `$0965`**; the foreground loop `$0788` waits for
  `RTCLOK`, reads console keys, handles title music/presentation. START restarts play via
  `$0612`; `$04C6` is 1 = attract, 0 = play.
- Active screen is **320x216 physical pixels**, 40x27 character cells, 20 mode-4 rows and 4
  mode-2 rows; charsets at `$2000` (mode 2) and `$3800` (mode 4) are switched by DLI. The
  mode-4 picture is 160 logical pixels wide (2 colour clocks per logical pixel).
- `$051F` holds a 216-line display list with 13 DLIs per frame. DLIs change colours, `CHBASE`,
  `HSCROL` and player X. Moving targets and player rows are drawn by shifting those mode-4
  display-list row pointers + HSCROL (`$1277`/`$3008`; helper called with indices 3,4,5 in one
  path; 16 rows carry the HSCROL bit).
- Game flow: START from the attract/high-score page starts a round; `$3087` is BCD seconds
  (99 at start, decrements each 60 frames). On expiry, no qualifying score returns to attract;
  a qualifying score prints "NEXT BONUS TIME AT", raises the threshold by `$45`, sets TIME to
  `30` and continues. A separate `$04CD:$04CC=$8F00` frame timeout also returns to attract.
- Controls: left/right + fire only. SELECT toggles `$04C7` (last-player index 0/1); OPTION
  toggles `$04CE` (level 0=ADMIRAL, 1=ENSIGN). No keyboard.
- 4 player glyphs + 4 missiles + 8 shot/explosion slots use PMG; GTIA collision latches are
  read into `$3095` and cleared per frame. Software collision must reproduce them.
- POKEY 4 channels: title tune = four pure tones; shot/explosion noise; channel 3 periodic noise
  for target type 5/6; channel 4 tone for target type 7. POKEY `RANDOM` is read at 4 spawn sites.
- One measured path (300 frames, play, no input): 8,960,400 cycles = 29,868/frame; 53.8% is the
  `$078A/$078C` frame poll; ~13,800/frame for the rest (VBI/DLI/game/sound). NES adds the
  display work ANTIC did for free.

## Next steps, in this order

1. User reviews `PORTING_PLAN.md`; Stage 0 starts only after that. The plan's first decisions
   are gate **G0** (raster/runtime/mapper after the Stage 0 spike) and **G1** (accept the
   proposed 0.8x horizontal fit).
2. **Stage 0:** extend Atari profiles, build the throwaway NES display spike, produce 0.8x
   preview shots, write `docs/FEASIBILITY.md`, stop at G0/G1.
3. **Stage 1:** whole-game survey + `docs/ATARI_RE_SPEC.md` + asset extraction; gates G2
   (input mapping) and G3 (RNG).

## Where to look

| Topic | File |
|---|---|
| Rules and standing conventions | `AGENTS.md` |
| **The plan (read this)** | `PORTING_PLAN.md` |
| History / rationale | `PROGRESS.md` (grep, do not read whole) |
| Bugs and features | `BUGS&FEATS.md` |
| General tool docs | `info/README.md` |
| Copied tools and their status | `tools/README.md` |
| Raw recon artifacts | `assets/atari/extracted/`, `assets/atari/runtime/boot/`, `docs/atari_disasm*.txt` |
| Atari findings (final spec) | `docs/ATARI_RE_SPEC.md` - **not yet written** |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry without reading it
(`Add-Content -Path PROGRESS.md -Encoding utf8 -Value @'...'@`), do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer, MesenCE-MCP or Gearboy process you started.
