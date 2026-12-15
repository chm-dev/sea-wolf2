# LESSONS — detailed rules and recipes (read on demand)

Read the section you need, not the whole file. `AGENTS.md` keeps the rules whose violation fails silently.
General tool knowledge copied from the River Raid / Road Race / Keystone Kapers ports. Game addresses and routine names in the examples belong to those games; use them only as method. Derive Seawolf II's own addresses from its XEX and record findings in `docs/ATARI_RE_SPEC.md`.

| Read this section when you are... | Section |
|---|---|
| Tracing or probing the Atari (AltirraBridge, breakpoints, captures) | "Reverse Engineering Tools" |
| Driving Mesen from a script or the MCP | "Mesen testing rules" |
| Driving Gearboy from a script or the MCP | "Gearboy testing rules" |
| Profiling, optimising, hot loops, banking, geometry | "Performance and build lessons" |
| Writing or testing sound | "Sound" |

## Reverse Engineering Tools

### 1. REA / Ghidra (static analysis)
- Load each code segment of the XEX at its load address (6502). Sea Wolf II is one segment `$6380-$9C00` with entry `$6380`; split it with `tools/dump_xex.py`. Other games have their own segment maps.
- Atari hardware register ranges: GTIA `$D000-$D01F`, POKEY `$D200-$D20F`, PIA `$D300-$D303`, ANTIC `$D400-$D40F`. OS shadows worth mapping: `VDSLST $0200`, `VVBLKI $0222`, `VVBLKD $0224`, `SDLSTL $0230`, `COLOR0-4 $02C4-$02C8`, `CHBAS $02F4`, `STICK0 $0278`, `STRIG0 $0284`.

### 2. AltirraBridge (dynamic analysis)
Full reference: `info/ALTIRRA_BRIDGE_NOTES.md`.
- **Server:** `F:\Emu\Atari800\Altirra\AlitrraBridge\AltirraBridgeServer.exe` (note spelling: `AlitrraBridge`).
- **Python SDK:** `F:\Emu\Atari800\Altirra\AlitrraBridge\sdk\python` (`from altirra_bridge import AltirraBridge`).
- **Critical rules:**
  - Always redirect `stdout` and `stderr` to files when starting the server. An un-drained `stderr=PIPE` hangs it.
  - Connect via `AltirraBridge.from_token_file(token_path)` from `%TEMP%\altirra-bridge-<pid>.token`. Stale tokens from a server that called `quit()` fail with `WinError 10061`; prefer the token of the live PID.
  - `a.boot(xex)` only arms the loader, and `a.frame(n)` is a **gate** that blocks on the next command. Step `a.frame(240)`-`a.frame(300)` after `boot()` before reading state. A multi-stage loader may need more.
  - Default video mode is `pal`; switch with `a.config("video", "ntsc")` for 60 Hz timing (NES NTSC reference).
  - Use `a.peek()` / `a.memdump()` for side-effect-free reads, and `with a.checkpoint():` for non-destructive RAM experiments.
  - Clean up server processes (`a.quit()` or `Stop-Process` on your own PID) and temporary files when done. `a.close()` leaves the server alive.
- **Breakpoints:**
  - Altirra expression syntax differs from C: equality is `=`, boolean AND is `&`, memory deref is `db($addr)`. `db(0x...)`, `==` and `&&` are rejected.
  - A conditional breakpoint is the reliable way to stop on a rare event; keep the condition simple, e.g. `(db($5d)=3)&(db($60)=2)`.
  - **Frame gates coalesce breakpoint hits.** If one frame hits twice, `a.frame(1)` may stop once and skip the other. For per-event capture use `a.cycles(2000)` + `a.clock()` and check `regs()["PC"]`.
  - After a hit, clear the breakpoint before stepping off the same PC, otherwise the step retriggers. Re-set it after the step.
  - With `frame()`, arm the gate **before** calling `resume()`.
  - `regs()` returns uppercase keys (`PC`, `A`, `X`, `Y`) with `$`-prefixed hex strings.
