/*
 * nes_replay.mjs - independent real-input replay of the Atari golden traces
 * on the NES port (MesenCE-MCP, paused + frame-stepped).
 *
 * For each scenario it reconstructs the Atari trace state ($3000-$30B2 "blk"
 * and $04C0-$04CF "os") frame by frame, drives the port with the SAME input
 * timeline through mesen_input_override, and compares the port's mirrored
 * Atari state (sw_st / sw_os, read from the .noi symbols) against the golden
 * state at the aligned frame.
 *
 * One Atari frame = one simulated game frame of the port.  The harness
 * advances the port until game_frames increments by one (so it is independent
 * of the NES main-loop rate: after the 2026-12-16 performance fix play mode
 * runs at 60 Hz = one PPU frame per game frame; attract may still be slower
 * until the title OAM cost is cut).
 *
 * Alignment (documented in docs/STAGE4_GAMEPLAY.md):
 *  - attract scenarios: the port's attract timeout $04CC/$04CD is aligned to
 *    the trace's frame-0 value (its countdown is 1/game frame from $8F00).
 *  - play scenarios: the Atari START press frame S churns three INIT frames
 *    (S..S+2, held START re-runs INIT), clean at S+3, first simulated frame
 *    at S+4.  The port's single START-edge frame (gs_init_game, no
 *    simulation) is aligned to S+3; every later port game frame aligns to
 *    the next Atari frame.  Atari churn frames of a later START press are
 *    skipped the same way.
 *  - $14 phase: the Atari $14 is a free-running OS counter.  Its phase in a
 *    trace is derived from the boat-drift frames ($303B increments when
 *    $14 & $FF == 0): c = -drift_frame (mod 256), $14(f) = f + c.  The port's
 *    frame counter (game_frames == frame14) is idled until it has the same
 *    phase at the START frame, so the cadence-driven bytes ($307A/$307B,
 *    wave-row counters, SFX parity, drift) are frame-aligned too.  Title
 *    scenarios align the timeout only (phase-driven bytes are then reported
 *    as "phase", not as gameplay mismatches).
 *  - console keys: the Atari's SELECT/OPTION toggle lands 2 frames after the
 *    press edge (release-wait loop); the port applies the edge immediately.
 *    The harness feeds the port the console edge at the Atari frame where
 *    the effect is observed (SELECT/OPTION +2), so the post-effect states are
 *    compared frame-for-frame.  START is handled by the play alignment.
 *  - incomplete timelines: play_fire holds fire from frame 13 to the end,
 *    round_idle_expiry is idle after frame 13, start_during_play holds fire
 *    from frame 13 with a second START at frames 188..191 (from the trace
 *    descriptions; those inputs are not in meta.input_timeline).
 *
 * Byte buckets (per-frame state comparison):
 *  - game    RNG-independent gameplay state that must match frame-for-frame.
 *  - rng     RNG/collision-dependent state (reported separately).
 *  - phase   boot-phase dependent state (only where the alignment is not
 *            fixed; reported separately).
 *  - scratch Atari display/DLI scratch bytes the port does not mirror.
 *
 * Usage:
 *   node tests/nes_replay.mjs [scenario ...] [--max-frames N] [--json DIR]
 *   MESEN_MCP_URL=http://localhost:9402/mcp (default http://localhost:9100/mcp)
 *   NES_ROM / NES_NOI override the ROM (default roms/seawolf2.*).
 */
import fs from 'node:fs';
import path from 'node:path';
import { init, callTool, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';
import { writeJsonRobust } from './robust_json.mjs';

const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const NOI = path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi');
const ST_LEN = 0xB3, OS_LEN = 0x10;

/* ------------------------------------------------------------------ args */
const argv = process.argv.slice(2);
const opt = { maxFrames: 0, json: 'tests/data' };
const scenarios = [];
for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === '--max-frames') opt.maxFrames = parseInt(argv[++i], 10);
    else if (a === '--json') opt.json = argv[++i];
    else if (a.startsWith('--')) throw new Error('unknown option ' + a);
    else scenarios.push(a);
}
const DEFAULT_SCENARIOS = ['title_option', 'title_select', 'play_idle', 'play_move', 'play_fire', 'p2_fire', 'round_idle_expiry'];
if (!scenarios.length) scenarios.push(...DEFAULT_SCENARIOS);

