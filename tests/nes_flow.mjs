/*
 * nes_flow.mjs - Stage 5 flow test (MesenCE-MCP).
 *
 * Verifies the ported game flow against the Atari rules (docs/STAGE5_FLOW.md,
 * flow model docs/atari_models.md 4d):
 *   1. boot = attract mode, title scene on screen;
 *   2. SELECT / OPTION edges drive $04C7 (last player) / $04CE (level);
 *   3. START enters play mode and the play scene;
 *   4. the runtime text engine mirrors state: score rows (both players),
 *      timer, ammo/RELOAD, labels, bonus message row.  FINAL layout
 *      (32-column re-layout, 2026-12-16; nes_hud.c hud_row/hud_col):
 *      NT row 20 = bonus message + threshold, NT row 25 = labels,
 *      NT row 26 = values.  The rank word / high-score row is title-only
 *      (baked in the title map) and is no longer shown in play, so it is
 *      not checked here (nes_smoke/nes_display cover the title nametable);
 *   5. mode back to attract returns the title scene;
 *   6. START during play re-inits (round counter cleared).
 * State is poked through CPU RAM (mesen_write_memory) where the original
 * would have gotten there through play; the engine/draw path is real.
 *
 * Requires Mesen on http://localhost:9100/mcp.  Run:  node tests/nes_flow.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import { init, callTool, readBytes, writeBytes, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';
import { writeJsonFileRobust } from './robust_json.mjs';

const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const SYM = symbolsFromNoi(path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi'));
const S = n => requireSymbol(SYM, n);
const OS = S('sw_os'), ST = S('sw_st');

/* HUD cells are addressed by NT row directly (nes_hud.c hud_row/hud_col):
 * row 20 = bonus message (cols 0..22), row 25 = labels, row 26 = values. */
function cArray(file, name) {
    const src = fs.readFileSync(file, 'utf8');
    const m = src.match(new RegExp(`const (?:unsigned )?char ${name}\\[[^\\]]*\\] = \\{([\\s\\S]*?)\\};`));
    if (!m) throw new Error(`${name} not found in ${file}`);
    return m[1].match(/-?\d+/g).map(Number);
}
/* HUD glyph tiles sit at the tail of the play scene's pattern table; the
 * base is generated (GD_PLAY_GT_BASE), not a constant. */