- **Capture recipe pattern (River Raid example):** break at the first instruction after the routine that builds the data you want (there `$AB80`, after the river-row renderer), dump zero page, the object arrays and the output buffer, then neutralise anything that would reset the trace (enemies, steering) before the next sample. A 2,600-row trace validated the Python model field by field.
- **Models:** translate a tricky generator into a Python model (`tools/*_model.py`), validate it against a trace (`tools/*_validate.py`), then check the C port against the model on the host. This caught bugs no emulator test saw.

### 3. Behaviour claims
- Sample the live game over time (state variables every N frames + screenshots) and see which variable actually moves. A few static reads led to a wrong claim on River Raid (attract "keeps scrolling" when it actually froze).
- Attract mode may mute sounds or skip logic; capture gameplay facts in real play.
- Mark each claim in `docs/ATARI_RE_SPEC.md` *verified* (matched against a live capture) or *hypothesis*.

## Mesen testing rules
Full reference: `info/MESEN_MCP_NOTES.md`. Launch flags are in `AGENTS.md`.
- **Handshake:** send `initialize` (`protocolVersion: "2024-11-05"`) *without* `Mcp-Session-Id`, capture the `Mcp-Session-Id` response header for all later requests, send `notifications/initialized`, and always include `Accept: application/json, text/event-stream`.
- **Reset window:** wait 900-1200 ms (until `frame=` advances in `mesen_get_status`) after `mesen_load_rom` or `mesen_reset` before breakpoints, save states or debugger tools.
- **Deterministic stepping:** pause and use `mesen_step {cpuType: "Nes", count: 1, stepType: "PpuFrame"}` for frame-exact assertions.
- **Input latching:** `mesen_input_override` latches buttons; always clear with `buttons: ""` in a `finally`.
- **Lua:** use `emu.log(...)`, never `print`. `io`/`os` are disabled and the log only returns at load time: use `persistent:true` and write results to free NES RAM (or CHR-RAM) with `emu.write`, then read them with `mesen_read_memory`. Persistent scripts survive `mesen_load_rom`: **restart MesenCE-MCP between Lua runs** or remove them (`mesen_remove_lua_script`), and call `mesen_resume_execution` after load/reset.
- **Cycle counting:** `emu.getState()["cpu.cycleCount"]` inside `emu.addMemoryCallback(..., emu.callbackType.exec, addr)` on function entries.
- **Addresses move** whenever the RAM layout changes: always read them from the `.noi`. Statics have no `.noi` symbol unless the build exports them (River Raid: `build.ps1 -Profile`).
- **Cleanup:** remove breakpoints/Lua scripts and stop MesenCE-MCP when finished if you started it.
- **A cart that boots into attract** needs its own start-game helper in the test client. The `startGame()` in the copied `tests/mcp_client.mjs` is River Raid's recipe (START after 60 frames); re-derive it for Seawolf II.

