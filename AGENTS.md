# AGENTS.md — Seawolf II port workspace rules

Stable rules only. Current status, next steps and open questions live in `HANDOFF.md`.
Adapted from the finished River Raid port (`C:\dev\AI\!ATARI_PORTS\river-raid-port`) and the Road Race / Keystone Kapers ports, whose workflow this workspace follows.

## Project status
- **Workspace prepared 2026-12-15; no port plan, source, build or tests yet.** Next step is the port plan (`PORTING_PLAN.md`). Read `HANDOFF.md` first.
- **`PROGRESS.md` is append-only history.** Once it grows, do not read it whole: grep for a keyword and read only the matching `### date - title` entry. Append with `Add-Content` (recipe at the bottom of `HANDOFF.md`).
- **The plan** (once written) is `PORTING_PLAN.md`; a later phase gets its own plan (e.g. `GB_PORT_PLAN.md`).
- **Bugs and features** live in root `BUGS&FEATS.md`.
- **Keep `HANDOFF.md` small** (target ~100 lines, up to ~150 when clearly valuable). On every rewrite remove finished items and anything only historical; detail goes in a `PROGRESS.md` entry or `BUGS&FEATS.md`, with at most a one-line pointer in the handoff.
- When a phase ends, move its `HANDOFF.md`, `PROGRESS.md`, plan and `BUGS&FEATS.md` into `archive/<platform>/` (as River Raid did with `archive/nes/`, `archive/gbc/`, `archive/dmg/`) and start fresh root files.

## Project overview
Port of the Atari 8-bit **Seawolf II** (`xex/Seawolf II.xex`, 14,477 bytes) to Nintendo 8-bit platforms in C with **GBDK-2020 v4.5.0** (`./gbdk`).
- **Target platforms and order are fixed by `PORTING_PLAN.md`.** The sibling ports target NES first, then Game Boy Color and DMG from one shared source tree with platform code behind `src/platform.h`; confirm the scope for this project in planning.
- **Goal: as faithful as possible.** Game logic, data and sound are recovered from the Atari binary by reverse engineering (disassembly + live captures). No Atari source code is used. Do not guess behaviour or values; derive them and verify against the running original.
- **Atari ground truth** (to be produced): `docs/ATARI_RE_SPEC.md`, `docs/atari_disasm*.txt`, `assets/atari/extracted/`. Do not redraw original art that can be extracted.
- **Verified XEX shape (2026-12-15):** 14,477 bytes, SHA-256 `70ab562278a5f3216961924775b1b7fa2b5e90eada204e3e645a05f8a3914603`; one load segment `$6380-$9C00` (14,465 bytes) and a 2-byte run segment `$02E0-$02E1` = `$6380`, so the image loads at `$6380` with entry `$6380`. Split it with `tools/dump_xex.py`.
- **Hand-written assembly is allowed where it pays**, in its own function, with the C version kept as the reference for a byte-for-byte check.
- **Atari 6502 routines may be carried over almost line by line as NES asm** (same CPU) where speed or exact behaviour needs it (user rule from Road Race, 2026-12-03). Each one lives in its own function and is checked against its validated Python model (host 6502 emulator or Mesen) instead of a C version. Non-critical code stays C.
- **NES runtime and mapper:** an own `crt0` (`lcc -no-crt`) is allowed when GBDK's NMI/split handling is in the way. A mapper change (e.g. MMC3) is a sub-project and needs the user's approval with measurements.

## Toolchain & build (`./gbdk`)
- **No build scripts exist yet**; the plan defines the targets and the first milestone. The conventions below are the sibling projects' rules.
- **NES compile:** `./gbdk/bin/lcc -mmos6502:nes` (SDCC `mos6502`). This GBDK build **rejects** the shorter `-mnes` spelling.
- **GB compile (when the GB phase starts):** `./gbdk/bin/lcc -msm83:gb` (SDCC `sm83`); MBC5 banking via `-Wl-yt0x19 -Wl-yo<banks>`.
- **Always link with `-Wl-j -Wl-m`** so the `.noi` symbol file and `.map` are generated; the emulator test scripts read addresses from the `.noi`.
- **Build scripts:** expected `build.ps1` (NES) and later `build_gbc.ps1` (GBC/DMG), PowerShell, with checks that fail loudly (ROM size, bank/RAM overflow). A `Makefile` may mirror them.
- **Asset conversion:** `./gbdk/bin/png2asset`, `./gbdk/bin/gbcompress`, plus Python generators in `tools/`.
- **Shared files** pick the SDK header through `src/platform.h` and branch on `__SDCC_sm83`; never include `<nes/nes.h>` or `<gb/gb.h>` directly in shared files. After touching a shared file, build every target that exists.
- Toolchain details and platform gotchas: `info/GBDK_BUILD_NOTES.md`.