const GT_BASE = Number(fs.readFileSync('src/nes/gfx_display_play.h', 'utf8')
    .match(/#define GD_PLAY_GT_BASE (\d+)/)[1]);
const TITLE_GT_BASE = Number(fs.readFileSync('src/nes/gfx_display_title.h', 'utf8')
    .match(/#define GD_TITLE_GT_BASE (\d+)/)[1]);
const tmap = cArray('src/nes/gfx_text.c', 'gd_text_map');
const want = code => GT_BASE + tmap[code];
const wantTitle = code => TITLE_GT_BASE + tmap[code];

const results = [];
function check(name, ok, detail) {
    results.push({ name, ok, detail });
    console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`);
}

async function step(n) {
    for (let i = 0; i < n; i++)
        await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
}
const rd = async (a, n = 1) => (await readBytes(a, n));
const u8 = async a => (await readBytes(a, 1))[0];
async function poke(a, ...vals) { await writeBytes(a, vals); }

await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await sleep(1000);
await callTool('mesen_playback', { action: 'pause' });
await step(170);                                   /* boot + title stream settle */

/* 1. attract on boot */
check('boot = attract mode ($04C6=1)', (await u8(OS + 6)) === 1);
check('boot = title scene', (await u8(S('disp_scene'))) === 0);
const bootPlayer = await u8(OS + 7);
const bootRow25 = await readBytes(25 * 32, 32, 'NesNametableRam');
const bootRow26 = await readBytes(26 * 32, 32, 'NesNametableRam');

/* 2. SELECT / OPTION edges in attract */
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Select' });
await step(3);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(3);
const sel1 = await u8(OS + 7);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Select' });
await step(3);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(3);
const sel2 = await u8(OS + 7);
check('SELECT toggles last-player index $04C7', sel1 !== sel2, `${sel1} -> ${sel2}`);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'B' });
await step(3);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(3);
check('OPTION toggles level $04CE', (await u8(OS + 0x0E)) === 1, `level=${await u8(OS + 0x0E)}`);

/* 3. START enters play + play scene */
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await step(3);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(170);
check('START enters play mode ($04C6=0)', (await u8(OS + 6)) === 0);
check('play scene loaded', (await u8(S('disp_scene'))) === 1);

/* 4. engine mirrors state: the pokes below drive the real engine path and
 * the nametable readback verifies what the HUD/NMI uploader wrote (see
 * docs/STAGE5_FIX_NOTES.md).  FINAL HUD layout (nes_hud.c hud_row/hud_col,
 * 32-column re-layout):
 *   NT row 20 cols 4..22 = "NEXT BONUS TIME AT " (the trailing blank is a
 *     cell too), cols 23..28 = the six threshold digits (hi $30AF first,
 *     then $30AE, then the trailing 00 byte -> "009500" style);
 *   NT row 25 = labels: P0 [SCORE] 0..6, [TIME] 13..18, P1 [SCORE] 25..31;
 *   NT row 26 = values: P0 score 0..7, P0 pips/RELOAD 8..13, timer 15..16,
 *     P1 pips/RELOAD 18..23, P1 score 24..31.
 * The incremental HUD sweep queues 12 cells/frame and the NMI drains 6
 * tiles/vblank, so 40 frames is ample for the ~50 changed cells. */
await poke(OS + 0, 0x12, 0x00, 0x34, 0x00, 0x56, 0x00);   /* p0 12/34/56 */
await poke(OS + 1, 0x65); await poke(OS + 3, 0x43); await poke(OS + 5, 0x21); /* p1 65/43/21 */
await poke(OS + 8, 0x01, 0x00, 0x00);                     /* best = 000001 */
await poke(ST + 0x87, 0x75);                              /* timer 75 */
await poke(ST + 0x41, 2);                                 /* p0 ammo 2 */
await poke(ST + 0x42, 0);                                 /* p1 ammo 0 */
await poke(ST + 0x3F, 1);                                 /* p0 RELOAD */
await poke(S('gs_msg'), 1);                              /* message latch */
await poke(ST + 0xAE, 0x25); await poke(ST + 0xAF, 0x34);
await step(40);

const rowOf = async r => (await readBytes(r * 32, 32, 'NesNametableRam'));
const cells = (row, from, to) => row.slice(from, to + 1);
const eq = (got, want) => got.length === want.length && got.every((v, i) => v === want[i]);
function checkCells(name, got, want) {
    check(name, eq(got, want),
        eq(got, want) ? `${got.length} cells @row`
            : `got ${got.map(b => '0x' + b.toString(16))} want ${want.map(b => '0x' + b.toString(16))}`);
}
const INV = 0x80;                          /* inverse blank (block) */
const digits6 = (b0, b1, b2) => {
    const out = [];
    for (const v of [b0, b1, b2]) out.push(want(0x90 + ((v >> 4) & 0x0f)), want(0x90 + (v & 0x0f)));
    return out;
};
const scoreCells = (b0, b1, b2) => [want(INV), ...digits6(b0, b1, b2), want(INV)];
const RELOAD = [0x32, 0x25, 0x2C, 0x2F, 0x21, 0x24].map(want);
const pips6 = (reload, ammo) => reload ? RELOAD
    : [0, 1, 2, 3].map(c => want(c < (ammo > 4 ? 4 : ammo) ? 0x01 : 0x00)).concat([want(0), want(0)]);
const SCORE_LBL = [INV, 0xB3, 0xA3, 0xAF, 0xB2, 0xA5, INV].map(want);
const TIME_LBL = [INV, 0xB4, 0xA9, 0xAD, 0xA5, INV].map(want);
const MSG = [0x2E, 0x25, 0x38, 0x34, 0x00, 0x22, 0x2F, 0x2E, 0x35, 0x33, 0x00,
             0x34, 0x29, 0x2D, 0x25, 0x00, 0x21, 0x34, 0x00].map(want);

/* 1b. title HUD at boot ($04C7=0): P1 score row blank, label still shown */
check('boot = single player ($04C7=0)', bootPlayer === 0, `$04C7=${bootPlayer}`);
checkCells('HUD title row25: p1 [SCORE] label', cells(bootRow25, 25, 31),
    [INV, 0xB3, 0xA3, 0xAF, 0xB2, 0xA5, INV].map(wantTitle));
checkCells('HUD title row26: p1 score row blank ($04C7=0)', cells(bootRow26, 24, 31),
    new Array(8).fill(0).map(wantTitle));

/* row 26 (values) */
const r26 = await rowOf(26);
const osLive = await readBytes(OS, 6);
const player = await u8(OS + 7);
checkCells('HUD row26: p0 score + inverse pads (live state)', cells(r26, 0, 7),
    scoreCells(osLive[0], osLive[2], osLive[4]));
/* $0FA6-$0FCB draws score rows only for X = $04C7..0: with $04C7=0 the
 * whole P1 score row (pads + digits) is blank. */
checkCells(`HUD row26: p1 score row ($04C7=${player})`, cells(r26, 24, 31),
    player ? scoreCells(osLive[1], osLive[3], osLive[5])
           : new Array(8).fill(0).map(want));

/* timer is LIVE: the round countdown ticks during the settle window, so
 * accept the digits of the value read now or of one tick earlier */
const tv = (await readBytes(ST + 0x87, 1))[0];
const texp = v => [want(0x90 + ((v >> 4) & 0x0f)), want(0x90 + (v & 0x0f))];
const tgot = cells(r26, 15, 16);
check('HUD row26: round timer (live)', eq(tgot, texp(tv)) || eq(tgot, texp((tv - 1) & 0xff)),
    `got ${tgot.map(b => '0x' + b.toString(16))} timer=0x${tv.toString(16)}`);
/* pips/RELOAD: the game clears the reload flag and refills ammo as it
 * processes the state, so compute the expected cells from the live flags
 * read immediately after the nametable (letters when reload, else pips) */
const rlA = (await readBytes(ST + 0x3F, 1))[0];
const rlB = (await readBytes(ST + 0x40, 1))[0];
const amA = (await readBytes(ST + 0x41, 1))[0];
const amB = (await readBytes(ST + 0x42, 1))[0];
checkCells('HUD row26: p0 pips / RELOAD (live)', cells(r26, 8, 13), pips6(rlA, amA));
checkCells('HUD row26: p1 pips / RELOAD (live)', cells(r26, 18, 23), pips6(rlB, amB));

/* SELECT toggles the live player in play too: P1 digits appear at $04C7=1
 * and disappear again at $04C7=0 (real input path, no memory pokes). */
async function toggleSelect() {
    await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Select' });
    await step(3);
    await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
    await step(12);
}
await toggleSelect();
const playerOn = await u8(OS + 7);
checkCells(`HUD row26: p1 score row after SELECT ($04C7=${playerOn})`, cells(await rowOf(26), 24, 31),
    playerOn ? scoreCells(osLive[1], osLive[3], osLive[5])
             : new Array(8).fill(0).map(want));
await toggleSelect();
const playerOff = await u8(OS + 7);
checkCells(`HUD row26: p1 score row after SELECT ($04C7=${playerOff})`, cells(await rowOf(26), 24, 31),
    playerOff ? scoreCells(osLive[1], osLive[3], osLive[5])
              : new Array(8).fill(0).map(want));

/* row 25 (labels) */
const r25 = await rowOf(25);
checkCells('HUD row25: p0 [SCORE] label', cells(r25, 0, 6), SCORE_LBL);
checkCells('HUD row25: [TIME] label', cells(r25, 13, 18), TIME_LBL);
checkCells('HUD row25: p1 [SCORE] label', cells(r25, 25, 31), SCORE_LBL);

/* row 20 (Atari 19 -> NES row 20, 32-col centred): bonus message text +
 * six threshold digits (live ST $30AE/$30AF plus the trailing 00 byte) */
const r20 = await rowOf(20);
checkCells('HUD row20: NEXT BONUS TIME AT', cells(r20, 4, 22), MSG);
const thrLo = await readBytes(ST + 0xAE, 2);           /* [AE, AF] */
const thrNib = [thrLo[1] >> 4, thrLo[1] & 15, thrLo[0] >> 4, thrLo[0] & 15, 0, 0];
checkCells('HUD row20: six threshold digits (live state)', cells(r20, 23, 28),
    thrNib.map(n => want(0x10 + (n > 9 ? 9 : n))));

/* type-7 SUPER SUB banner: its 16px art covers NT rows 19-20 cols 9..23,
 * i.e. the middle of the message row.  After it hides, the HUD must repaint
 * the message (playtest bug: hiding restored the plain play tile and the
 * middle of the message stayed erased). */
await poke(ST + 0xA5, 0x20);                            /* ST_BANNER */
await step(70);
const r20c = await rowOf(20);
checkCells('HUD row20: message restored after SUPER SUB banner',
    cells(r20c, 4, 22), MSG);
checkCells('HUD row20: threshold restored after SUPER SUB banner',
    cells(r20c, 23, 28),
    thrNib.map(n => want(0x10 + (n > 9 ? 9 : n))));

/* message latch: gs_msg=0 blanks the whole message row (25 cells) */
await poke(S('gs_msg'), 0);
await step(30);
const r20b = await rowOf(20);
checkCells('HUD row20: message latch cleared -> blanks', cells(r20b, 4, 28),
    new Array(25).fill(0).map(want));

/* 5. back to attract -> title scene */
await poke(OS + 6, 1);
await step(170);
check('mode=1 returns title scene', (await u8(S('disp_scene'))) === 0);

/* 6. START re-init clears the round counter */
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await step(3);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(4);
await poke(ST + 0xA6, 5);                              /* rounds=5 */
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await step(3);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(4);
check('START re-init clears rounds $30A6', (await u8(ST + 0xA6)) === 0);

fs.mkdirSync('tests/data', { recursive: true });
/* retry/rename fallback: a mapped-open results file must not fail the run */
writeJsonFileRobust('tests/data/nes_flow.json', { rom: ROM, results });
const failed = results.filter(r => !r.ok);
console.log(failed.length ? `FLOW FAIL (${failed.length})` : 'FLOW PASS');
process.exit(failed.length ? 1 : 0);