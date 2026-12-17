/*
 * nes_pacing.mjs - main-loop pacing gate (MesenCE-MCP, paused, 1 PPU frame
 * per mesen_step).  The Atari runs its deferred VBI once per displayed
 * frame; the port must advance game_frames by exactly 1 per PPU frame in
 * every state (attract settle, play idle, firing / ammo / reload / hits).
 *
 * The 2026-12-16 performance bug (title OAM rebuild, per-frame OAM hide loop
 * and 73-cell HUD rescans) made the loop take two PPU frames per game frame
 * in bursts; this script is the gate for it.  It records the per-frame
 * game_frames deltas and FAILS if any delta is not 1 inside the measured
 * windows.
 *
 * Usage: node tests/nes_pacing.mjs [--frames N] [--rom path] [--noi path]
 *   MESEN_MCP_URL (default http://localhost:9100/mcp)
 * Writes tests/data/nes_pacing.json and prints the delta strings.
 */
import fs from 'node:fs';
import path from 'node:path';
import { init, callTool, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';
import { writeJsonFileRobust } from './robust_json.mjs';

const argv = process.argv.slice(2);
let N = 300, ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes'), NOI = path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi');
for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--frames') N = parseInt(argv[++i], 10);
    else if (argv[i] === '--rom') ROM = path.resolve(argv[++i]);
    else if (argv[i] === '--noi') NOI = path.resolve(argv[++i]);
    else throw new Error('unknown arg ' + argv[i]);
}
const SYM = symbolsFromNoi(NOI);
const S = n => requireSymbol(SYM, n);
const GF = S('game_frames'), OS = S('sw_os'), ST = S('sw_st');
const results = [];
function check(name, ok, detail) {
    results.push({ name, ok, detail });
    console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`);
}
await init();
await callTool('mesen_playback', { action: 'pause' });
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await sleep(700);
await callTool('mesen_reset', { type: 'hard' });
await sleep(300);

async function step1() { await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' }); }
async function readGF() {
    const t = await callTool('mesen_read_memory', { address: '0x' + GF.toString(16), length: 2, memoryType: 'NesMemory' });
    const b = t.trim().split(/\s+/).map(h => parseInt(h, 16));
    return b[0] | (b[1] << 8);
}
async function readU8(a) {
    const t = await callTool('mesen_read_memory', { address: '0x' + a.toString(16), length: 1, memoryType: 'NesMemory' });
    return parseInt(t.trim(), 16);
}
async function pad(buttons) { await callTool('mesen_input_override', { action: 'set', port: 0, buttons }); }
// step one PPU frame and return the game_frames delta
async function tick() {
    const a = await readGF();
    await step1();
    const b = await readGF();
    return b - a;
}
async function window(label, n) {
    const deltas = [];
    for (let i = 0; i < n; i++) deltas.push(await tick());
    const bad = deltas.filter(d => d !== 1).length;
    check(`${label}: ${n} PPU frames, every game_frames delta == 1`, bad === 0,
        `deltas=${deltas.join('')}${bad ? `  (${bad} frames != 1)` : ''}`);
    return deltas;
}
async function bootToTitle(max = 900) {
    for (let i = 0; i < max; i++) {
        const up = await readU8(S('up_active'));
        const gf = await readGF();
        if (gf >= 1 && up === 0) return;
        await step1();
    }
    throw new Error('boot did not finish');
}

/* ---- 1. attract: from the first frame after boot, N frames ---- */
await bootToTitle();
await window('attract (after boot upload)', N);

/* ---- 2. play idle ---- */
await pad('Start'); await step1(); await step1(); await pad('');
// The scene switch (blank + NMI flood of CHR/map, HUD re-sweep, OAM clear)
// is a transition: the first frames after START and the very frame the
// flood finishes are reported separately, then the steady window starts.
let upFrames = 0;
const transDeltas = [];
for (let i = 0; i < 400; i++) {
    transDeltas.push(await tick());
    upFrames++;
    if (upFrames > 5 && (await readU8(S('up_active'))) === 0 && (await readU8(S('up_done'))) === 0
        && (await readU8(OS + 6)) === 0) break;
}
for (let i = 0; i < 3; i++) transDeltas.push(await tick());
console.log('      (scene-switch transition deltas: ' + transDeltas.join('') + ' - reported, not gated)');
const idleDeltas = await window('play idle', N);

/* ---- 3. fire held (ammo / reload / shots; hits if targets are hit) ---- */
await pad('A');
const fireDeltas = await window('play fire held', N);
const score = [];
for (let i = 0; i < 6; i++) score.push(await readU8(OS + i));
/* ---- 4. fire + move (player-row scroll, more objects) ---- */
await pad('A,Left');
const moveDeltas = await window('play fire+left', Math.min(N, 150));
await pad('A,Right');
const move2Deltas = await window('play fire+right', Math.min(N, 150));
await pad('');

const out = {
    rom: ROM, frames_per_window: N,
    attract: 'see console',
    results: results.map(r => ({ name: r.name, ok: r.ok, detail: r.detail })),
    summary: {
        attract_ok: results[0].ok, play_idle_ok: results[1].ok,
        play_fire_ok: results[2].ok, play_move_ok: results[3].ok && results[4].ok,
        score_after_fire: score,
    },
};
fs.mkdirSync('tests/data', { recursive: true });
/* retry/rename fallback: a mapped-open results file must not fail the run */
writeJsonFileRobust('tests/data/nes_pacing.json', out);
const failed = results.filter(r => !r.ok);
console.log(failed.length ? `PACING FAIL (${failed.length})` : 'PACING PASS');
process.exit(failed.length ? 1 : 0);
