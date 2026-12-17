# Seawolf II — Nintendo 8-bit ports

Port of the Atari 8-bit **Seawolf II** (`xex/Seawolf II.xex`) to Nintendo 8-bit platforms, driven by reverse engineering of the Atari binary.

**Status:** Phase 1 (NES) is **complete and accepted by the user** (final playtest 2026-12-17 on ROM `F21ED900...`). NES phase docs and history are archived in `archive/nes/` (`HANDOFF.md`, `PROGRESS.md`, `BUGS&FEATS.md`, `PORTING_PLAN.md`). **NES polish is in progress** on the same branch: two bugs reported after the accepted playtest (single-player P1 HUD row; title water/boat-art animation) are fixed and lead-tested, awaiting the user's playtest; see `BUGS&FEATS.md`, `HANDOFF.md` and `docs/TITLE_FAMS.md`. Rules: `AGENTS.md`.

The next phase, Game Boy (GBC/DMG), has not started and needs its own plan (see `AGENTS.md` / `archive/nes/PORTING_PLAN.md` for the phase-1 scope).

Toolchain and emulators are local and git-ignored: `gbdk/` (GBDK-2020 v4.5.0), `emulators/MesenCE-MCP/` (NES), `emulators/gearboy/` (GB/GBC). General tool docs are in `info/`.
