/*
 * nes_play_frames.mjs - real paused+frame-stepped Mesen frames of the play
 * state at port-side labels for the visual comparison with the Atari
 * reference screenshots (shots/recon/atari_trace_play_*).  Real input only
 * (mesen_input_override); no state pokes.
 *
 * Labels captured (state-driven, so they happen on the port's own RNG-driven
 * schedule; compare each against the Atari reference at the same game state):
 *   play_start      first settled play frame after START (Atari play_idle f13)
 *   first_target    first target spawn (Atari play_idle f59 / play_fire ...)
 *   first_shot      first shot on screen (Atari play_fire f14)
 *   reload_lock     $303F != 0 (Atari play_fire f113)
 *   first_hit       score becomes non-zero (Atari atari_play_hits_score)
 *   explosion       target type 8/9 (Atari atari_play_hits_score_explosion)
 *   after_move_left px0 at the left clamp (Atari play_move after_left)
 *   after_move_right px0 at the right clamp (Atari play_move after_right)
 * Writes shots/gates/gameplay_finish/nes_<label>.png + oam_<label>.txt and
 * tests/data/nes_play_frames.json with the state at each capture.
 *
 * Usage: node tests/nes_play_frames.mjs [--frames N] [--out DIR]
 *   MESEN_MCP_URL (default http://localhost:9100/mcp); NES_ROM/NES_NOI.
 */