/* --------------------------------------------------------- byte buckets */
const BUCKET = { game: [], rng: [], phase: [], scratch: new Array(ST_LEN).fill(true) };
function mark(b, from, to) { for (let i = from; i <= to; i++) { BUCKET.scratch[i] = false; BUCKET[b][i] = true; } }
// game (RNG-independent gameplay state)
mark('game', 0x00, 0x00);            // $3000 init flag
mark('game', 0x0B, 0x0D);            // wave-row HSCROL counters (presentation cadence)
mark('game', 0x0F, 0x10);            // player-row HSCROL counters
mark('game', 0x3F, 0x44);            // reload lock / ammo / cooldown
mark('game', 0x7A, 0x7B);            // presentation toggle / phase
mark('game', 0x84, 0x84);            // shot SFX counter (fire input + $14 parity)
mark('game', 0x87, 0x89);            // timer / divider / elapsed seconds
mark('game', 0x8D, 0x8E);            // player X
mark('game', 0x3B, 0x3E);            // surface-boat drift (moved to phase for title)
// rng / collision dependent
mark('rng', 0x08, 0x0A);             // target-row HSCROL counters
mark('rng', 0x13, 0x1A);             // shot-life shadow
mark('rng', 0x23, 0x32);             // shot life / shot X
mark('rng', 0x45, 0x59);             // target slots
mark('rng', 0x5A, 0x79);             // explosion records
mark('rng', 0x85, 0x85);             // boom SFX counter
mark('rng', 0x95, 0x9C);             // collision latch
mark('rng', 0xA5, 0xA5);             // type-7 banner timer
mark('rng', 0xA6, 0xA6);             // rounds-expired counter (bonus branch)
mark('rng', 0xA8, 0xA9);             // qualification flags (set at round end)
mark('rng', 0xAE, 0xAF);             // bonus threshold (bonus branch)
// phase (title music step)
mark('phase', 0xB2, 0xB2);

const OS_BUCKET = new Array(OS_LEN).fill('scratch');
for (const [name, from, to] of [
    ['rng', 0, 5],      // scores
    ['game', 6, 7],     // mode, last-player
    ['rng', 8, 10],     // best score
    ['game', 11, 11],   // $04CB constant $0F
    ['game', 12, 13],   // attract timeout
    ['game', 14, 14],   // level
    ['game', 15, 15],   // $04CF constant 0
]) for (let i = from; i <= to; i++) OS_BUCKET[i] = name;

/* ------------------------------------------------------------ trace io */
function reconstruct(name) {
    const p = path.resolve('tests/data/atari_trace_' + name + '.json');
    const d = JSON.parse(fs.readFileSync(p, 'utf8'));
    const regions = Object.keys(d.frames[0].full);
    const cur = {};
    for (const r of regions) cur[r] = Uint8Array.from(d.frames[0].full[r]);
    const frames = [];
    for (let i = 0; i < d.frames.length; i++) {
        if (i > 0) {
            for (const [r, diff] of Object.entries(d.frames[i])) {
                if (r === 'i') continue;
                for (const [off, v] of Object.entries(diff)) cur[r][parseInt(off, 10)] = v;
            }
        }
        frames.push({ blk: cur.blk.slice(), os: cur.os.slice() });
    }
    return { d, frames };
}

/* -------------------------------------------------------------- inputs */
function buttonsOf(st) {
    const b = [];
    if (st.fire) b.push('A');
    if (st.joy === 'left') b.push('Left');
    if (st.joy === 'right') b.push('Right');
    return b;
}
function expandInput(name, d, nFrames) {
    const per = [];
    for (const seg of d.meta.input_timeline || []) {
        for (let k = 0; k < seg.frames; k++) {
            const consol = (seg.consol && seg.consol !== 'none') ? seg.consol : '';
            const joy1 = seg.joy1 || { joy: 'centre', fire: false };
            per.push({
                b0: buttonsOf({ joy: seg.joy, fire: seg.fire }).concat(
                    consol === 'start' ? ['Start'] : consol === 'select' ? ['Select'] : consol === 'option' ? ['B'] : []),
                b1: buttonsOf(joy1),
            });
        }
    }
    // scenario-specific tails (input not recorded in meta.input_timeline)
    if (name === 'play_fire') {
        while (per.length < nFrames) per.push({ b0: ['A'], b1: [] });
    } else if (name === 'round_idle_expiry') {
        while (per.length < nFrames) per.push({ b0: [], b1: [] });
    } else if (name === 'start_during_play') {
        for (let i = 13; i < nFrames; i++) {
            const b0 = ['A'];
            if (i >= 188 && i <= 191) b0.unshift('Start');
            if (i < per.length) per[i] = { b0, b1: [] }; else per.push({ b0, b1: [] });
        }
    }
    while (per.length < nFrames) per.push({ b0: [], b1: [] });
    return per.slice(0, nFrames);
}

