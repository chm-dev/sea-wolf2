/*
 * nes_gameplay.mjs - Stage 4 gameplay test (MesenCE-MCP).
 *
 * Drives the ported game through its user-visible flow with real input and
 * checks the ported state (mirror of the Atari $3000/$04C0 blocks, read via
 * the .noi symbols) against the behaviour the validated Atari models define
 * (docs/atari_models.md): START enters play, left/right move + clamp, fire
 * cadence / 4-shot magazine / reload lock, targets spawn, hits score BCD,
 * the game timer runs and round-end returns to attract.
 *
 * Requires Mesen up on http://localhost:9100/mcp (flags in
 * info/MESEN_MCP_NOTES.md).  Run:  node tests/nes_gameplay.mjs
 * Writes shots/stage4/*.png and tests/data/nes_gameplay.json.
 */
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { init, callTool, readBytes, writeBytes, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';
import { writeJsonFileRobust } from './robust_json.mjs';

const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const NOI = path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi');
const SYM = symbolsFromNoi(NOI);
const S = n => requireSymbol(SYM, n);
const ST = S('sw_st');
const OS = S('sw_os');

const results = [];
function check(name, ok, detail) {
    results.push({ name, ok, detail });
    console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`);
}

async function step(n) {
    for (let i = 0; i < n; i++) await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
}
async function stepBatched(n) {
    while (n > 0) { const k = Math.min(n, 8); await callTool('mesen_step', { cpuType: 'Nes', count: k, stepType: 'PpuFrame' }); n -= k; }
}
const rd = async a => (await readBytes(a, 1))[0];
const rd2 = async a => { const b = await readBytes(a, 2); return b[0] | (b[1] << 8); };
async function pad(btns) { await callTool('mesen_input_override', { action: 'set', port: 0, buttons: btns }); }

await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await sleep(1200);
await callTool('mesen_playback', { action: 'pause' });
await step(4);

/* Stage 5: boot streams the title scene through the NMI uploader across
 * vblanks (blocking inside platform_boot); scene switches flood-fill too. */
async function waitBoot(max = 240) {
    for (let i = 0; i < max; i++) {
        if ((await rd2(S('game_frames'))) > 0) return;
        await step(1);
    }
}
async function waitUpload(max = 420) {
    let seen = false;
    for (let i = 0; i < max; i++) {
        const a = (await rd(S('up_active')));
        if (a) seen = true;
        else if (seen) return;
        await step(1);
    }
}
await waitBoot();

/* ---- 1. boot: attract mode, frame loop running ---- */
const gf0 = await rd2(S('game_frames'));
await stepBatched(30);
const gf1 = await rd2(S('game_frames'));
check('frame loop advances', gf1 > gf0, `${gf0} -> ${gf1}`);
check('boot = attract mode ($04C6=1)', (await rd(OS + 6)) === 1);
check('boot timer $3087 = $99', (await rd(ST + 0x87)) === 0x99);

/* ---- 2. START enters play ---- */
await pad('Start'); await step(2); await pad('');
await step(4);
check('START -> play mode ($04C6=0)', (await rd(OS + 6)) === 0);
check('play init: px0=$60 px1=$A0', (await rd(ST + 0x8d)) === 0x60 && (await rd(ST + 0x8e)) === 0xa0);
check('play init: scores cleared', (await readBytes(OS, 6)).every(b => b === 0));

/* ---- 3. console-key toggles: SELECT last-player, OPTION level ---- */
await pad('Select'); await step(2); await pad('');
await step(2);
const sel1 = await rd(OS + 7);
await pad('Select'); await step(2); await pad('');
await step(2);
const sel2 = await rd(OS + 7);
check('SELECT toggles $04C7', sel1 === 1 && sel2 === 0, `${sel1} -> ${sel2}`);
await pad('B'); await step(2); await pad('');
await step(2);
const lvl1 = await rd(OS + 14);
await pad('B'); await step(2); await pad('');
await step(2);
const lvl2 = await rd(OS + 14);
check('OPTION (B) toggles $04CE', lvl1 === 1 && lvl2 === 0, `${lvl1} -> ${lvl2}`);

/* ---- 4. player movement + clamps ---- */
await pad('Right'); await stepBatched(40); await pad('');
await step(2);
const pxR = await rd(ST + 0x8d);
check('RIGHT moves px0 ~1/frame', pxR >= 0x60 + 36 && pxR <= 0x60 + 44, `px0=$${pxR.toString(16)}`);
await pad('Right'); await stepBatched(300); await pad('');
await step(2);
check('right clamp $C8', (await rd(ST + 0x8d)) === 0xc8, `px0=$${(await rd(ST + 0x8d)).toString(16)}`);
await pad('Left'); await stepBatched(300); await pad('');
await step(2);
check('left clamp $37', (await rd(ST + 0x8d)) === 0x37, `px0=$${(await rd(ST + 0x8d)).toString(16)}`);

/* ---- 5. fire: cadence, magazine, reload lock ---- */
let fires = 0, sawReload = 0, sawCooldown = 0, prevLife = [0, 0, 0, 0];
await pad('A');
for (let k = 0; k < 40; k++) {
    await stepBatched(10);
    const life = [];
    for (let s = 0; s < 4; s++) life.push(await rd(ST + 0x23 + s));
    for (let s = 0; s < 4; s++) if (life[s] > 0 && prevLife[s] === 0) fires++;
    prevLife = life;
    const rel = await rd(ST + 0x3f);
    const cd = await rd(ST + 0x43);
    if (rel) sawReload++;
    if (cd) sawCooldown++;
}
await pad('');
check('fire: shots launched (rising edges)', fires >= 8, `${fires} rising edges in 400 frames`);
check('fire: reload lock appears ($303F)', sawReload > 0, `${sawReload} samples`);
check('fire: cooldown appears ($3043)', sawCooldown > 0, `${sawCooldown} samples`);

/* ---- 6. targets spawn; hits score (BCD) ---- */
let sawTarget = false;
for (let k = 0; k < 30; k++) {
    await stepBatched(10);
    const occ = await readBytes(ST + 0x45, 3);
    if (occ.some(o => o)) sawTarget = true;
    if (k === 15) { await pad('A'); }
}
await pad('');
check('targets spawn ($3045-$3047)', sawTarget);
const score = await readBytes(OS, 6);
const scoreVal = score[2] | (score[3] << 8) | (score[4] << 16) | (score[5] << 24);
check('hits score BCD bytes ($04C0-$04C5 nonzero)', score.some(b => b !== 0),
    score.map(b => b.toString(16).padStart(2, '0')).join(''));

/* ---- 7. timer ticks; forced expiry -> round end -> attract ---- */
const div0 = await rd(ST + 0x88);
await stepBatched(70);
const div1 = await rd(ST + 0x88);
check('timer divider advances ($3088)', div1 !== div0, `$${div0.toString(16)} -> $${div1.toString(16)}`);
await writeBytes(ST + 0x87, [0x01]);
await writeBytes(ST + 0x88, [0x3b]);
await step(1);   /* divider wraps -> timer hits $00 -> round-end runs here */
check('expiry: $3087 reaches $00', (await rd(ST + 0x87)) === 0x00);
const modeAfter = await rd(OS + 6);
check('expiry without qualification -> attract ($04C6=1)', modeAfter === 1, `mode=${modeAfter}`);
/* The round-end frame re-arms the attract timeout to $8F00.  The mode is now
 * attract and its loop keeps counting it down: depending on where the
 * PpuFrame step lands relative to the NMI, one (or a few) attract frames may
 * already have decremented it by the time the test reads it (observed
 * $8F00 and $8EFF - a 1-frame difference, not a state bug), so accept the
 * re-armed value or its first few countdown ticks. */
const tout = ((await rd(OS + 13)) << 8) | (await rd(OS + 12));
check('timeout re-armed $8F00 (+countdown)', tout <= 0x8f00 && tout >= 0x8ef8,
    `tout=$${tout.toString(16)}`);
const best = await readBytes(OS + 8, 3);
const cur = [score[4], score[2], score[0]];   /* best = lo,mid,hi of P0 */
check('best score copied (X=1 pass)', best[0] === cur[0] && best[1] === cur[1] && best[2] === cur[2],
    `best=${best.map(b => b.toString(16))} p0=${cur.map(b => b.toString(16))}`);

/* ---- 8. screenshots: play + attract ---- */
await pad('Start'); await step(2); await pad('');
await waitUpload();
await stepBatched(10);
await pad('A'); await stepBatched(20);
fs.mkdirSync('shots/stage4', { recursive: true });
await callTool('mesen_take_screenshot', { outputFile: path.resolve('shots/stage4/play_fire.png') });
await pad('');
await stepBatched(5);

/* ---- 9. golden-backed check (not self-derived) ----
 * The checks above compare the port against the documented Atari models.
 * This one replays the REAL Atari input timeline (tests/data/atari_trace_play_idle.json)
 * frame-for-frame through the shared input-override harness and requires the
 * RNG-independent state bytes (game bucket: initflag, wave counters,
 * player-row counters, reload/ammo/cooldown, timer/div/elapsed, px, boats,
 * OS mode/$04CB/timeout/level) to equal the reconstructed Atari state.
 * requires: the trace file, the replay harness, and the same Mesen. */
{
    const golden = path.resolve('tests/data/atari_trace_play_idle.json');
    if (!fs.existsSync(golden)) {
        check('golden replay play_idle 120 frames (RNG-independent state == Atari)', false,
            'tests/data/atari_trace_play_idle.json missing');
    } else {
        const r = spawnSync(process.execPath,
            ['tests/nes_replay.mjs', 'play_idle', '--max-frames', '120',
             '--json', path.resolve('tests/data')],
            { env: process.env, encoding: 'utf8', timeout: 240000 });
        const lines = ((r.stdout || '') + (r.stderr || '')).trim().split(/\r?\n/);
        check('golden replay play_idle 120 frames (RNG-independent state == Atari)',
            r.status === 0, lines[lines.length - 1]);
    }
}

fs.mkdirSync('tests/data', { recursive: true });
/* The results file can be mapped open by an external process on this host
 * (writeFileSync -> UNKNOWN "user-mapped section open"); writeJsonFileRobust
 * retries, then swaps a temp file in, and only WARNs if even that fails, so a
 * results-file lock can no longer throw away a completed test run. */
writeJsonFileRobust(path.resolve('tests/data/nes_gameplay.json'),
    { rom: ROM, check_count: results.length,
      results: results.map(r => ({ name: r.name, ok: r.ok, detail: r.detail })) });

const failed = results.filter(r => !r.ok);
console.log(failed.length ? `GAMEPLAY FAIL (${failed.length})` : 'GAMEPLAY PASS');
process.exit(failed.length ? 1 : 0);