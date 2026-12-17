# PROGRESS — append-only history

History and rationale log. `HANDOFF.md` is the current state. Do not rewrite or reorder entries; append new ones at the end.
Once this file is long, find an entry with `Select-String -Path PROGRESS.md -Pattern '<title fragment>' -SimpleMatch` and read only that entry. Titles are stable; line numbers drift.
History of the completed NES phase: `archive/nes/PROGRESS.md` (read-only archive, kept for reference).

### 2026-12-17 - Phase 1 (NES) completed, accepted by the user, and archived

- User final playtest of the round-3 ROM (`F21ED900804370359B84A221AAD6BB01070B24234F64C63EDB14831C99EC028D`): "All playtests are green." The NES port is accepted; all user-facing bug entries were confirmed and marked `[x]` in `archive/nes/BUGS&FEATS.md`.
- NES phase docs moved to `archive/nes/` (`HANDOFF.md`, `PROGRESS.md`, `BUGS&FEATS.md`, `PORTING_PLAN.md`, `NEXT_SESSION.md`); fresh root `HANDOFF.md`/`PROGRESS.md`/`BUGS&FEATS.md` created for the next session; technical base (`docs/`, `tools/`, `tests/`, `src/`, `assets/atari/extracted/`) kept at root. `lead_probe_out/` added to `.gitignore` (local scratch/evidence). Committed and pushed on `qwen4-test` per the user's instruction.
- Next phase: Game Boy (GBC/DMG) not started - needs user go-ahead and its own plan. Known NES technical debt (pacing stalls on the final ROM, stale tests on F21ED900, sound gate not re-run on final, etc.) is listed in `archive/nes/HANDOFF.md`.