// Console keys: shift SELECT/OPTION edges to the Atari frame where the effect
// is observed (press+2).  START is handled by the play alignment.
function shiftConsole(per, key, delay) {
    if (!delay) return;
    let i = 0;
    while (i < per.length) {
        if (per[i].b0.includes(key) && (i === 0 || !per[i - 1].b0.includes(key))) {
            let j = i; while (j < per.length && per[j].b0.includes(key)) j++;
            for (let k = i; k < j; k++) per[k].b0 = per[k].b0.filter(b => b !== key);
            for (let k = i + delay; k < j + delay && k < per.length; k++) if (!per[k].b0.includes(key)) per[k].b0.push(key);
            i = j;
        } else i++;
    }
}

function analyseTrace(name, d, frames) {
    const info = { driftFrames: [], starts: [] };  // starts: [{S, A0}]
    for (let i = 1; i < frames.length; i++) {
        const a = frames[i - 1].blk[0x3B], b = frames[i].blk[0x3B];
        if (b === ((a + 1) & 0xFF)) info.driftFrames.push(i);
    }
    const per = [];
    for (const seg of d.meta.input_timeline || []) for (let k = 0; k < seg.frames; k++) per.push(seg.consol);
    const pressFrames = [];
    for (let i = 0; i < per.length; i++) if (per[i] === 'start' && (i === 0 || per[i - 1] !== 'start')) pressFrames.push(i);
    if (name === 'start_during_play') pressFrames.push(188);   // second START (tail input)
    for (const S of pressFrames) {
        // the clean INIT frame A0 is the frame just before the first counted
        // play frame after this START press (div 1 with the fresh timer $99)
        let A0 = S + 3;
        for (let j = S; j < Math.min(S + 10, frames.length - 1); j++) {
            if (frames[j].blk[0x88] === 0 && frames[j + 1].blk[0x88] === 1
                && frames[j + 1].blk[0x87] === 0x99) { A0 = j; break; }
        }
        info.starts.push({ S, A0 });
    }
    return info;
}

/* ------------------------------------------------------------ emulator */
const SYM = symbolsFromNoi(NOI);
const S = n => requireSymbol(SYM, n);
const ST = S('sw_st'), OS = S('sw_os'), GF = S('game_frames');
const READ_BASE = Math.min(GF, ST, OS);
const READ_END = Math.max(GF + 2, ST + ST_LEN, OS + OS_LEN);
const READ_LEN = READ_END - READ_BASE;
const GF_OFF = GF - READ_BASE, ST_OFF = ST - READ_BASE, OS_OFF = OS - READ_BASE;
const sleepMs = ms => new Promise(r => setTimeout(r, ms));

async function step(n = 1) {
    while (n > 0) {
        const k = Math.min(n, 60);
        await callTool('mesen_step', { cpuType: 'Nes', count: k, stepType: 'PpuFrame' });
        n -= k;
    }
}
async function readCombined() {
    const b = await callTool('mesen_read_memory', {
        address: '0x' + READ_BASE.toString(16), length: READ_LEN, memoryType: 'NesMemory',
    });
    const all = b.trim().split(/\s+/).filter(Boolean).map(h => parseInt(h, 16));
    return {
        gf: all[GF_OFF] | (all[GF_OFF + 1] << 8),
        blk: Uint8Array.from(all.slice(ST_OFF, ST_OFF + ST_LEN)),
        os: Uint8Array.from(all.slice(OS_OFF, OS_OFF + OS_LEN)),
    };
}
let pad0 = '', pad1 = '';
async function setPads(b0, b1) {
    const s0 = b0.join(','), s1 = b1.join(',');
    if (s0 !== pad0) { await callTool('mesen_input_override', { action: 'set', port: 0, buttons: s0 }); pad0 = s0; }
    if (s1 !== pad1) { await callTool('mesen_input_override', { action: 'set', port: 1, buttons: s1 }); pad1 = s1; }
}
/* Frame boundary.  The game's main loop does its per-frame work right after
 * the vblank NMI (game_frame + platform_frame ~150 scanlines in the worst
 * steady state) and then spins in GBDK's vsync wait until the next NMI.  At
 * scanline 200 the frame's work is therefore complete and the next pad sample
 * is still ahead, so every read/pad set is done at that fixed PPU position
 * (Mesen's PpuFrame step returns to the same scanline of the next frame).
 * Reading at an arbitrary scanline can land inside game_frame (partially
 * updated state) - observed as an occasional one-frame "input lag". */