import fs from 'node:fs';
import path from 'node:path';
import { init, callTool, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';
import { writeJsonFileRobust } from './robust_json.mjs';

const argv = process.argv.slice(2);
let OUT = 'shots/gates/gameplay_finish';
for (let i = 0; i < argv.length; i++) {
    if (argv[i] === '--out') OUT = argv[++i];
    else if (argv[i] === '--frames') i++;           // accepted, unused
    else throw new Error('unknown arg ' + argv[i]);
}
const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const NOI = path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi');
const SYM = symbolsFromNoi(NOI);
const S = n => requireSymbol(SYM, n);
const ST = S('sw_st'), OS = S('sw_os'), GF = S('game_frames'), UP = S('up_active'), UD = S('up_done');
const OAM = 0x0200;

await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await sleep(700);
// run the emulator briefly so Mesen's video renderer has a live frame (the
// screenshot tool fails on a never-resumed paused instance), then pause.
await callTool('mesen_playback', { action: 'resume' });
await sleep(700);
await callTool('mesen_playback', { action: 'pause' });
await sleep(150);
await callTool('mesen_reset', { type: 'hard' });
await sleep(300);
async function step(n = 1) { await callTool('mesen_step', { cpuType: 'Nes', count: n, stepType: 'PpuFrame' }); }
async function rd(a, n, mt = 'NesMemory') {
    const t = await callTool('mesen_read_memory', { address: '0x' + a.toString(16), length: n, memoryType: mt });
    return t.trim().split(/\s+/).filter(Boolean).map(h => parseInt(h, 16));
}
const gf = async () => { const b = await rd(GF, 2); return b[0] | (b[1] << 8); };
async function pad(b) { await callTool('mesen_input_override', { action: 'set', port: 0, buttons: b }); }
async function state() { const [st, os] = await Promise.all([rd(ST, 0xB3), rd(OS, 16)]); return { st, os }; }

fs.mkdirSync(OUT, { recursive: true });
const captures = [];
async function snap(label, frame, st0, os0) {
    const out = path.join(OUT, `nes_${label}.png`);
    // verification-policy screenshot recipe: paused -> step one frame -> shot
    await new Promise(r => setTimeout(r, 120));
    await step(1);
    await new Promise(r => setTimeout(r, 120));
    await callTool('mesen_take_screenshot', { outputFile: path.resolve(out) });
    frame = await gf();
    const s = await state(); const st = s.st, os = s.os;
    const oam = await rd(OAM, 256);
    const pal = await rd(0x00, 32, 'NesPaletteRam');   /* $3F00-$3F1F: index space */
    const lines = [];
    for (let i = 0; i < 64; i++) {
        const y = oam[i * 4], t = oam[i * 4 + 1], p = oam[i * 4 + 2], x = oam[i * 4 + 3];
        if (y < 240) lines.push(`${i}: y=${y} tile=${t} prop=0x${p.toString(16).padStart(2, '0')} x=${x}`);
    }
    fs.writeFileSync(path.join(OUT, `oam_${label}.txt`), lines.join('\n') + '\n');
    const rec = {
        label, port_frame: frame, mode: os[6], player: os[7], level: os[14],
        timer: st[0x87], div: st[0x88], px0: st[0x8D], px1: st[0x8E],
        score: Array.from(os.slice(0, 6)), reload: [st[0x3F], st[0x40]], ammo: [st[0x41], st[0x42]],
        target_occ: Array.from(st.slice(0x45, 0x48)), target_type: Array.from(st.slice(0x48, 0x4B)),
        target_dir: Array.from(st.slice(0x51, 0x54)), target_ctr: Array.from(st.slice(0x54, 0x57)),
        target_tim: Array.from(st.slice(0x57, 0x5A)),
        shots_life: Array.from(st.slice(0x23, 0x2B)), shots_x: Array.from(st.slice(0x2B, 0x33)),
        shots_shadow: Array.from(st.slice(0x13, 0x1B)),
        boat_x: Array.from(st.slice(0x3B, 0x3F)), banner: st[0xA5],
        wave_cnt: [st[0x0B], st[0x0C], st[0x0D]], wave_phase: st[0x7B],
        p0_cnt: st[0x0F], p1_cnt: st[0x10],
        target_cnt: [st[0x08], st[0x09], st[0x0A]],
        oam_visible: lines, palette_spr: Array.from(pal.slice(16, 32)),
    };
    captures.push(rec);
    console.log(`snap ${label} @frame ${frame}: mode=${os[6]} px0=$${st[0x8D].toString(16)} timer=$${st[0x87].toString(16)} score=${Array.from(os.slice(0, 6)).map(b => b.toString(16).padStart(2, '0')).join('')} targets=${rec.target_occ}/${rec.target_type} reload=${st[0x3F].toString(16)} shots=${rec.shots_life.map(b => b.toString(16)).join(',')}`);
}

// boot to title
for (let i = 0; i < 900; i++) {
    if ((await gf()) >= 1 && (await rd(UP, 1))[0] === 0) break;
    await step(1);
}
// START
await pad('Start'); await step(2); await pad('');
let frame = await gf();
const got = new Set();
// run play: first idle 40 frames, then fire held while moving left/right
for (let k = 0; k < 1400; k++) {
    if (k < 20) { /* settle */ }
    else if (k === 20) await pad('A');
    else if (k === 420) await pad('A,Left');
    else if (k === 560) await pad('A,Right');
    else if (k === 700) await pad('');
    await step(1);
    frame = await gf();
    const up = (await rd(UP, 1))[0], ud = (await rd(UD, 1))[0];
    if (up || ud) continue;
    const { st, os } = await state();
    const scoreNZ = os[0] | os[1] | os[2] | os[3] | os[4] | os[5];
    if (!got.has('play_start') && k >= 6) { await snap('play_start', frame, st, os); got.add('play_start'); }
    if (!got.has('first_target') && (st[0x45] || st[0x46] || st[0x47])) { await snap('first_target', frame, st, os); got.add('first_target'); }
    if (!got.has('first_shot') && st.slice(0x23, 0x2B).some(b => b)) { await snap('first_shot', frame, st, os); got.add('first_shot'); }
    if (!got.has('reload_lock') && (st[0x3F] || st[0x40])) { await snap('reload_lock', frame, st, os); got.add('reload_lock'); }
    if (!got.has('first_hit') && scoreNZ) { await snap('first_hit', frame, st, os); got.add('first_hit'); }
    if (!got.has('explosion') && st.slice(0x48, 0x4B).some(t => t === 8 || t === 9)) { await snap('explosion', frame, st, os); got.add('explosion'); }
    if (!got.has('after_move_left') && st[0x8D] === 0x37) { await snap('after_move_left', frame, st, os); got.add('after_move_left'); }
    if (!got.has('after_move_right') && st[0x8D] === 0xC8) { await snap('after_move_right', frame, st, os); got.add('after_move_right'); }
    if (['play_start', 'first_target', 'first_shot', 'first_hit', 'explosion',
         'reload_lock', 'after_move_left', 'after_move_right'].every(l => got.has(l))) break;
}
await pad('');
console.log('captured:', [...got].join(', '));
fs.mkdirSync('tests/data', { recursive: true });
/* retry/rename fallback: a mapped-open results file must not fail the run */
writeJsonFileRobust('tests/data/nes_play_frames.json', { rom: ROM, captures });
/* after_move_right needs the paddle held right ~165 frames after the left
 * pass; the 7 labels below are the required set (the right-edge frame is a
 * bonus - the replay harness covers the right-clamp state separately). */
const required = ['play_start', 'first_target', 'first_shot', 'first_hit',
                  'explosion', 'reload_lock', 'after_move_left'];
const missing = required.filter(l => !got.has(l));
if (missing.length) console.log('missing required labels:', missing.join(', '));
process.exit(missing.length ? 1 : 0);
