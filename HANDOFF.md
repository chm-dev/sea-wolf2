# HANDOFF - read this first

Short, current, rewritten every session. Rules are in `AGENTS.md`; history is `PROGRESS.md`
(append-only; grep it).

**Last updated:** 2026-12-16 (stop notice) · **Branch:** `qwen4-test`, commits pushed ·
**Phase: STOPPED by the user — the NES port is broken end to end; the next session is a
REMEDIATION project, not a continuation.**

## Where things stand

**User verdict (2026-12-16, after running the ROM): everything is broken — sound, screen,
gameplay, input.** Observed by the user on the latest ROM: the screen position is
completely off, controller input moves the screen offset, gameplay is wrong, the title
never disappears, sound is completely off. The user does NOT trust the Atari ground-truth
claim either ("not sure if atari ground truth is fine") — every layer is suspect until
independently re-proven.

**What was wrong (post-mortem, in `PROGRESS.md` 2026-12-16 entries):** the orchestrator
(the lead model) let subagents (local Qwen4) be the only verifiers. Their suites checked
RAM/state readbacks and self-built composites, never the user-visible picture; the lead
re-ran executables and accepted the numbers, relabeled failures as "flakes", and declared
the emulator screenshot path "broken on this host" when it was actually showing the broken
ROM. Screens were never compared to the Atari reference at pixel level until too late, and
a 77% "match" on flat colour bands was treated as fidelity while the title decode was
wrong from Stage 3 onward. Everything built after that inherited the error.

**Current tree:** commits up to `19c7535` (PROGRESS stop notice). ROM `roms/seawolf2.nes`
builds (65,552 B, mapper 30, CHR-RAM, vertical, free RAM 658 B) but is NOT a deliverable —
do not treat it as a base to patch. Treat all "PASS" statements in the stage docs
(STAGE2..STAGE7, PLAYTEST, STAGE7_REPORT) as unverified claims, not evidence.

## Next session: remediation plan (user-directed, with subagents + orchestrator verification)

### 0. Non-negotiable verification policy (write `docs/VERIFICATION_POLICY.md` first, apply to every gate)

1. **The orchestrator (bigger model) is the only verifier.** Subagent messages are claims,
   never evidence. "Verified" means: the orchestrator ran it itself, with its own output,
   and looked at the result.
2. **Gates are user-visible results.** Every stage gate compares a REAL emulator frame
   (or sound register trace) against the Atari reference at the same game state — a
   side-by-side image the orchestrator opens and inspects, plus a pixel diff. State/RAM
   tests are support evidence only; they never pass a gate alone.
3. **No self-validating tests.** A test written by the implementer that checks the
   implementer's own assumptions (composites re-derived from the same data) is not
   evidence. Reference sides come from the Atari emulator captures.
4. **Negative control:** a gate must be shown to FAIL on a perturbed build/perturbed
   reference (non-vacuous).
5. **"The tool is broken" is never accepted** without proof against a known-good
   ROM/screenshot. (This host's `mesen_take_screenshot` did return the true broken picture
   — that was the ROM, not the tool.)
6. Percentages are banned as sole evidence. The gate is the picture (and the sound).
7. User runs playtests; the orchestrator does not claim gameplay.

### 1. Re-verify the Atari ground truth (do NOT assume it is fine — user challenge)

- Re-run the Atari capture/model chain fresh and independently: `tools/atari_states.py`
  (14 scenarios) on a fresh AltirraBridgeServer, re-check the manifest; re-run the 5
  validators (`spawn/collision/movement/flow/sound_validate.py`) yourself.
- **Re-derive the display model from scratch against real Altirra screenshots**: decode
  the grammar of the title/play screens (mode-4 glyph mode, mode-2 text, HSCROL, the
  display-list page flip, row colours) and validate pixel-by-pixel against the captures
  (`shots/recon/atari_*.png`). Known open: surface boats/submarines/clouds not explained
  by the current decode; the $04/$24/$2A provisional colours; the 3-value probe.
- The Atari asset extraction (37 image-range binaries byte-exact vs `mem_0400_3BFF.bin`)
  can be re-checked cheaply; the raw bytes were never the issue — the decode MODEL was.

### 2. Rebuild the NES side stage by stage, gates before the next step