async function positionAtScanline(target) {
    const t = JSON.parse(await callTool('mesen_get_state', { component: 'ppu', cpuType: 'Nes' }));
    let sc = t.scanline;
    for (let i = 0; i < 300 && sc !== target; i++) {
        await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuScanline' });
        sc = (sc + 1) % 262;
    }
    if (sc !== target) throw new Error('could not position at scanline ' + target);
}
async function stepScan(n) { await callTool('mesen_step', { cpuType: 'Nes', count: n, stepType: 'PpuScanline' }); }
// advance one displayed frame (with the given pads applied); returns the
// settled state and the game_frames advance (1, or 2 when the main loop
// catches up a frame it skipped in the scene-upload NMI burst - the caller
// handles the 2 by skipping one intermediate Atari frame)
async function advanceOne(b0, b1, prevGf) {
    await setPads(b0, b1);
    let st;
    for (let tries = 0; tries < 3; tries++) {
        await step(1);
        st = await readCombined();
        if (st.gf > prevGf) { st.advance = st.gf - prevGf; return st; }
    }
    throw new Error(`advanceOne: game_frames did not advance (${prevGf} -> ${st.gf})`);
}

async function bootToAttract() {
    await callTool('mesen_playback', { action: 'pause' });
    await callTool('mesen_reset', { type: 'hard' });
    await sleepMs(300);
    pad0 = ''; pad1 = '';
    await setPads([], []);
    let st = await readCombined();
    let steps = 0;
    for (; steps < 900; steps++) {
        if (st.gf >= 1) {
            const up = await callTool('mesen_read_memory', { address: '0x' + S('up_active').toString(16), length: 1, memoryType: 'NesMemory' });
            if (parseInt(up.trim(), 16) === 0) break;
        }
        await step(1);
        st = await readCombined();
    }
    if (steps >= 900) throw new Error('boot did not finish in 900 frames');
    await positionAtScanline(200);
    st = await readCombined();
    return { steps, st };
}

function stateDiff(port, atari, opts) {
    const out = { game: [], rng: [], phase: [], scratch: [] };
    const push = (bucket, field, pv, av) => out[bucket].push({ field, port: pv, atari: av });
    for (let i = 0; i < ST_LEN; i++) {
        if (port.blk[i] === atari.blk[i]) continue;
        let b = BUCKET.scratch[i] ? 'scratch' : (BUCKET.rng[i] ? 'rng' : BUCKET.phase[i] ? 'phase' : 'game');
        if (!opts.rngShots && ((i >= 0x13 && i <= 0x1A) || (i >= 0x23 && i <= 0x32))) b = 'game';
        if (opts.rngShots && ((i >= 0x13 && i <= 0x1A) || (i >= 0x23 && i <= 0x32))) b = 'rng';
        if (opts.titlePhase) {
            if (i >= 0x3B && i <= 0x3E) b = 'phase';
            if (i >= 0x0B && i <= 0x0D) b = 'phase';
            if (i === 0x0F || i === 0x10) b = 'phase';
            if (i === 0x7A || i === 0x7B || i === 0x84) b = 'phase';
        }
        if (opts.phaseLag) {
            if (i >= 0x0B && i <= 0x0D) b = 'phase';
            if (i === 0x7A || i === 0x7B || i === 0x84) b = 'phase';
            if (i >= 0x3B && i <= 0x3E) b = 'phase';
        }
        push(b, 'st[$' + (0x3000 + i).toString(16) + ']', port.blk[i], atari.blk[i]);
    }
    for (let i = 0; i < OS_LEN; i++) {
        if (port.os[i] === atari.os[i]) continue;
        push(OS_BUCKET[i], 'os[$' + (0x04C0 + i).toString(16) + ']', port.os[i], atari.os[i]);
    }
    return out;
}

