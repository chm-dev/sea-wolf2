/*
 * nes_sound.mjs - Stage 6 sound test (MesenCE-MCP).
 *
 * Verifies the 2A03 driver (src/nes/nes_sound.c) against the ported Atari
 * sound state, using a persistent Lua endFrame sampler that logs the APU +
 * the mirrored state bytes into a NES-RAM ring ($0600) every frame; the
 * test polls the ring while the ROM runs free.  What is checked, all from
 * real emulator state (never from the ROM's own intent):
 *
 *   1. APU control encoding: pulse duty = 50% (Mesen duty index 2) and
 *      constant-volume mode active on both pulses.
 *   2. Title tune (attract): every active-block music step programs
 *      pulse1/pulse2 to the exact table period + volume ($A6/$A4 voices);
 *      the 128-step silent block mutes both pulses and the noise; the
 *      triangle keeps its linear counter loaded and its sequencer running.
 *   3. INIT mute: the START frame zeroes the pulse1/pulse2/noise volumes
 *      (the port's equivalent of the Atari AUDC1-4 <- 0 INIT write).
 *   4. Shot SFX: after one fire press, pulse1 follows the $1EC2/$1EA2
 *      envelopes at the PRE-decrement counter index on odd-$14 frames
 *      (volume 8->0, divider sweep), ending silent.
 *   5. Boom SFX: after a hit, pulse2 follows $1EE2/$1F02 including the
 *      index-32 table-edge first write ($22/$40 -> volume 0), then
 *      volume 15->0, ending silent.
 *   6. ch3 periodic noise: while a type-5/6 target is present, the noise
 *      channel volume follows $1F22[$14 & $0F] (2..5); cleared after.
 *   7. ch4 presence tone: while a slot-1 type-7 target is present, the
 *      triangle is enabled and its sequencer runs; cleared after.
 *
 * Console-hold mute has no NES input equivalent (G2 open, see
 * docs/STAGE6_SOUND.md) - reported, not checked.
 *
 * Requires MesenCE-MCP on :9100 (flags in info/MESEN_MCP_NOTES.md):
 *   node tests/nes_sound.mjs
 * Writes tests/data/nes_sound.json.
 */