- **S2 scaffold:** clean build OK (build.ps1), ROM boots; gate: real frozenset-validated
  Mesen screenshot of a known placeholder vs expected.
- **S3 display engine:** gate: the emulator's own screen for title and play vs the Atari
  reference (0.8x + text reflow + palette compromises documented), verified by the
  orchestrator with side-by-sides. Known bug class to avoid repeating: PPUCTRL pattern
  select, palette bank, attribute packing, mode-4/mode-2 decode, NMI upload ordering.
- **S4 gameplay core:** gate: scripted real-input session in the emulator vs the Atari
  trace at the same frames (position, shots, hits, score, timer) — screen + state.
- **S5 flow:** gate: attract→play→round-end→bonus→return with two players, screens
  compared; the title must disappear on START (user-reported failure).
- **S6 sound:** gate: APU register trace from a real run vs the live POKEY inventory, plus
  the user's listen; the 2A03 allocation documented (4-voice compromise).
- **S7 polish:** full regression, both controllers, worst-case profile, playtest.

### 3. Subagent pattern that works (use it)

- One subagent at a time, full access, brief includes: read AGENTS.md + this file,
  exact scope, deliverable paths, how the orchestrator will verify (real runs, addresses,
  screens), "do not guess; tag every claim", docs updated in the same change, stop
  servers/emulators, no git add/commit (the orchestrator commits per finished task, with
  docs updated between steps).
- The orchestrator reviews files, re-runs the commands, opens the outputs, and only then
  marks the task done; failures go back to the subagent (or are fixed by the lead) before
  the next task.

## Known traps (do not repeat)

- **Display decode:** the title decode was wrong from Stage 3 (mode-4 is glyph-based:
  screen code bit 7 = inverse, bits 6:0 -> $3800 glyph; 4 logical px of 2 bits per glyph
  byte; HSCROL shifts by counter*2 px; mode-2 rows are single 40-byte char lines reused
  per scanline). Old tools: `atari_dlkit.mode4_pixel`, `analyse_display.decode_frame`;
  the corrected model is in the current tree but the *result* is still unverified by the
  user's eyes.
- **Screen position / input moving the screen offset (user report):** apply ported input
  state must never reach PPUSCROLL/PPUCTRL; hunt it in nes_display.c/nes_input.c/nes_nmi.s.
- **Title never disappears on START (user report):** the scene switch/upload + mode
  machine in nes_display.c/nes_upload.c/nes_gameplay flow.
- **Gameplay wrong:** game_logic.c/objects.c/game_state.c vs the validated Python models
  (host parity) and vs real play.
- **Sound off:** nes_sound.c APU programming and the table conversions.
- **The Atari-side claims** (goldens/models) are the strongest part but the user
  challenged them — re-run before trusting.

## Where to look

| Topic | File |
|---|---|
| Rules and standing conventions | `AGENTS.md` |
| Port plan | `PORTING_PLAN.md` |
| Atari address map (step 1) | `docs/atari_symbols.md` |
| Atari state captures (step 2) | `docs/atari_states.md`, `tools/atari_states.py`, `tests/data/atari_states.json` |
| Atari live traces (step 3) | `docs/atari_traces.md`, `tools/atari_trace.py`, `tests/data/atari_trace_*.json` |
| Atari models (step 4) | `docs/atari_models.md`, `tools/*_model.py`, `tools/*_validate.py` |
| Extracted assets (step 5) | `docs/atari_assets.md`, `assets/atari/extracted/` |
| Sound inventory (step 6) | `docs/atari_sound_inventory.md`, `tests/data/atari_sound_*.json` |
| Spec (step 7) | `docs/ATARI_RE_SPEC.md` |
| NES stage docs (claims — re-verify) | `docs/STAGE2_BUILD.md` .. `docs/STAGE7_REPORT.md`, `docs/PLAYTEST.md` |
| History / post-mortem | `PROGRESS.md` (grep 2026-12-16 "stop notice") |
| Bugs and features | `BUGS&FEATS.md` |

## End of session

Rewrite this file (short), append one `PROGRESS.md` entry, do not edit `AGENTS.md` for
status. Stop any AltirraBridgeServer / MesenCE-MCP / Gearboy you started. Commit and push
after each successful task (user, 2026-12-15), with docs updated in the same commit.
