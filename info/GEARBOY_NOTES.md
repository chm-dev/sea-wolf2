# Gearboy (GB/GBC emulator with MCP server)

`./emulators/gearboy/Gearboy.exe`, gitignored, local to this machine. General tool knowledge copied from the River Raid and Keystone Kapers ports.

- **Launch (headless):** `emulators/gearboy/Gearboy.exe --portable --headless --mcp-http --mcp-http-port 7777 rom.gb rom.noi`. Endpoint `http://127.0.0.1:7777/mcp`; the ROM and optional `.noi` symbol file are positional arguments.
- **Use `--portable`** so `emulators/gearboy/config.ini` is read. Without it a CGB-only (`$C0`) ROM can boot as a DMG here (`_cpu` = `$01`, `is_cgb` still true in `get_media_info`). A CGB-compatible (`$80`) ROM picks its path from `_cpu`.
- **Starts paused:** call `debug_continue`.
- **Protocol:** requests after `initialize` need the header `MCP-Protocol-Version: 2025-11-25`; there is no session id.
- **Memory:** `read_memory` area 6 is WRAM, offsets from `$C000`.
- **Profiler:** `set_profiler` + `get_profiler_data`; units are 70,224 per frame at any CPU speed. M-cycles = units / 4 in single speed, units / 2 in double speed. Statics appear only with an exporting build (River Raid: `-DPROF_EXPORT_STATICS`). Banked calls are charged to `.call_hl`; a cycle-exact trace sees inside them.
- **Speed:** fast-forward does not speed up headless runs; keep benchmarks short.
- **DMG mode:** `ForceDMG = true` is read only from `emulators/gearboy/config.ini` with `--portable`. Use a private config copy for DMG tests; do not edit the shared config. `get_media_info.is_cgb` is the header flag, not the running mode; confirm the mode from boot registers. `ForceDMG = true` also forces a CGB-compatible (`$80`) ROM into DMG mode (`_cpu` = `$01`).
- **Own process only:** start a fresh Gearboy per test on its own port and stop only its PID; other agents may run theirs. Never stop `Gearboy` by name.
- Gearboy does not model the mode-3 VRAM write lockout, so VRAM timing is reasoning, not measurement, until real hardware.

## Reusable pieces

- MCP client copied to this workspace: `tests/gb/gearboy_client.mjs`.
- Working wrappers/recipes in the River Raid project (`C:\dev\AI\!ATARI_PORTS\river-raid-port\tests\gb\`): `gearboy_client.mjs`, `profile_play.mjs`, `run_emu.ps1`, `sprite_check.mjs`, `pass_log.mjs`, `trace_prof.mjs`, `sprite_check.mjs`. Copy and adapt when the GB phase starts.
- Keystone Kapers has a step-file wrapper (`tests/gb/run_gbc.ps1` + `shots.mjs`). Not copied here yet.