## Gearboy testing rules
Full reference: `info/GEARBOY_NOTES.md`. Launch flags are in `AGENTS.md`.
- **Protocol:** requests after `initialize` need `MCP-Protocol-Version: 2025-11-25`, or the notification gets HTTP 400. No session id.
- **Starts paused:** call `debug_continue`.
- **Memory:** `read_memory` area 6 is WRAM, offsets from `$C000`.
- **Profiler:** units are 70,224 per frame at any CPU speed. M-cycles = units / 4 in single speed, units / 2 in double speed. Statics appear only with an exporting build (`-DPROF_EXPORT_STATICS`). Banked calls are charged to `.call_hl`; a cycle-exact trace sees inside them.
- **Speed:** fast-forward does not speed up headless runs; keep benchmarks short.
- **DMG mode:** `ForceDMG = true` in `emulators/gearboy/config.ini` is read only with `--portable`; `get_media_info.is_cgb` is the header flag, not the running mode. Confirm the mode from the boot registers.
- **Own process only:** start a fresh Gearboy per test on its own port and stop only its PID; other agents may run theirs. Never stop `Gearboy` by name. (River Raid's wrapper is `C:\dev\AI\!ATARI_PORTS\river-raid-port\tests\gb\run_emu.ps1`; copy and adapt when the GB phase starts.)
- Gearboy does not model the mode-3 VRAM write lockout, so VRAM timing is reasoning, not measurement, until real hardware.

## Performance and build lessons
1. **Inline `__asm` must live in its own function.** SDCC keeps values in registers across an asm block; an asm fill in the middle of C corrupted data while state tests still passed. Verify with real output (tile pixels, OAM), diffing two ROMs.
2. **Frame loop shape (River Raid example):** scrolling + sound at 60 Hz, game logic at 30 Hz in two groups on alternate frames so their costs never land on the same frame. All time-dependent code uses elapsed ticks (`sys_time`), never "one call = one frame".
3. **NES frame budget:** 29,780 CPU cycles per NTSC frame; GBDK's faked split (`add_LCD`) spins ~5.4k of them in the NMI. A pass that misses the frame costs a duplicate frame.
4. **Profile peaks, not averages.** Measure the late passes first (what they contain), then per frame, then per function. Samplers are approximate (~10-15% low): check a hot spot in more than one view.
5. **SDCC code shape:** count `setupDPTR` and `jsr __mul` per function in `lcc ... -S` output before blaming the compiler. Hand-written 6502/sm83 in its own function is the fix for hot loops; hard-coded constants get a compile-time `typedef char x[(A == 88u) ? 1 : -1];` assert, and a C fallback under `#ifndef __SDCC` keeps the host harnesses building.
6. **Prove an optimisation by diffing output**, not only with a test. Dump what the old and new builds produce (OAM, tiles) and compare byte for byte. The reference must be independent of the change: a C rewrite that copied the NES OAM byte order made every GBC enemy invisible, and the asm written from it matched it perfectly (0 errors). Before a handover, also look at a screenshot.
7. **Fixed-bank / RAM overflow is silent.** NES: the fixed bank past `$FFFA` silently doubles the ROM. The build script must print the ROM size and free RAM and throw on overflow; also read `_XINIT`/`_CODE_n` in the `.map`.
8. **Geometry constants in one place** (`config.h`); any literal copy in asm gets a compile-time assert.
9. **Caches keyed by a signature** must be invalidated by every writer of the underlying buffer.
10. **Scripting traps (PowerShell):** do not pass build switches as `@array` to a build script (they bind positionally); a `Write-Host` "Built" line is not captured by `>`, use `*>&1` and check the file time; a failed check does not stop later commands on the same line. Source files may be CRLF: edit with the Edit tool.
11. **Fuller NES-specific lessons** (Mesen, NES APU, frame budget, banking) live in River Raid's `archive/nes/LESSONS.md`.

## Sound
- `emu.getState()` exposes the live NES APU (`apu.square1.realPeriod`, `apu.noise.envelope.volume`, each channel's `envelope.lengthCounter.counter`): test what is audible, not register writes.
- A **zero length counter silences a channel even with the halt flag set**: write `$4003/$4007/$400F` with a length load at least once.
- Keep a per-channel "still holds a tone" shadow and silence from it, or a channel can hang at its last volume.
- POKEY to 2A03 (River Raid): `f = 63920/(2*(AUDF+1))`, pulse `p = 111861/f - 1`; `AUDC` low nibble = volume, bits 7-5 = distortion. Poly/noise distortions go to the noise channel at the same bit rate; only pure tones (`$A0`) go to a pulse channel.
- Capture with `a.audio_state()` per frame in real play, not attract.
- Sound values come from live Atari captures in real play, including POKEY distortion bits, not only AUDF pitch.