async function runScenario(name) {
    const { d, frames } = reconstruct(name);
    let nFrames = frames.length;
    if (opt.maxFrames && nFrames > opt.maxFrames) nFrames = opt.maxFrames;
    const per = expandInput(name, d, nFrames);
    const info = analyseTrace(name, d, frames);
    const isTitle = name.startsWith('title_') || name === 'attract_timeout';
    const rngShots = ['play_fire', 'p2_fire', 'bonus_two_player_highscore', 'start_during_play'].includes(name) || name.startsWith('bonus');
    if (name === 'title_select') shiftConsole(per, 'Select', 2);
    if (name === 'title_option') shiftConsole(per, 'B', 2);
    if (name === 'p2_fire' || name === 'bonus_two_player_highscore') shiftConsole(per, 'Select', 2);

    const boot = await bootToAttract();
    let st = boot.st;
    let startA = 0, c = null;
    let firstStart = 0;              // first START press frame (play scenarios)
    let phaseLag = isTitle;          // cadence bytes reported as "phase"
    const churn = new Set();         // Atari churn frames skipped (START presses)
    const startInputAt = new Map();  // port START-edge frame -> input frame to use
    if (isTitle) {
        // target the state BEFORE trace frame 0: its timeout is frame-0 + 1
        const t0 = ((frames[0].os[12] | (frames[0].os[13] << 8)) + 1) & 0xFFFF;
        const tp = st.os[12] | (st.os[13] << 8);
        const delta = (tp - t0) & 0xFFFF;
        if (delta > 6000) throw new Error(`${name}: timeout port $${tp.toString(16)} vs trace $${t0.toString(16)} - past the alignment window (${delta} frames)`);
        let g = st.gf;
        for (let k = 0; k < delta; k++) { st = await advanceOne([], [], g); g = st.gf; }
        const t1 = st.os[12] | (st.os[13] << 8);
        if (t1 !== t0) throw new Error(`${name}: timeout alignment failed port $${t1.toString(16)} != trace $${t0.toString(16)}`);
        startA = 0;
    } else {
        const d0 = info.driftFrames.length ? info.driftFrames[0] : null;
        if (d0 === null) throw new Error(name + ': no drift frame to anchor $14');
        c = (256 - (d0 % 256)) % 256;
        firstStart = info.starts[0].S;
        startA = info.starts[0].A0;
        // The port runs Atari frames 0..S-1 one-to-one, then ONE START-edge
        // frame takes the place of Atari frames S..A0 (the churn frames).
        // frame14 at the port frame aligned to Atari A0 must be A0 + c:
        //   gf_before_frame0 + S + 1 = A0 + c  ->  gf_before_frame0 = A0-S-1+c
        const wantBefore = ((startA - firstStart - 1) + c) & 0xFF;
        let waitN = (wantBefore - (st.gf & 0xFF)) & 0xFF;
        let g = st.gf;
        for (let k = 0; k < waitN; k++) {
            const before = g;
            st = await advanceOne([], [], g);
            g = st.gf;
            if (g - before !== 1) throw new Error(`${name}: attract loop advanced ${g - before} game frames in one PPU frame during $14 alignment`);
        }
        if ((st.gf & 0xFF) !== wantBefore) throw new Error(`${name}: $14 phase alignment failed (game_frames=${st.gf}, want ${wantBefore})`);
        // churn windows for every START; later STARTs make the port's $14 lag
        // behind the Atari by (A0-S-1) frames, so cadence bytes become phase
        for (const { S, A0 } of info.starts) {
            for (let k = S; k < A0; k++) churn.add(k);
            startInputAt.set(A0, S);
            if (A0 !== startA) phaseLag = true;
        }
    }

    const mism = { game: 0, rng: 0, phase: 0, scratch: 0 };
    const framesWith = { game: 0, rng: 0, phase: 0, scratch: 0 };
    const firstDiv = {};
    const divTable = [];
    const maxRows = parseInt(process.env.REPLAY_MAX_ROWS ?? '40', 10);
    let rows = 0, compared = 0, skipped = 0, catchupSkipped = 0;
    let g = st.gf;
    let i = 0;
    while (i < nFrames) {
        if (!isTitle && i < firstStart) {
            // pre-START timeline frames (SELECT/OPTION console edges): drive
            // the port, do not compare (attract phase is not aligned)
            st = await advanceOne(per[i].b0, per[i].b1, g);
            g = st.gf;
            i++;
            continue;
        }
        if (churn.has(i)) { skipped++; i++; continue; }
        let inp = per[i];
        if (!isTitle && startInputAt.has(i)) {
            // port START-edge frame: feed the press frame's input (START held)
            inp = per[startInputAt.get(i)];
        }
        st = await advanceOne(inp.b0, inp.b1, g);
        g = st.gf;
        if (st.advance === 2) {
            // The main loop caught up a frame it skipped during the scene-
            // upload NMI burst: two game frames ran in this PPU frame with
            // the same pads.  Compare the settled (second) state with the
            // NEXT Atari frame and skip the intermediate one.
            if (i + 1 >= nFrames) break;
            if (JSON.stringify(per[i + 1]) !== JSON.stringify(per[i])) throw new Error(`frame ${i}: catch-up across an input change`);
            catchupSkipped++;
            i++;
        } else if (st.advance !== 1) {
            throw new Error(`frame ${i}: unexpected game_frames advance ${st.advance}`);
        }
        const diff = stateDiff(st, frames[i], { rngShots, titlePhase: isTitle, phaseLag });
        compared++;
        for (const bucket of ['game', 'rng', 'phase', 'scratch']) {
            if (!diff[bucket].length) continue;
            framesWith[bucket]++;
            mism[bucket] += diff[bucket].length;
            if (!firstDiv[bucket]) firstDiv[bucket] = [];
            if (firstDiv[bucket].length < 10) {
                for (const m of diff[bucket]) {
                    if (firstDiv[bucket].length >= 10) break;
                    firstDiv[bucket].push({ frame: i, field: m.field, port: '0x' + m.port.toString(16), atari: '0x' + m.atari.toString(16) });
                }
            }
            if (bucket === 'game' && rows < maxRows) {
                rows++;
                divTable.push({ frame: i, field: diff[bucket][0].field, port: '0x' + diff[bucket][0].port.toString(16), atari: '0x' + diff[bucket][0].atari.toString(16), fields: diff[bucket].length });
            }
        }
        i++;
    }
    await setPads([], []);

    const summary = {
        scenario: name, rom: ROM, frames_compared: compared, atari_frames: frames.length,
        start_frame: startA, drift_anchor_c: c, skipped_churn_frames: skipped, catchup_skipped_frames: catchupSkipped, boot_steps: boot.steps,
        mismatches: mism, frames_with_mismatch: framesWith,
        first_divergence: firstDiv, game_rows: divTable,
    };
    console.log(`\n== ${name}: compared ${compared}/${frames.length} Atari frames (start ${startA}${c !== null ? ', $14 anchor c=' + c : ''}, boot ${boot.steps} PPU steps, skipped ${skipped} churn frames, ${catchupSkipped} scene-upload catch-up frames)`);
    console.log(`   mismatching bytes: game=${mism.game} (${framesWith.game} frames)  rng=${mism.rng} (${framesWith.rng})  phase=${mism.phase} (${framesWith.phase})  scratch=${mism.scratch} (${framesWith.scratch})`);
    if (firstDiv.game) console.log('   FIRST GAME DIVERGENCES: ' + JSON.stringify(firstDiv.game.slice(0, 10)));
    if (firstDiv.rng) console.log('   first rng divergences: ' + JSON.stringify(firstDiv.rng.slice(0, 5)));
    if (firstDiv.phase) console.log('   first phase divergences: ' + JSON.stringify(firstDiv.phase.slice(0, 5)));
    if (firstDiv.scratch) console.log('   first scratch divergences: ' + JSON.stringify(firstDiv.scratch.slice(0, 5)));
    if (divTable.length) {
        console.log('   first game rows:');
        for (const r of divTable.slice(0, 12)) console.log(`     f${r.frame} ${r.field}: port ${r.port} vs atari ${r.atari} (${r.fields} fields)`);
    }
    const jsonDir = path.resolve(opt.json);
    fs.mkdirSync(jsonDir, { recursive: true });
    /* retry/rename fallback: a mapped-open results file must not fail the run */
    writeJsonRobust(path.join(jsonDir, 'nes_replay_' + name + '.json'),
        JSON.stringify(summary, null, 1) + '\n');
    return summary;
}

await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await sleepMs(700);
let failed = 0;
for (const name of scenarios) {
    try {
        const s = await runScenario(name);
        if (s.mismatches.game > 0) failed++;
    } catch (e) {
        console.log(`\n== ${name}: ERROR ${e.message}`);
        failed++;
    }
}
console.log(`\nNES REPLAY ${failed ? 'FAIL' : 'PASS'}: ${scenarios.length - failed}/${scenarios.length} scenarios with 0 RNG-independent (game) mismatches`);
process.exit(failed ? 1 : 0);