### GBDK / SDCC coding rules (learned on River Raid; they fail silently)
1. **Flat static state.** Globals and fixed-size arrays, not deep call stacks or pointers to stack locals.
2. **ISRs stay short.** NES: mark `add_VBL()`/`add_LCD()`/`add_TIM()` handlers and their callees `NO_OVERLAY_LOCALS` / `#pragma nooverlay`. Never call a `BANKED` function from an ISR. Never replace `vsync()` with a busy-wait (it runs the deferred handlers and arms OAM DMA).
3. **SDCC local aliasing.** Do not keep a block-local value live across a call in a complex function; SDCC can give it the callee's slot and it silently changes. Use a file-scope `static`.
4. **Inline `__asm` goes in its own function.** SDCC keeps values in registers across an asm block and corrupts the surrounding C. Verify with real output (pixels/tiles), not only state tests.
5. **Banks and fixed-bank overflow.** The linker does **not** fail on overflow (NES: fixed bank past `$FFFA` silently makes a bigger ROM; GB: code past its bank window). After every link check the ROM size and the `.map`; treat the `.map` as the source of truth. Keep banked modules in a real bank.
6. **RAM budget.** NES has 2 KB internal RAM; the build script prints free RAM and throws on overflow. Platform-only globals sit inside their `#ifdef`.
7. **VRAM budget.** Never redraw full screens during play; stream small updates per frame. GBDK-NES's VRAM transfer buffer is 136 bytes and `set_bkg_data`/`set_vram_byte` are expensive.
8. **Time-based logic.** Use `sys_time`/elapsed ticks for elapsed frames; profile peaks, not averages; prove an optimisation by diffing output (`info/LESSONS.md`).

## Emulators and tests
- **NES: MesenCE-MCP** (`./emulators/MesenCE-MCP/MesenCE-MCP-Windows.exe`). Launch flags:
  `--mcp --mcp-port=9100 --enableStdout --doNotSaveSettings --preferences.pauseWhenInBackground=false --preferences.pauseWhenInMenusAndConfig=false --preferences.disableOsd=true --video.videoFilter=None --nes.region=Ntsc`
  Handshake, Lua and input rules: `info/LESSONS.md` → "Mesen testing rules"; full reference `info/MESEN_MCP_NOTES.md`. Stop the emulator if you started it.
- **GB/GBC: Gearboy** (`./emulators/gearboy`): `emulators/gearboy/Gearboy.exe --portable --headless --mcp-http --mcp-http-port 7777 rom.gb rom.noi`, endpoint `http://127.0.0.1:7777/mcp`. Starts paused (`debug_continue`); requests after `initialize` need `MCP-Protocol-Version: 2025-11-25`. Details: `info/GEARBOY_NOTES.md`. Stop only the emulator PID you started.
- **Test scripts** are Node `.mjs` (in `tests/`, GB ones in `tests/gb/`) plus host checks (`tests/host_*.ps1`, C built with `zig cc` against a Python model in `tools/`). **Reusable clients copied here:** `tests/mcp_client.mjs` (Mesen) and `tests/gb/gearboy_client.mjs` (Gearboy). The `startGame()` helper in the Mesen client is River Raid's recipe, not Seawolf II's. Working suites/wrappers from River Raid, Road Race and Keystone Kapers are the reference to adapt; do not port a test until its game's design is this port's.
- `gbdk/`, `emulators/` (local MesenCE-MCP and Gearboy), `xex/`, `build/`, `roms/`, `shots/` are git-ignored and local to this machine.