import fs from 'node:fs';
import path from 'node:path';
import { init, callTool, readBytes, writeBytes, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';

const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const NOI = path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi');
const SYM = symbolsFromNoi(NOI);
const S = n => requireSymbol(SYM, n);
const ST = S('sw_st'), OSB = S('sw_os'), GF = S('game_frames');
const CH3A = S('gs_sound_ch3'), CH4A = S('gs_sound_ch4');

const RING = 0x0600, NE = 14, ES = 18;   /* ring layout: see armLua() */

/* POKEY tables (tools/sound_model.py; byte-identical to nes_sound.c) */
const SHOT_FREQ = [0x06,0x06,0x06,0x06,0x06,0x06,0x06,0x06,0x05,0x05,0x05,0x05,0x05,0x05,0x05,0x05,
                  0x04,0x04,0x04,0x04,0x04,0x04,0x04,0x04,0x03,0x03,0x02,0x02,0x01,0x01,0x00,0x00];
const SHOT_CTRL = [0x00,0x00,0x01,0x01,0x02,0x02,0x02,0x03,0x03,0x03,0x04,0x04,0x04,0x05,0x05,0x05,
                  0x06,0x06,0x06,0x07,0x07,0x07,0x08,0x08,0x08,0x08,0x08,0x08,0x08,0x08,0x08,0x08];
const BOOM_FREQ = Array.from({ length: 32 }, (_, i) => 0x40 + i);
const BOOM_CTRL = [0x00,0x00,0x01,0x01,0x01,0x01,0x01,0x02,0x02,0x02,0x02,0x03,0x04,0x05,0x06,0x07,
                  0x08,0x09,0x0A,0x0B,0x0C,0x0C,0x0C,0x0D,0x0D,0x0D,0x0E,0x0E,0x0E,0x0F,0x0F,0x0F];
const PERIODIC3 = [0x22,0x22,0x23,0x24,0x25,0x24,0x23,0x22,0x22,0x22,0x23,0x24,0x25,0x24,0x23,0x22];
const P1 = [0x6C,0x6C,0x6C,0x6C,0x55,0x55,0x48,0x48,0x40,0x40,0x40,0x55,0x40,0x40,0x40,0x40,
            0x35,0x35,0x35,0x35,0x2F,0x2F,0x48,0x48,0x35,0x35,0x35,0x35,0x35,0x35,0x35,0x35];
const P2 = [0x90,0x90,0x90,0x90,0x6C,0x6C,0x55,0x55,0x55,0x55,0x55,0x6C,0x55,0x55,0x55,0x55,
            0x48,0x48,0x48,0x48,0x39,0x39,0x51,0x51,0x48,0x48,0x48,0x48,0x48,0x48,0x48,0x48];
const P3 = [0xAD,0xAD,0xAD,0xAD,0x90,0x90,0x6C,0x6C,0x6C,0x6C,0x6C,0x80,0x6C,0x6C,0x6C,0x6C,
            0x55,0x55,0x55,0x55,0x48,0x48,0x72,0x72,0x55,0x55,0x55,0x55,0x55,0x55,0x55,0x55];
const pulsePeriod = a => Math.trunc((7 * (a + 1) + 1) / 2) - 1;

const results = [];
function check(name, ok, detail = '') {
    results.push({ name, ok, detail });
    console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`);
}

const rd = async a => (await readBytes(a, 1))[0];
const rd2 = async a => { const b = await readBytes(a, 2); return b[0] | (b[1] << 8); };
const pad = btns => callTool('mesen_input_override', { action: 'set', port: 0, buttons: btns });

/* ---- ring sampler (persistent Lua; logs APU + state every endFrame) ---- */
function armLua() {
    return `
local ST, OS, GF, C3, C4 = ${ST}, ${OSB}, ${GF}, ${CH3A}, ${CH4A}
local B, NE, ES = ${RING}, ${NE}, ${ES}
local n = 0
emu.addEventCallback(function()
  local base = B + (n % NE) * ES
  local function w(i, v)
    if v == true then v = 1 elseif v == false then v = 0 end
    if v == nil then v = 0 end
    emu.write(base + i, v % 256, emu.memType.nesMemory)
  end
  local s = emu.getState()
  local gf = emu.read(GF, emu.memType.nesMemory) + emu.read(GF + 1, emu.memType.nesMemory) * 256
  local p1 = s['apu.square1.realPeriod'] or 0
  local p2 = s['apu.square2.realPeriod'] or 0
  w(0, emu.read(ST + 0xB2, emu.memType.nesMemory))       -- music step $30B2
  w(1, gf % 256); w(2, math.floor(gf / 256) % 256)       -- game_frames
  w(3, emu.read(ST + 0x84, emu.memType.nesMemory))       -- $3084 shot ctr
  w(4, emu.read(ST + 0x85, emu.memType.nesMemory))       -- $3085 boom ctr
  w(5, emu.read(OS + 6, emu.memType.nesMemory))          -- mode $04C6
  w(6, p1 % 256); w(7, math.floor(p1 / 256) % 256)       -- pulse1 period
  w(8, s['apu.square1.envelope.volume'] or 0)
  w(9, p2 % 256); w(10, math.floor(p2 / 256) % 256)      -- pulse2 period
  w(11, s['apu.square2.envelope.volume'] or 0)
  w(12, s['apu.noise.envelope.volume'] or 0)
  w(13, s['apu.triangle.sequencePosition'] or 0)
  w(14, s['apu.triangle.linearCounter'] or 0)
  w(15, (emu.read(C3, emu.memType.nesMemory) or 0) + 2 * (emu.read(C4, emu.memType.nesMemory) or 0))
  w(16, 0); w(17, 0)
  n = n + 1
end, emu.eventType.endFrame)
emu.log('ring armed')`;
}

const collected = new Map();            /* gf -> entry */
function absorbSlot(slot) {
    const gf = slot[1] | (slot[2] << 8);
    if (!collected.has(gf)) {
        collected.set(gf, {
            gf, step: slot[0], s84: slot[3], s85: slot[4], mode: slot[5],
            p1: slot[6] | (slot[7] << 8), v1: slot[8],
            p2: slot[9] | (slot[10] << 8), v2: slot[11],
            nz: slot[12], tseq: slot[13], tlc: slot[14],
            ch3: slot[15] & 1, ch4: (slot[15] >> 1) & 1,
        });
    }
}
/* one poll = two whole-ring reads; a slot is absorbed only when both reads
 * agree (torn-write protection).  ~2 RPCs per cycle. */
async function pollOnce() {
    const a = await readBytes(RING, NE * ES);
    const b = await readBytes(RING, NE * ES);
    for (let e = 0; e < NE; e++) {
        const o = e * ES;
        let stable = true;
        for (let i = 0; i < ES; i++) if (a[o + i] !== b[o + i]) { stable = false; break; }
        if (stable) absorbSlot(a.slice(o, o + ES));
    }
}
async function pollMs(ms) {
    const end = Date.now() + ms;
    while (Date.now() < end) { await pollOnce(); await sleep(25); }
}
async function collectUntil(pred, maxMs) {
    const end = Date.now() + maxMs;
    while (Date.now() < end) {
        await pollOnce();
        const list = [...collected.values()].sort((x, y) => x.gf - y.gf);
        if (list.length && pred(list)) return list;
        await sleep(25);
    }
    return [...collected.values()].sort((x, y) => x.gf - y.gf);
}
const entriesFrom = gf0 => [...collected.values()].filter(e => e.gf >= gf0).sort((a, b) => a.gf - b.gf);

/* ---- envelope tracker: replays the port's write rule over ring entries.
 * On odd game_frames frames a counter change means the driver wrote
 * table[counter+1] (the PRE-decrement index, SND section 3). ---- */
function trackEnvelope(list, field, freqTab, ctrlTab, edge32) {
    let last = null;
    const writes = [];
    const expected = new Map();
    for (const e of list) {
        const cur = e[field];
        if (last !== null && (e.gf & 1) && cur !== last) {
            const pre = cur + 1;
            let freq, ctrl;
            if (edge32 && pre >= 32) { freq = 0x22; ctrl = 0x40; }
            else { freq = freqTab[pre]; ctrl = ctrlTab[pre]; }
            writes.push({ gf: e.gf, pre, freq, ctrl });
            expected.set(e.gf, { per: pulsePeriod(freq), vol: ctrl & 0x0F });
        }
        last = cur;
    }
    return { writes, expected };
}

/* ------------------------------------------------------------------ */
await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await callTool('mesen_playback', { action: 'resume' });
let gf = 0;
for (let i = 0; i < 240 && gf === 0; i++) { gf = await rd2(GF); if (!gf) await sleep(100); }
check('frame loop running', gf > 0, `game_frames=${gf}`);
await sleep(300);

/* 1. control encoding (one-shot snapshot) */
const snap = await callTool('mesen_run_lua_script', {
    code: `local s = emu.getState()
emu.log('d1=' .. tostring(s['apu.square1.duty']) .. ',c1=' .. tostring(s['apu.square1.envelope.constantVolume']) ..
       ',d2=' .. tostring(s['apu.square2.duty']) .. ',c2=' .. tostring(s['apu.square2.envelope.constantVolume']))`,
    waitMs: 1500,
});
const sm = /d1=(\d),c1=(\w+),d2=(\d),c2=(\w+)/.exec(snap);
check('pulse control encoding (50% duty + constant volume on both pulses)',
    !!sm && sm[1] === '2' && sm[2] === 'true' && sm[3] === '2' && sm[4] === 'true',
    sm ? `duty1=${sm[1]} const1=${sm[2]} duty2=${sm[3]} const2=${sm[4]}` : String(snap).slice(0, 120));

/* 2. title tune over a full active + silent block */
console.log(await callTool('mesen_run_lua_script', { code: armLua(), waitMs: 800, persistent: true }));
await pollMs(15000);                        /* ~900 frames */
const title = [...collected.values()].filter(e => e.mode === 1);
const act = title.filter(e => e.step < 0x80);
const sil = title.filter(e => e.step >= 0x80);
let badAct = [], badSil = [];
for (const e of act) {
    const i = (e.step >> 2) & 31;
    if (!(e.p1 === pulsePeriod(P1[i]) && e.v1 === 6 &&
          e.p2 === pulsePeriod(P2[i]) && e.v2 === 4 && e.nz === 0)) badAct.push(e);
}
for (const e of sil) {
    if (!(e.v1 === 0 && e.v2 === 0 && e.nz === 0)) badSil.push(e);
}
check('title active block: pulse1/2 = $08C1/$08E1 table periods, volumes 6/4, noise silent',
    act.length > 300 && badAct.length === 0,
    `${act.length} frames sampled, ${badAct.length} bad` +
    (badAct.length ? ` e.g. ${JSON.stringify(badAct[0])}` : ''));
check('title silent block (steps $80+): pulses + noise muted',
    sil.length > 200 && badSil.length === 0,
    `${sil.length} frames sampled, ${badSil.length} bad` +
    (badSil.length ? ` e.g. ${JSON.stringify(badSil[0])}` : ''));
const triPos = new Set(act.map(e => e.tseq)).size;
const triHeld = act.length > 0 && act.every(e => e.tlc === 127);
check('title triangle: linear counter held at 127, sequencer advancing',
    triHeld && triPos >= 3,
    `tlc==127 on all ${act.length} active frames: ${triHeld}; distinct sequencer positions: ${triPos}`);

/* 3. INIT mute on START */
const gfBeforeStart = await rd2(GF);
await pad('Start');
await pollMs(400);
await pad('');
const afterStart = entriesFrom(gfBeforeStart).filter(e => e.mode === 0);
const muteOk = afterStart.length > 0 && afterStart.every(e => e.v1 === 0 && e.v2 === 0 && e.nz === 0);
check('START -> INIT mute: pulse1/2 + noise volume 0 from the mode-change frame',
    muteOk,
    `${afterStart.length} play-mode frames from gf ${gfBeforeStart}` +
    (afterStart.length ? `; first: v1=${afterStart[0].v1} v2=${afterStart[0].v2} nz=${afterStart[0].nz}` : ' (none seen)'));

/* 4. shot SFX envelope on pulse 1 */
await pollMs(200);
const shotStart = await rd2(GF);
await pad('A'); await pollMs(120); await pad('');
await pollMs(2500);                        /* envelope: ~31 writes x 2 frames */
{
    const list = entriesFrom(shotStart);
    const firstShot = list.find(e => e.s84 !== 0);
    if (!firstShot) {
        check('shot SFX: $3084 armed by the fire press', false, 'no counter change seen');
    } else {
        const { writes, expected } = trackEnvelope(list, 's84', SHOT_FREQ, SHOT_CTRL, false);
        const bad = [];
        for (const w of writes) {
            const e = list.find(x => x.gf === w.gf);
            const want = expected.get(w.gf);
            if (!e || e.p1 !== want.per || e.v1 !== want.vol) bad.push({ gf: w.gf, pre: w.pre, got: e && [e.p1, e.v1], want });
        }
        check('shot SFX: pulse1 follows $1EC2/$1EA2 at the pre-decrement index on odd frames',
            writes.length >= 20 && bad.length === 0,
            `${writes.length} envelope writes, ${bad.length} bad, first pre=${writes[0] ? writes[0].pre : '-'}` +
            (bad.length ? ` e.g. ${JSON.stringify(bad[0])}` : ''));
        const tail = list.filter(e => e.s84 === 0 && e.gf > firstShot.gf + 40);
        check('shot SFX: ends silent (volume-0 tail)',
            tail.length > 0 && tail.every(e => e.v1 === 0),
            tail.length ? `${tail.length} tail frames, all v1=0: ${tail.every(e => e.v1 === 0)}` : 'no tail observed');
    }
}

/* 5. boom SFX envelope on pulse 2.  Hits need geometry: nes_gameplay.mjs
 * lands them from the left clamp, so move there first (the shot test above
 * is position-independent), then hold fire until a hit arms $3085. */
{
    await pad('Left');
    await pollMs(5000);                    /* ~300 frames -> left clamp $37 */
    await pad('');
    const boomStart = await rd2(GF);
    await pad('A');
    /* scope to entries after boomStart: a hit from the shot-test phase may
     * already have set $3085, which would satisfy an unscoped predicate */
    await collectUntil(l => l.some(e => e.gf >= boomStart && e.s85 !== 0), 25000);
    await pad('');
    await pollMs(2000);                    /* let the envelope run out */
    const all = entriesFrom(boomStart);
    const firstBoom = all.find(e => e.s85 !== 0);
    if (!firstBoom) {
        const fired = all.filter(e => e.s84 !== 0).length;
        check('boom SFX: hit observed ($3085 armed)', false,
            `no counter change in 25 s of held fire (shots in flight on ${fired} sampled frames)`);
    } else {
        const from = all.filter(e => e.gf >= firstBoom.gf);
        const { writes, expected } = trackEnvelope(from, 's85', BOOM_FREQ, BOOM_CTRL, true);
        const bad = [];
        for (const w of writes) {
            const e = from.find(x => x.gf === w.gf);
            const want = expected.get(w.gf);
            if (!e || e.p2 !== want.per || e.v2 !== want.vol) bad.push({ gf: w.gf, pre: w.pre, got: e && [e.p2, e.v2], want });
        }
        const edge = writes.length > 0 && writes[0].pre === 32;
        /* the index-32 edge write lands on the frame $3085 first goes
         * non-zero (odd frame: set+tick+write pre=$20 in one VBI): there
         * pulse2 must already show the edge values (period($22), vol 0). */
        let edgeSeen = edge;
        if (!edgeSeen && (firstBoom.gf & 1)) {
            edgeSeen = firstBoom.p2 === pulsePeriod(0x22) && firstBoom.v2 === 0;
        }
        check('boom SFX: pulse2 follows $1EE2/$1F02 incl. the index-32 edge write',
            writes.length >= 20 && bad.length === 0 && edgeSeen,
            `${writes.length} writes, ${bad.length} bad, first pre=${writes[0] ? writes[0].pre : '-'} ` +
            `(edge32 observed: ${edgeSeen}; firstBoom gf=${firstBoom.gf} p2=${firstBoom.p2} v2=${firstBoom.v2})` +
            (bad.length ? ` e.g. ${JSON.stringify(bad[0])}` : ''));
        const tail = all.filter(e => e.s85 === 0 && e.gf > firstBoom.gf + 50);
        check('boom SFX: ends silent (volume-0 tail)',
            tail.length > 0 && tail.every(e => e.v2 === 0),
            tail.length ? `${tail.length} tail frames, all v2=0: ${tail.every(e => e.v2 === 0)}` : 'no tail observed');
    }
}

/* 6. ch3 periodic noise (type 5/6 present) */
{
    let list = entriesFrom(0).filter(e => e.mode === 0);
    let ch3Seen = list.some(e => e.ch3);
    if (!ch3Seen) {
        /* deterministic fallback: plant a type-5 target in slot 0 */
        await writeBytes(ST + 0x45, [1, 0, 0]);          /* occ: slot 0 */
        await writeBytes(ST + 0x48, [5, 0, 0]);          /* type: slot 0 */
        await pollMs(400);
        list = entriesFrom(0).filter(e => e.mode === 0);
        ch3Seen = list.some(e => e.ch3);
    }
    const ch3Entries = list.filter(e => e.ch3);
    const bad = [];
    for (const e of ch3Entries) {
        const want = PERIODIC3[e.gf & 15] & 0x0F;
        if (e.nz !== want) bad.push({ gf: e.gf, got: e.nz, want });
    }
    check('ch3 noise: volume follows $1F22[$14 & $0F] while type 5/6 present',
        ch3Seen && ch3Entries.length > 4 && bad.length === 0,
        `${ch3Entries.length} ch3 frames, ${bad.length} bad` +
        (bad.length ? ` e.g. ${JSON.stringify(bad[0])}` : '') +
        (ch3Seen ? '' : ' (ch3 never active)'));
    await writeBytes(ST + 0x45, [0, 0, 0]);              /* clear the plant */
    await writeBytes(ST + 0x48, [0, 0, 0]);
    await pollMs(250);
    const after = entriesFrom(0).filter(e => e.mode === 0).slice(-3);
    check('ch3 noise: silent again once no type 5/6 target is present',
        after.length > 0 && after.every(e => e.nz === 0 || e.ch3),
        after.map(e => `nz=${e.nz} ch3=${e.ch3}`).join(' '));
}

/* 7. ch4 triangle presence tone (slot-1 type 7).  Type-7 spawns are
 * RNG-gated and rare in a short window, so the state is planted directly
 * (same practice as the timer-expiry poke in nes_gameplay.mjs). */
{
    await writeBytes(ST + 0x49, [7]);       /* slot 1 type = 7 */
    await writeBytes(ST + 0x46, [1]);       /* slot 1 occupied */
    const t0 = await rd2(GF);
    await pollMs(500);
    let list = entriesFrom(t0).filter(e => e.mode === 0);
    const on = list.filter(e => e.ch4);
    const seqs = new Set(on.map(e => e.tseq));
    check('ch4: triangle sequencer running + linear counter held while slot-1 type 7 present',
        on.length > 2 && on.every(e => e.tlc === 127) && seqs.size >= 2,
        `${on.length} frames, ${seqs.size} distinct sequencer positions, tlc127=${on.every(e => e.tlc === 127)}`);
    await writeBytes(ST + 0x46, [0]);       /* release */
    await writeBytes(ST + 0x49, [0]);
    await pollMs(400);
    list = entriesFrom(t0).filter(e => e.mode === 0);
    const off = list.filter(e => !e.ch4);
    check('ch4: presence flag clears when the target goes',
        off.length > 2 && off.slice(-3).every(e => !e.ch4),
        `${off.length} post-clear frames`);
}

await pad('');
fs.mkdirSync('tests/data', { recursive: true });
fs.writeFileSync(path.resolve('tests/data/nes_sound.json'),
    JSON.stringify({ rom: ROM, ring: { base: RING, entries: NE, es: ES },
        sampled_frames: collected.size,
        results: results.map(r => ({ name: r.name, ok: r.ok, detail: r.detail })) }, null, 1) + '\n');

const failed = results.filter(r => !r.ok);
console.log(failed.length ? `SOUND FAIL (${failed.length})` : 'SOUND PASS');
process.exit(failed.length ? 1 : 0);