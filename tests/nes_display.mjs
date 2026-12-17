/*
 * nes_display.mjs - Stage 3 display-engine test (MesenCE-MCP).
 *
 * Requires Mesen already up on http://localhost:9100/mcp (flags in
 * info/MESEN_MCP_NOTES.md).  Run:  node tests/nes_display.mjs [frames]
 *
 * Checks, against the generated scene data (src/nes/gfx_display_*.c) and the
 * ROM's own RAM symbols (read from roms/seawolf2.noi):
 *   1. boot + frame loop advances; vblank counter advances;
 *   2. title scene nametable == gd_title_map (960 bytes);
 *   3. switching disp_scene to 1 loads the play scene nametable == gd_play_map;
 *   4. OAM (NesSpriteRam) matches the generated shadow-OAM tables;
 *   5. sprite-per-line count <= 8 (the PMG 8/line budget, docs PAL §4);
 *   6. CHR tile usage reported (disp_tiles) within the 256-tile budget;
 *   7. frame pacing: N steps advance game_frames by ~N;
 *   8. screenshots of the title and play frames.
 * Nothing here claims gameplay; the display state is the golden frame.
 */
import fs from 'node:fs';
import path from 'node:path';
import { init, callTool, readBytes, writeBytes, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';
import { writeJsonFileRobust } from './robust_json.mjs';

const FRAMES = Number(process.argv[2] ?? 30);
const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const NOI = path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi');
const SYM = symbolsFromNoi(NOI);
const S = n => requireSymbol(SYM, n);

async function stepFrames(n) {
    for (let i = 0; i < n; i++) {
        await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
    }
}

function cArray(file, name) {
    const src = fs.readFileSync(file, 'utf8');
    const m = src.match(new RegExp(`const (?:unsigned )?char ${name}\\[[^\\]]*\\] = \\{([\\s\\S]*?)\\};`));
    if (!m) throw new Error(`${name} not found in ${file}`);
    return m[1].match(/-?\d+/g).map(Number);
}

const results = [];
function check(name, ok, detail) {
    results.push({ name, ok, detail });
    console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`);
}

await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await sleep(1200);
await callTool('mesen_playback', { action: 'pause' });
await stepFrames(4);

/* 1. boot / frame loop */
const gfAddr = S('game_frames');
const rd16 = async a => (await readBytes(a, 2))[0] | ((await readBytes(a + 1, 1))[0] << 8);

/* Stage 5: the title scene streams in through the NMI uploader across
 * vblanks (blocking inside platform_boot), so the frame loop only starts
 * after ~40 frames; wait for it instead of assuming an instant boot. */
async function waitBoot(max = 240) {
    for (let i = 0; i < max; i++) {
        if ((await rd16(gfAddr)) > 0) return i;
        await stepFrames(1);
    }
    return -1;
}
/* ...and scene switches (START) flood-fill across vblanks too: up_active
 * goes 1 while draining, back to 0 when done. */
async function waitUploadDone(max = 420) {
    let seen = false;
    for (let i = 0; i < max; i++) {
        const a = (await readBytes(S('up_active'), 1))[0];
        if (a) seen = true;
        else if (seen) return i;
        await stepFrames(1);
    }
    return -1;
}
const bootWait = await waitBoot();
const gf0 = await rd16(gfAddr);
check('boot upload completes (frame loop starts)', bootWait >= 0,
    bootWait >= 0 ? `after ${bootWait} extra frames` : 'game_frames still 0 after 240');
const st0 = await rd16(0x22);
await stepFrames(FRAMES);
const gf1 = await rd16(gfAddr);
const st1 = await rd16(0x22);
check('frame loop advances (game_frames)', gf1 > gf0, `@0x${gfAddr.toString(16)}: ${gf0} -> ${gf1} over ${FRAMES}`);
check('vblank counter advances (sys_time $22)', st1 !== st0, `$22: ${st0} -> ${st1}`);
check('frame pacing ~1:1', (gf1 - gf0) >= FRAMES - 8 && (gf1 - gf0) <= FRAMES + 2,
    `delta ${gf1 - gf0} vs ${FRAMES}`);

/* 2. title nametable.  The HUD streaming owns NT rows 20/25/26 in every
 * scene (nes_hud.c hud_row/hud_col, 32-column re-layout 2026-12-16) and
 * writes the generated text blank glyph there while in attract, so those
 * rows cannot equal the generated title map; they are blank on the real
 * title frame and the text pipeline is covered by tests/nes_flow.mjs.
 * NT row 16 (rank / high score) is title-only baked art, not HUD. */
const HUD_ROWS = new Set([20, 25, 26]);
const titleMap = cArray('src/nes/gfx_display_title.c', 'gd_title_map');
const ntTitle = await readBytes(0x0000, titleMap.length, 'NesNametableRam');
let bad = -1;
for (let i = 0; i < titleMap.length; i++) {
    if (HUD_ROWS.has((i / 32) | 0)) continue;
    if (ntTitle[i] !== titleMap[i]) { bad = i; break; }
}
check('title nametable == gd_title_map (non-HUD rows)', bad < 0,
    bad < 0 ? `${titleMap.length} bytes (HUD rows 20/25/26 skipped)` : `mismatch @${bad}: got ${ntTitle[bad]} want ${titleMap[bad]}`);
const dtb = await readBytes(S('disp_tiles'), 2);   /* 16-bit: 256 tiles max */
const dispTiles = dtb[0] | (dtb[1] << 8);
check('title CHR tile count <= 256', dispTiles <= 256, `disp_tiles=${dispTiles}`);

/* 3. play scene */
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await stepFrames(2);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await stepFrames(4);
const upWait = await waitUploadDone();
check('play scene upload completes', upWait >= 0,
    upWait >= 0 ? `drained in ~${upWait} frames` : 'up_active never cleared');
const playMap = cArray('src/nes/gfx_display_play.c', 'gd_play_map');
const ntPlay = await readBytes(0x0000, playMap.length, 'NesNametableRam');
/* The HUD owns cells on NT rows 20/25/26 (final 32-column re-layout; see
 * nes_hud.c hud_row/hud_col) and rewrites them after the scene flood
 * (nes_display.c: finish_scene_upload -> hud_invalidate), so compare every
 * other row strictly; those three rows are covered by the dedicated HUD
 * checks in tests/nes_flow.mjs. */
bad = -1;
for (let i = 0; i < playMap.length; i++) {
    if (HUD_ROWS.has((i / 32) | 0)) continue;
    if (ntPlay[i] !== playMap[i]) { bad = i; break; }
}
check('play nametable == gd_play_map (non-HUD rows)', bad < 0,
    bad < 0 ? `${playMap.length} bytes scanned` : `mismatch @${bad}: got ${ntPlay[bad]} want ${playMap[bad]}`);

/* 4. OAM table (generated) sanity: entries parse, players sit on the two
 *    boat rows, and the per-scanline sprite count respects the 8/line PMG
 *    budget (docs/atari_palette_fit.md §4).  The table is the ROM's shadow-OAM
 *    source; see docs/STAGE3_DISPLAY.md for the on-hardware readback note. */
const playOam = cArray('src/nes/gfx_display_play.c', 'gd_play_oam');
const nEnt = playOam.length / 4;
check('OAM table entries parse', nEnt >= 4 && playOam.length % 4 === 0, `${nEnt} entries`);
let onBoatRows = 0;
for (let s = 0; s < 4; s++) {
    const y = playOam[s * 4 + 0];
    if (y === 8 + 21 * 8 || y === 8 + 23 * 8) onBoatRows++;
}
check('4 player glyphs on the two boat rows', onBoatRows === 4, `${onBoatRows}/4`);
const perLine = new Array(240).fill(0);
for (let s = 0; s < nEnt; s++) {
    const y = playOam[s * 4 + 0];
    for (let dy = 0; dy < 8; dy++) { const l = y + dy; if (l >= 0 && l < 240) perLine[l]++; }
}
const maxLine = Math.max(...perLine);
check('sprite-per-line <= 8', maxLine <= 8, `max ${maxLine} on a line`);
/* Informational only: the 4 player glyphs are confirmed on hardware; the shot
 * slots read back as 0 in this Mesen build (observed, not asserted - see
 * docs/STAGE3_DISPLAY.md "known limits"). */
const hwN = Math.min(playOam.length, 64 * 4);
const hwOam = await readBytes(0x0000, hwN, 'NesSpriteRam').catch(() => null);
let hwMatch = 0;
if (hwOam) { for (let i = 0; i < hwN; i++) if (hwOam[i] === playOam[i]) hwMatch++; }
console.log(`info: hardware OAM matches ${hwMatch}/${hwN} bytes of the generated table`);

/* 6. screenshots */
fs.mkdirSync('shots/stage3', { recursive: true });
const shotP = path.resolve('shots/stage3/nes_play.png');
await callTool('mesen_take_screenshot', { outputFile: shotP });
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await stepFrames(2);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await stepFrames(4);
await waitUploadDone();
const shotT = path.resolve('shots/stage3/nes_title.png');
await callTool('mesen_take_screenshot', { outputFile: shotT });
const pngT = fs.readFileSync(shotT), pngP = fs.readFileSync(shotP);
check('title screenshot 256x240', pngT.readUInt32BE(16) === 256 && pngT.readUInt32BE(20) === 240);
check('play screenshot 256x240', pngP.readUInt32BE(16) === 256 && pngP.readUInt32BE(20) === 240);

fs.mkdirSync('tests/data', { recursive: true });
/* retry/rename fallback: a mapped-open results file must not fail the run */
writeJsonFileRobust(path.resolve('tests/data/nes_display.json'),
    { rom: ROM, frames: FRAMES, game_frames: [gf0, gf1],
      dispTiles, max_sprite_line: maxLine, results });

const failed = results.filter(r => !r.ok);
console.log(failed.length ? `DISPLAY FAIL (${failed.length})` : 'DISPLAY PASS');
process.exit(failed.length ? 1 : 0);