## Atari reverse engineering
- **Static:** REA / Ghidra (6502). Atari registers: GTIA `$D000-$D01F`, POKEY `$D200-$D20F`, PIA `$D300-$D303`, ANTIC `$D400-$D40F`.
- **Dynamic:** AltirraBridge at `F:\Emu\Atari800\Altirra\AlitrraBridge\` (note the spelling), Python SDK in `sdk\python`. Rules: `info/LESSONS.md` → "Reverse Engineering Tools"; API: `info/ALTIRRA_BRIDGE_NOTES.md`. Read both before starting a trace.
- **Verify behaviour over time.** Combine the disassembly with a live trace over many frames (state variables + screenshots); do not conclude from a few static reads. State uncertainty and mark each claim in `docs/ATARI_RE_SPEC.md` *verified* or *hypothesis*.
- **Sound values come from live Atari captures in real play** (not attract, which may mute sounds), including POKEY distortion bits, not only AUDF pitch.
- **Validated models:** port tricky generators/logic to a Python model first, validate it against Altirra traces, then check the C port against the model on the host.
- **Base tools copied here:** `dump_xex.py`, `dis6502.py`, `disasm_stats.py`, `altirra_probe.py`, `atari_snapshot.py`, `atari_trace.py`, `patch_nes_header.py` (see `tools/README.md`). More general probes live in the sibling ports' `tools/` and can be copied when needed.

## Orchestration (user rule, 2026-12-15)

- **The lead agent (DeepSeek Flash) is the orchestrator; most of the work is done by subagents.** The lead prepares task briefs, splits the work into small self-contained tasks so outcomes can be verified often, delegates them, and verifies each outcome itself before moving on. It should not do the bulk of the implementation; it may make small targeted corrections, integration edits and the status files.
- **Subagents run the local Qwen4 model** (`qwen4-fast` / `Qwen4-35B-A3B`) with **reasoning effort `xhigh`** — always pass `reasoning_effort: "xhigh"` when spawning.
- **One subagent at a time.** Never run two concurrently: there is one shared, VRAM-constrained local model server. Wait for the current subagent to finish (or stop it) before spawning the next.
- **Task briefs must include:** read `AGENTS.md` and `HANDOFF.md` first; the exact scope and non-goals; the deliverable file paths; how the result will be verified (real tool output, tests, addresses/traces — not assertions); "do not guess, mark each claim *verified* or *hypothesis*"; do not edit `HANDOFF.md`, `PROGRESS.md`, `AGENTS.md` or `PORTING_PLAN.md` unless the task says so; no git commits/add; stop any emulator/server they started and remove their temp files.
- **Verify, do not trust the report.** Re-run the scripts/tests, spot-check key claims against the binary or a live trace, and check the files parse (JSON/documents) before accepting a task. A subagent's summary is a claim, not evidence.
- **If the subagent consistently returns largely incorrect or flawed results, pause and report it to the user** with the evidence; do not silently work around it.
- **Subagent access (user rule, 2026-12-15):** subagents must read/write the whole workspace and its subdirectories, read `C:\dev\AI\!ATARI_PORTS`, and be able to run every emulator and the Altirra bridge. Anything else should need approval from the lead or the user; **if that narrower policy cannot be expressed, give the subagent full access.** The current harness cannot set a per-subagent policy (a child inherits the session policy at spawn and its approval prompts are pinned off), so the approved fallback applies: **spawn subagents from a full-access session** (the current session is `danger-full-access`). If a child reports write/run denials, check the session policy and re-spawn from full access rather than treating it as a model failure.
- Full access is for the task only: the brief must state what the subagent may run/touch, and the lead reviews its actions and files. Do not use child access for unrelated machine changes.

## Workflow
- **The user runs the playtests.** Build the ROM, say it is built but not play-tested, hand over a checklist with exact repro steps, and stop. Do not drive the emulator to confirm gameplay fixes. Existing regression suites are run when relevant or asked.
- **Bugs and features:** root `BUGS&FEATS.md`. Mark a fix `[~]` until the user confirms it in play, then `[x]`.
- **Branches:** work on `main`. Branch only for risky or throwaway experiments (`experiment/...`), never a scratch copy of the tree. A platform phase may get its own working branch when the user asks. Merging is the user's call.
- **No commits.** Do not run `git commit`, `git add`, `git push` or anything that changes git history or the index. Leave changes in the working tree; the user commits.
- **Session end:** rewrite `HANDOFF.md`, append one `PROGRESS.md` entry (without reading it), summarise what changed and which ROMs were rebuilt. Do not edit `AGENTS.md` for status.

## Tool docs (`info/`, read only the one you need in this session)
| Doc | Read when |
|---|---|
| `info/ALTIRRA_BRIDGE_NOTES.md` | Probing the Atari game (server start, token, frame gates, breakpoints, profiler, memory). |
| `info/MESEN_MCP_NOTES.md` | Running/testing NES ROMs in Mesen (start, MCP tools, screenshots, memory, Lua). |
| `info/GBDK_BUILD_NOTES.md` | Building NES/GB ROMs, GBDK flags, RAM layout, SDCC pitfalls. |
| `info/GEARBOY_NOTES.md` | Running/testing GB/GBC ROMs. |
| `info/LESSONS.md` | RE tool rules and porting lessons. |
Index: `info/README.md`. General tool knowledge goes in `info/`, project status in `HANDOFF.md`/`docs/`.
