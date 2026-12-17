/*
 * nes_sound.mjs - Stage 6 sound gate: real Mesen APU state AND the real APU
 * register-write stream vs REAL POKEY captures (tests/data/atari_sound_*.json).
 *
 * History: the 2026-12-16 rewrite compared register IMAGES per game frame
 * (periods, volumes, modes) with the live POKEY captures and passed with 0
 * mismatches - but the user heard a "jagged, rapidly retriggered" title and
 * no gameplay sound except the type-7 tone.  The register images were right;
 * the actual audible output was not:
 *   - the noise length counter was never loaded (envelope.volume > 0 but
 *     lengthCounter == 0 -> the noise channel is silent): title bass, shot,
 *     boom and ch3 were all dead;
 *   - every title music step rewrote $4003/$4007 (pulse sequencer reset) and
 *     $400A/$400B/$4008 (every frame), retriggering the square voices 20x/s.
 * This version therefore checks the AUDIBLE path on the real emulator:
 *
 *   1. per-frame real APU state (register images + length counters +
 *      enabled flags): the POKEY reference yields the expected 2A03 voice;
 *      every frame where a voice is expected has enabled && length > 0 &&
 *      volume > 0 on the real APU; the silent half is silent;
 *   2. the real APU register-write stream ($4000-$4013/$4015/$4017, captured
 *      cycle-timestamped through Mesen Lua memory callbacks into CHR-RAM):
 *      pulse retrigger accounting - $4003/$4007 is written only when the
 *      period's upper bits change or after silence (no avoidable retrigger,
 *      low writes/frame; the old driver retriggered every step and rewrote
 *      the triangle every frame);
 *   3. a software 2A03 renderer (NESdev APU_Pulse/APU_Triangle/APU_Noise/
 *      APU_Mixer: duty sequencer, timers, length counters, 93-step short
 *      noise, non-linear mixer, 90 Hz HP + 14 kHz LP) driven by that real
 *      write stream, validated cycle-exactly against Mesen's own APU state
 *      (dutyPos, timer counters, triangle sequencer, noise shift register,
 *      volumes, lengths) from paused frame-step reads, then used to measure
 *      the audible output per channel: RMS and WAV files;
 *   4. the same real input timelines as the Atari captures
 *      (tests/data/atari_sound_*.json) via Lua inputPolled, plus the planted
 *      type-5/type-7 supplement for ch3/ch4;
 *   5. (round 3, 2026-12-17) title bass TONALITY on the rendered stream: the
 *      bass moved from the noise channel (short-LFSR pitched buzz, user
 *      rejected) to pulse 1 as a 50% square at the POKEY AUDF4 pitch; the
 *      title gate now expects pulse1=bass (real AUDF4, volume cycle 7..0),
 *      pulse2=voice 3, triangle=voice 1, noise silent, voice 2 folded; a
 *      harmonic-concentration HNR check on the rendered bass channel FAILS on
 *      the round-2 noise-bass stream.
 *
 * Requires MesenCE-MCP (MESEN_MCP_URL, default localhost:9100):
 *   node tests/nes_sound.mjs
 * Optional: NES_ROM, NES_NOI, NES_MAP, NES_TRACE_TAG (default "after").
 * Negative controls: run with NES_ROM/NES_NOI pointing at
 *   lead_probe_out/sound2/pre_fix_8555A55E.nes/.noi (the 8555A55E build the
 *   user heard: passes the old register gate, MUST fail the audibility and
 *   retrigger checks) and at
 *   lead_probe_out/baseline/seawolf2_baseline.nes/.noi (3311D041).
 * Exit 0 iff every check passes.
 */
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { init, callTool, readBytes, writeBytes, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';

const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const NOI = path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi');
const MAP = path.resolve(process.env.NES_MAP ?? 'roms/seawolf2.map');
const TAG = process.env.NES_TRACE_TAG ?? 'after';
const EVID = path.resolve('shots/gates/sound_finish');
fs.mkdirSync(EVID, { recursive: true });
const SYM = symbolsFromNoi(NOI);
const S = n => requireSymbol(SYM, n);
const ST = S('sw_st'), OSB = S('sw_os'), GF = S('game_frames');
const CH3A = S('gs_sound_ch3'), CH4A = S('gs_sound_ch4');
/* up_active (nes_upload.c): 1 while the boot/scene CHR plan is still being
 * drained by the NMI.  The sound probes use sprite CHR ($0000-$0FFF) as
 * scratch, so they wait for the plan to finish (the upload size can change
 * with display work; optional symbol for old ROMs). */
const UPA = SYM['up_active'] ?? SYM['_up_active'] ?? 0;
const POKEY_REF = path.resolve('tests/data');

/* ---- POKEY -> 2A03 conversion (docs/STAGE6_SOUND.md) ---- */
const POKEY_CLOCK = 63920;
const NOISE_PERIOD = [4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068];
const pokeyTone = a => POKEY_CLOCK / (2 * (a + 1));
const pokeyNoiseRate = a => POKEY_CLOCK / (a + 1);
const pulsePeriod = a => ((7 * (a + 1) + 1) >> 1) - 1;
const triPeriod = a => ((7 * (a + 1) + 2) >> 2) - 1;
const vol6 = v => Math.min(15, Math.floor((v * 15 + 3) / 6));
const NES_CLOCK = 1789773;
function noiseRateIndex(rate) {
    let best = 0, err = Infinity;
    for (let i = 0; i < 16; i++) {
        const e = Math.abs(Math.log((NES_CLOCK / NOISE_PERIOD[i]) / rate));
        if (e < err) { err = e; best = i; }
    }
    return best;
}
function noiseShortPitchIndex(freq) {
    let best = 0, err = Infinity;
    for (let i = 0; i < 16; i++) {
        const e = Math.abs(Math.log((NES_CLOCK / (93 * NOISE_PERIOD[i])) / freq));
        if (e < err) { err = e; best = i; }
    }
    return best;
}

/* ---- sound-relevant state / ring layout ---- */
/* entry (28 bytes): 0-1 gf, 2-3 n, 4 mode, 5 sfx84, 6 sfx85, 7 music, 8 flags,
 * 9-10 p1 period, 11 p1 vol, 12 p1 duty, 13-14 p2 period, 15 p2 vol, 16 p2 duty,
 * 17-18 nz period, 19 nz vol, 20-21 tri period, 22 tri linear, 23 tri length,
 * 24 nz length, 25 p1 length, 26 p2 length, 27 flags2 (bit0 nz enabled,
 * bit1 p1 enabled, bit2 p2 enabled, bit3 tri enabled, bit4 tri halt,
 * bit5 nz const-vol, bit6 p1 halt, bit7 p2 halt). */
const NE_MAX = 24, ES = 28;
let ringBase = 0;
try {
    const mp = fs.readFileSync(MAP, 'utf8');
    const m = /([0-9A-Fa-f]{8})\s+s__HEAP\b/.exec(mp);
    if (m) ringBase = parseInt(m[1], 16);
} catch (e) { /* negative-control builds may have no map; the .noi carries s__HEAP */ }
if (!ringBase) ringBase = SYM['s__HEAP'] ?? SYM['_s__HEAP'] ?? 0;
if (!ringBase) {
    console.error('FAIL  cannot find s__HEAP in ' + MAP + ' or ' + NOI);
    process.exit(1);
}
const NE = Math.max(16, Math.min(NE_MAX, Math.floor((0x0800 - ringBase) / ES)));
if (ringBase + NE * ES > 0x0800) {
    console.error(`FAIL  RAM ring does not fit: base=$${ringBase.toString(16)} NE=${NE} ES=${ES}`);
    process.exit(1);
}
const RING = ringBase;
/* CHR-RAM probe buffers (sprite pattern table $0000-$0FFF is never rewritten
 * after the boot upload; the title has no further CHR uploads at all).
 *   $0000-$0EFF: up to 640 APU write records (6 bytes: cycle delta u32 LE,
 *                register, value) - live | 0x4000 offset
 *   $0F00-$0FFF: stream header (256 bytes: magic 'S', done, count, t0 u32,
 *                start gf, mode, step, limits, APU state snapshot at t0)
 *   $1000-$13BF: 24 per-frame state snapshots (40 bytes) - TITLE ONLY
 * (CHR $1000+ is the background pattern table; play uploads it at scene
 * switch, so the play capture records no snapshots.) */
const CHR_STREAM = 0x0000, CHR_HDR = 0x0F00, CHR_SNAP = 0x1000, STREAM_MAX = 640, SNAP_ES = 40, SNAP_MAX = 24;

function decode(b) {
    const f2 = b[27];
    return {
        gf: b[0] | (b[1] << 8),
        n: b[2] | (b[3] << 8),
        mode: b[4],
        sfx84: b[5],
        sfx85: b[6],
        music: b[7],
        flags: b[8],
        p1: b[9] | (b[10] << 8),
        p1vol: b[11],
        p1duty: b[12],
        p2: b[13] | (b[14] << 8),
        p2vol: b[15],
        p2duty: b[16],
        nz: b[17] | (b[18] << 8),
        nzvol: b[19],
        tri: b[20] | (b[21] << 8),
        tril: b[22],
        trilc: b[23],
        nzlen: b[24],
        p1len: b[25],
        p2len: b[26],
        ch3: b[8] & 1, ch4: (b[8] >> 1) & 1,
        p1const: (b[8] >> 2) & 1, p2const: (b[8] >> 3) & 1,
        nzmode: (b[8] >> 4) & 1,
        nzen: f2 & 1, p1en: (f2 >> 1) & 1, p2en: (f2 >> 2) & 1, trien: (f2 >> 3) & 1,
        trihalt: (f2 >> 4) & 1, nzconst: (f2 >> 5) & 1, p1halt: (f2 >> 6) & 1, p2halt: (f2 >> 7) & 1,
    };
}

/* ---- Lua: same real input timeline as the Atari capture + APU sampler ---- */
function buildLua(scenario) {
    const atari = JSON.parse(fs.readFileSync(path.join(POKEY_REF, `atari_sound_${scenario}.json`), 'utf8'));
    const timeline = atari.meta.input_timeline ?? [];
    const segs0 = [], segs1 = [];
    let acc = 0;
    for (const s of timeline) {
        const n = s.frames ?? 1;
        const consol = (s.consol ?? 'none').toLowerCase();
        const joy = (s.joy ?? 'centre').toLowerCase();
        const j1 = s.joy1 ?? {};
        segs0.push({ lim: acc + n, a: !!s.fire, start: consol === 'start', select: consol === 'select',
            b: consol === 'option', left: joy === 'left', right: joy === 'right' });
        segs1.push({ lim: acc + n, a: !!j1.fire, left: (j1.joy ?? 'centre') === 'left',
            right: (j1.joy ?? 'centre') === 'right' });
        acc += n;
    }
    const luaSeg = (segs, btns) => '{\n' + segs.map(s =>
        `  {lim=${s.lim}, ${btns.map(b => `${b}=${s[b] ? 'true' : 'false'}`).join(', ')}}`).join(',\n') + '\n}';
    return `
local ST, OS, GF, C3, C4 = ${ST}, ${OSB}, ${GF}, ${CH3A}, ${CH4A}
local B, NE, ES = ${RING}, ${NE}, ${ES}
local SEG0 = ${luaSeg(segs0, ['a', 'start', 'select', 'b', 'left', 'right'])}
local SEG1 = ${luaSeg(segs1, ['a', 'left', 'right'])}
local n = 0
local function btn0()
  local r = {a=false,start=false,select=false,b=false,left=false,right=false}
  for i = 1, #SEG0 do
    if n < SEG0[i].lim then
      r.a=SEG0[i].a; r.start=SEG0[i].start; r.select=SEG0[i].select
      r.b=SEG0[i].b; r.left=SEG0[i].left; r.right=SEG0[i].right
      return r
    end
  end
  return r
end
local function btn1()
  local r = {a=false,left=false,right=false}
  for i = 1, #SEG1 do
    if n < SEG1[i].lim then r.a=SEG1[i].a; r.left=SEG1[i].left; r.right=SEG1[i].right; return r end
  end
  return r
end
emu.addEventCallback(function()
  local u = emu.getInput(1)
  local q = btn1()
  u.a=q.a; u.left=q.left; u.right=q.right; u.up=false; u.down=false; u.start=false; u.select=false; u.b=false
  emu.setInput(u, 1)
  local t = emu.getInput(0)
  local r = btn0()
  t.a=r.a; t.start=r.start; t.select=r.select; t.b=r.b; t.left=r.left; t.right=r.right
  t.up=false; t.down=false
  emu.setInput(t, 0)
end, emu.eventType.inputPolled)
local slot = 0
emu.addEventCallback(function()
  local base = B + slot * ES
  local function w(i, v)
    if v == true then v = 1 elseif v == false then v = 0 end
    if v == nil then v = 0 end
    emu.write(base + i, v % 256, emu.memType.nesMemory)
  end
  local s = emu.getState()
  local gf = emu.read(GF, emu.memType.nesMemory) + emu.read(GF + 1, emu.memType.nesMemory) * 256
  local p1 = s['apu.square1.realPeriod'] or 0
  local p2 = s['apu.square2.realPeriod'] or 0
  local np = s['apu.noise.timer.period'] or 0
  local tp = s['apu.triangle.timer.period'] or 0
  local flags = 0
  if emu.read(C3, emu.memType.nesMemory) ~= 0 then flags = flags + 1 end
  if emu.read(C4, emu.memType.nesMemory) ~= 0 then flags = flags + 2 end
  if s['apu.square1.envelope.constantVolume'] then flags = flags + 4 end
  if s['apu.square2.envelope.constantVolume'] then flags = flags + 8 end
  if s['apu.noise.modeFlag'] then flags = flags + 16 end
  local f2 = 0
  if s['apu.noise.envelope.lengthCounter.enabled'] then f2 = f2 + 1 end
  if s['apu.square1.envelope.lengthCounter.enabled'] then f2 = f2 + 2 end
  if s['apu.square2.envelope.lengthCounter.enabled'] then f2 = f2 + 4 end
  if s['apu.triangle.lengthCounter.enabled'] then f2 = f2 + 8 end
  if s['apu.triangle.lengthCounter.halt'] then f2 = f2 + 16 end
  if s['apu.noise.envelope.constantVolume'] then f2 = f2 + 32 end
  if s['apu.square1.envelope.lengthCounter.halt'] then f2 = f2 + 64 end
  if s['apu.square2.envelope.lengthCounter.halt'] then f2 = f2 + 128 end
  w(0, gf % 256); w(1, math.floor(gf / 256) % 256)
  w(2, n % 256); w(3, math.floor(n / 256) % 256)
  w(4, emu.read(OS + 6, emu.memType.nesMemory))
  w(5, emu.read(ST + 0x84, emu.memType.nesMemory))
  w(6, emu.read(ST + 0x85, emu.memType.nesMemory))
  w(7, emu.read(ST + 0xB2, emu.memType.nesMemory))
  w(8, flags)
  w(9, p1 % 256); w(10, math.floor(p1 / 256) % 256)
  w(11, s['apu.square1.envelope.volume'] or 0)
  w(12, s['apu.square1.duty'] or 0)
  w(13, p2 % 256); w(14, math.floor(p2 / 256) % 256)
  w(15, s['apu.square2.envelope.volume'] or 0)
  w(16, s['apu.square2.duty'] or 0)
  w(17, np % 256); w(18, math.floor(np / 256) % 256)
  w(19, s['apu.noise.envelope.volume'] or 0)
  w(20, tp % 256); w(21, math.floor(tp / 256) % 256)
  w(22, s['apu.triangle.linearCounter'] or 0)
  w(23, s['apu.triangle.lengthCounter.counter'] or 0)
  w(24, s['apu.noise.envelope.lengthCounter.counter'] or 0)
  w(25, s['apu.square1.envelope.lengthCounter.counter'] or 0)
  w(26, s['apu.square2.envelope.lengthCounter.counter'] or 0)
  w(27, f2)
  slot = (slot + 1) % NE
  n = n + 1
end, emu.eventType.endFrame)
emu.log('sound trace armed: ring=' .. B .. ' NE=' .. NE .. ' ES=' .. ES)`;
}

/* ---- Lua: real APU register-write stream recorder (memory callbacks) ----
 * Records every write to $4000-$4013/$4015/$4017 with the cycle delta from
 * the trigger (endFrame at which recording starts):
 *   trigger 'title': first music step change into the active half ($30B2<80)
 *                    after arming;
 *   trigger 'play' : first frame in play mode.
 * The state snapshot at t0 plus the stream is everything the 2A03 renderer
 * needs.  With snapshots=true (title only) a 40-byte state snapshot is
 * written per endFrame to CHR $1000 for reference/evidence. */
function streamLua(trigger, snapshots) {
    return `
local ST, OS, GF = ${ST}, ${OSB}, ${GF}
local UPA = ${UPA}
local CH, HDR, SNAP, MAXREC, ES, NSNAP = ${CHR_STREAM}, ${CHR_HDR}, ${CHR_SNAP}, ${STREAM_MAX}, ${SNAP_ES}, ${SNAP_MAX}
local TRIG = '${trigger}'
local SNAPS = ${snapshots ? 1 : 0}
local recording, done, rec, t0, ns = 0, 0, 0, 0, 0
local prevStep = -1
local function cyc() return emu.getCpuCycleCount() end
local function chr8(off, v) emu.write(CH + off, math.floor(v) % 256, emu.memType.nesChrRam) end
local function h8(o, v) chr8(HDR + o, v) end
local function h16(o, v) h8(o, v % 256); h8(o + 1, math.floor(v / 256) % 256) end
local function h32(o, v)
  local q = v % 4294967296
  h8(o, q % 256); h8(o+1, math.floor(q/256) % 256); h8(o+2, math.floor(q/65536) % 256); h8(o+3, math.floor(q/16777216) % 256)
end
local function dumpState(s)
  h16(28, s['apu.square1.realPeriod'] or 0); h8(30, s['apu.square1.duty'] or 0)
  h8(31, s['apu.square1.envelope.volume'] or 0); h8(32, s['apu.square1.envelope.constantVolume'] and 1 or 0)
  h8(33, s['apu.square1.envelope.lengthCounter.counter'] or 0)
  h8(34, s['apu.square1.envelope.lengthCounter.enabled'] and 1 or 0)
  h8(35, s['apu.square1.envelope.lengthCounter.halt'] and 1 or 0)
  h8(36, s['apu.square1.dutyPos'] or 0)
  h16(37, s['apu.square1.timer.period'] or 0); h16(39, s['apu.square1.timer.timer'] or 0)
  h16(42, s['apu.square2.realPeriod'] or 0); h8(44, s['apu.square2.duty'] or 0)
  h8(45, s['apu.square2.envelope.volume'] or 0); h8(46, s['apu.square2.envelope.constantVolume'] and 1 or 0)
  h8(47, s['apu.square2.envelope.lengthCounter.counter'] or 0)
  h8(48, s['apu.square2.envelope.lengthCounter.enabled'] and 1 or 0)
  h8(49, s['apu.square2.envelope.lengthCounter.halt'] and 1 or 0)
  h8(50, s['apu.square2.dutyPos'] or 0)
  h16(51, s['apu.square2.timer.period'] or 0); h16(53, s['apu.square2.timer.timer'] or 0)
  h16(56, s['apu.triangle.timer.period'] or 0); h16(58, s['apu.triangle.timer.timer'] or 0)
  h8(60, s['apu.triangle.sequencePosition'] or 0); h8(61, s['apu.triangle.linearCounter'] or 0)
  h8(62, s['apu.triangle.linearControlFlag'] and 1 or 0); h8(63, s['apu.triangle.lengthCounter.counter'] or 0)
  h8(64, s['apu.triangle.lengthCounter.enabled'] and 1 or 0); h8(65, s['apu.triangle.lengthCounter.halt'] and 1 or 0)
  h16(66, s['apu.noise.timer.period'] or 0); h16(68, s['apu.noise.timer.timer'] or 0)
  h8(70, s['apu.noise.modeFlag'] and 1 or 0); h16(71, s['apu.noise.shiftRegister'] or 0)
  h8(73, s['apu.noise.envelope.volume'] or 0); h8(74, s['apu.noise.envelope.constantVolume'] and 1 or 0)
  h8(75, s['apu.noise.envelope.lengthCounter.counter'] or 0)
  h8(76, s['apu.noise.envelope.lengthCounter.enabled'] and 1 or 0)
  h8(77, s['apu.noise.envelope.lengthCounter.halt'] and 1 or 0)
  h8(78, s['apu.square1.sweepEnabled'] and 1 or 0); h8(79, s['apu.square2.sweepEnabled'] and 1 or 0)
end
local function snap(s)
  if SNAPS == 0 or ns >= NSNAP then return end
  local b = SNAP + ns * ES
  local function w(o, v) emu.write(b + o, math.floor(v) % 256, emu.memType.nesChrRam) end
  local function w16(o, v) w(o, v % 256); w(o + 1, math.floor(v / 256) % 256) end
  local d = (cyc() - t0) % 4294967296
  w(0, d % 256); w(1, math.floor(d / 256) % 256); w(2, math.floor(d / 65536) % 256); w(3, math.floor(d / 16777216) % 256)
  w(4, emu.read(ST + 0xB2, emu.memType.nesMemory))
  w(5, s['apu.square1.dutyPos'] or 0); w(6, s['apu.square1.envelope.volume'] or 0)
  w(7, s['apu.square1.envelope.lengthCounter.counter'] or 0)
  w16(8, s['apu.square1.timer.timer'] or 0); w16(10, s['apu.square1.realPeriod'] or 0); w16(12, s['apu.square1.timer.period'] or 0)
  w(14, s['apu.square2.dutyPos'] or 0); w(15, s['apu.square2.envelope.volume'] or 0)
  w(16, s['apu.square2.envelope.lengthCounter.counter'] or 0)
  w16(17, s['apu.square2.timer.timer'] or 0); w16(19, s['apu.square2.realPeriod'] or 0); w16(21, s['apu.square2.timer.period'] or 0)
  w(23, s['apu.triangle.sequencePosition'] or 0); w16(24, s['apu.triangle.timer.timer'] or 0)
  w16(26, s['apu.triangle.timer.period'] or 0); w(28, s['apu.triangle.linearCounter'] or 0)
  w(29, s['apu.triangle.lengthCounter.counter'] or 0)
  w(30, s['apu.noise.modeFlag'] and 1 or 0); w16(31, s['apu.noise.shiftRegister'] or 0)
  w16(33, s['apu.noise.timer.timer'] or 0); w16(35, s['apu.noise.timer.period'] or 0)
  w(37, s['apu.noise.envelope.volume'] or 0); w(38, s['apu.noise.envelope.lengthCounter.counter'] or 0)
  w(39, s['apu.noise.envelope.constantVolume'] and 1 or 0)
  ns = ns + 1
  h8(80, ns)
end
emu.addMemoryCallback(function(addr, value)
  if recording == 0 then return end
  if not (addr <= 0x4013 or addr == 0x4015 or addr == 0x4017) then return end
  if rec >= MAXREC then
    recording = 0; done = 1; h8(1, 1); h8(2, rec % 256); h8(3, math.floor(rec / 256) % 256)
    return
  end
  local d = (cyc() - t0) % 4294967296
  local o = rec * 6
  chr8(o, d % 256); chr8(o+1, math.floor(d / 256) % 256)
  chr8(o+2, math.floor(d / 65536) % 256); chr8(o+3, math.floor(d / 16777216) % 256)
  chr8(o+4, addr); chr8(o+5, value)
  rec = rec + 1
  h8(2, rec % 256); h8(3, math.floor(rec / 256) % 256)
end, emu.callbackType.write, 0x4000, 0x4017, emu.cpuType.nes)
for i = 0, 15 do h8(i, 0) end
h8(0, 0x53)
emu.addEventCallback(function()
  local mode = emu.read(OS + 6, emu.memType.nesMemory)
  local step = emu.read(ST + 0xB2, emu.memType.nesMemory)
  if recording == 0 and done == 0 then
    local trig = false
    local uploadDone = (UPA == 0) or (emu.read(UPA, emu.memType.nesMemory) == 0)
    if TRIG == 'title' then
      if mode == 1 and step < 0x80 and step ~= prevStep and prevStep >= 0 then trig = true end
    else
      if mode == 0 then trig = true end
    end
    if trig and not uploadDone then trig = false end
    if trig then
      local s = emu.getState()
      t0 = cyc()
      h8(0, 0x53); h8(1, 0); h8(2, 0); h8(3, 0)
      h32(4, t0)
      local gf = emu.read(GF, emu.memType.nesMemory) + emu.read(GF + 1, emu.memType.nesMemory) * 256
      h16(8, gf); h8(10, mode); h8(11, step)
      h16(12, MAXREC); h8(14, ES); h8(15, NSNAP)
      dumpState(s)
      recording = 1
      snap(s)
    end
  elseif recording == 1 then
    snap(emu.getState())
  end
  prevStep = step
end, emu.eventType.endFrame)
emu.log('stream recorder armed (' .. TRIG .. ')')`;
}

/* ---- polling ---- */
const collected = new Map();
function absorb(buf) {
    for (let e = 0; e < NE; e++) {
        const o = e * ES;
        const gf = buf[o] | (buf[o + 1] << 8);
        if (!gf || collected.has(gf)) continue;
        const ent = decode(buf.slice(o, o + ES));
        if (ent.gf) collected.set(gf, ent);
    }
}
async function pollOnce() {
    const a = await readBytes(RING, NE * ES);
    const b = await readBytes(RING, NE * ES);
    for (let e = 0; e < NE; e++) {
        const o = e * ES;
        let stable = true;
        for (let i = 0; i < ES; i++) if (a[o + i] !== b[o + i]) { stable = false; break; }
        if (stable) absorb(a.slice(o, o + ES));
    }
}
const listNow = () => [...collected.values()].sort((x, y) => x.gf - y.gf);
const maxN = () => { const l = listNow(); return l.length ? l[l.length - 1].n : 0; };
async function collectUntil(pred, maxMs) {
    const end = Date.now() + maxMs;
    while (Date.now() < end) {
        await pollOnce();
        if (pred()) return true;
        await sleep(15);
    }
    return false;
}

/* ======================= embedded 2A03 renderer =======================
 * (same code as the validated probe in lead_probe_out/sound2/apu_render.mjs;
 *  NESdev APU_Pulse / APU_Triangle / APU_Noise / APU_Mixer) */
const CPU_HZ = 1789773, SAMPLE_RATE = 44100;
const LENGTH_TABLE = [10, 254, 20, 2, 40, 4, 80, 6, 160, 8, 60, 10, 14, 12, 26, 14,
    12, 16, 24, 18, 48, 20, 96, 22, 192, 24, 72, 26, 16, 28, 32, 30];
const DUTY = [
    [0, 0, 0, 0, 0, 0, 0, 1],
    [0, 0, 0, 0, 0, 0, 1, 1],
    [0, 0, 0, 0, 1, 1, 1, 1],
    [1, 1, 1, 1, 1, 1, 0, 0],
];
const TRI_SEQ = [15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0,
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15];
const pulseOut = (p1, p2) => (p1 + p2 === 0) ? 0 : 95.88 / (8128 / (p1 + p2) + 100);
const tndOut = (tri, nz) => {
    const d = tri / 8227 + nz / 12241;
    return d === 0 ? 0 : 159.79 / (1 / d + 100);
};
function newState(h) {
    return {
        p: [0, 1].map(k => {
            const s = h[k ? 'p2' : 'p1'];
            return { realPeriod: s.realPeriod, duty: s.duty, vol: s.vol, cvol: s.cvol, len: s.len,
                enabled: s.en, halt: s.halt, pos: s.pos, tper: s.tper, timer: s.timer };
        }),
        tri: { tper: h.tri.tper, timer: h.tri.timer, pos: h.tri.pos, lin: h.tri.lin,
            lctrl: h.tri.lctrl, len: h.tri.len, enabled: h.tri.en, halt: h.tri.halt },
        nz: { tper: h.nz.tper, timer: h.nz.timer, mode: h.nz.mode, shift: h.nz.shift,
            vol: h.nz.vol, cvol: h.nz.cvol, len: h.nz.len, enabled: h.nz.en, halt: h.nz.halt },
        cycle: 0,
    };
}
function applyWrite(st, addr, val) {
    const off = addr & 0x1F;
    if (off <= 0x07) {
        const c = st.p[off >> 2];
        switch (off & 3) {
            case 0: c.duty = (val >> 6) & 3; c.halt = (val >> 5) & 1; c.cvol = (val >> 4) & 1; c.vol = val & 15; break;
            case 1: break;
            /* the hardware timer reload = 2*(period+1)-1 CPU cycles and the
             * new period takes effect from the next timer reload (Mesen's
             * timer.period follows immediately).  Round 3 fix: the renderer
             * previously left tper at the header value, so rendered pulse
             * pitch changes were ignored (only the initial pitch was right). */
            case 2: c.realPeriod = (c.realPeriod & 0x700) | val; c.tper = 2 * (c.realPeriod + 1) - 1; break;
            case 3:
                c.realPeriod = (c.realPeriod & 0xFF) | ((val & 7) << 8);
                c.tper = 2 * (c.realPeriod + 1) - 1;
                if (c.enabled) c.len = LENGTH_TABLE[val >> 3];
                c.pos = 0;      /* $4003/$4007 resets the pulse sequencer index */
                break;
        }
        return;
    }
    switch (off) {
        case 0x08: st.tri.lctrl = (val >> 7) & 1; st.tri.lin = val & 0x7F; break;
        case 0x0A: st.tri.tper = (st.tri.tper & 0x700) | val; break;
        case 0x0B:
            st.tri.tper = (st.tri.tper & 0xFF) | ((val & 7) << 8);
            if (st.tri.enabled) st.tri.len = LENGTH_TABLE[val >> 3];
            break;
        case 0x0C: st.nz.cvol = (val >> 4) & 1; st.nz.halt = (val >> 5) & 1; st.nz.vol = val & 15; break;
        case 0x0E: st.nz.mode = (val >> 7) & 1; st.nz.tper = NOISE_PERIOD[val & 15] - 1; break;
        case 0x0F: if (st.nz.enabled) st.nz.len = LENGTH_TABLE[val >> 3]; break;
        case 0x15:
            for (let i = 0; i < 2; i++) {
                st.p[i].enabled = (val >> i) & 1;
                if (!st.p[i].enabled) st.p[i].len = 0;
            }
            st.tri.enabled = (val >> 2) & 1; if (!st.tri.enabled) st.tri.len = 0;
            st.nz.enabled = (val >> 3) & 1; if (!st.nz.enabled) st.nz.len = 0;
            break;
        default: break;
    }
}
function tick(st) {
    for (let i = 0; i < 2; i++) {
        const c = st.p[i];
        if (c.timer === 0) { c.timer = c.tper; c.pos = (c.pos - 1) & 7; } else c.timer--;
    }
    const t = st.tri;
    if (t.timer === 0) {
        t.timer = t.tper;
        if (t.len > 0 && t.lin > 0) t.pos = (t.pos + 1) & 31;
    } else t.timer--;
    const n = st.nz;
    if (n.timer === 0) {
        n.timer = n.tper;
        const fb = ((n.shift & 1) ^ ((n.shift >> (n.mode ? 6 : 1)) & 1)) & 1;
        n.shift = ((n.shift >> 1) | (fb << 14)) & 0x7FFF;
    } else n.timer--;
    st.cycle++;
}
function channelOutputs(st) {
    const o = [0, 0, 0, 0];
    for (let i = 0; i < 2; i++) {
        const c = st.p[i];
        o[i] = (c.len > 0 && c.realPeriod >= 8 && DUTY[c.duty][c.pos]) ? c.vol : 0;
    }
    o[2] = TRI_SEQ[st.tri.pos];
    o[3] = (st.nz.len > 0 && (st.nz.shift & 1) === 0) ? st.nz.vol : 0;
    return o;
}
/* Render a stream capture {header, writes:[[delta, addrLowByte, value]],
 * snapshots?} -> samples (filtered mix @44.1 kHz) + per-channel raw outputs.
 * Validates its own state against the snapshots when present (used by the
 * paused-step validation capture; the live endFrame state export has a
 * ~50-cycle phase lag in the running-counter fields and is not used for
 * phase validation). */
function renderStream(cap, opts = {}) {
    const writes = cap.writes.slice().sort((a, b) => a[0] - b[0]);
    const st = newState(cap.header);
    const snaps = cap.snapshots || [];
    const snapByCycle = new Map(snaps.map(s => [s.d, s]));
    const maxD = opts.maxCycles ?? Math.max(writes.length ? writes[writes.length - 1][0] : 0, snaps.length ? snaps[snaps.length - 1].d : 0);
    const sr = SAMPLE_RATE;
    const nSamples = Math.floor(maxD * sr / CPU_HZ) + 2;
    const mix = new Float64Array(nSamples);
    const chans = [0, 1, 2, 3].map(() => new Float64Array(nSamples));
    const mism = [];
    const hpA = 1 / (1 + 2 * Math.PI * 90 / sr), lpB = 1 - Math.exp(-2 * Math.PI * 14000 / sr);
    let wi = 0, acc = 0, si = 0, hpX = 0, hpY = 0, lpY = 0, events = 0;
    const checkSnap = () => {
        const s = snapByCycle.get(st.cycle);
        if (!s) return;
        const got = {
            p1: [st.p[0].pos, st.p[0].vol, st.p[0].len, st.p[0].timer, st.p[0].realPeriod, st.p[0].tper],
            p2: [st.p[1].pos, st.p[1].vol, st.p[1].len, st.p[1].timer, st.p[1].realPeriod, st.p[1].tper],
            tri: [st.tri.pos, st.tri.timer, st.tri.tper, st.tri.lin, st.tri.len],
            nz: [st.nz.mode, st.nz.shift, st.nz.timer, st.nz.tper, st.nz.vol, st.nz.len],
        };
        const exp = {
            p1: [s.p1.pos, s.p1.vol, s.p1.len, s.p1.timer, s.p1.realPeriod, s.p1.tper],
            p2: [s.p2.pos, s.p2.vol, s.p2.len, s.p2.timer, s.p2.realPeriod, s.p2.tper],
            tri: [s.tri.pos, s.tri.timer, s.tri.tper, s.tri.lin, s.tri.len],
            nz: [s.nz.mode, s.nz.shift, s.nz.timer, s.nz.tper, s.nz.vol, s.nz.len],
        };
        const diffs = [];
        for (const ch of ['p1', 'p2', 'tri', 'nz'])
            for (let k = 0; k < exp[ch].length; k++) if (got[ch][k] !== exp[ch][k]) diffs.push(`${ch}[${k}] got ${got[ch][k]} exp ${exp[ch][k]}`);
        if (diffs.length) mism.push({ cycle: st.cycle, diffs });
    };
    checkSnap();
    for (let c = 0; c < maxD; c++) {
        while (wi < writes.length && writes[wi][0] <= c) { applyWrite(st, writes[wi][1], writes[wi][2]); wi++; events++; }
        tick(st);
        acc += sr;
        while (acc >= CPU_HZ && si < nSamples) {
            acc -= CPU_HZ;
            const o = channelOutputs(st);
            for (let k = 0; k < 4; k++) chans[k][si] = o[k];
            const raw = pulseOut(o[0], o[1]) + tndOut(o[2], o[3]);
            const hp = hpA * (hpY + raw - hpX); hpX = raw; hpY = hp;
            lpY += lpB * (hp - lpY);
            mix[si] = lpY;
            si++;
        }
        checkSnap();
    }
    return { samples: mix, chans, nSamples, cycles: maxD, snapshotMismatches: mism, snapshotsChecked: snaps.length, writesApplied: events };
}
function rms(a, from = 0, to = a.length) {
    let s = 0;
    for (let i = from; i < to; i++) s += a[i] * a[i];
    return Math.sqrt(s / Math.max(1, to - from));
}
function wav16(samples, file) {
    const n = samples.length;
    const buf = Buffer.alloc(44 + n * 2);
    buf.write('RIFF', 0); buf.writeUInt32LE(36 + n * 2, 4); buf.write('WAVE', 8);
    buf.write('fmt ', 12); buf.writeUInt32LE(16, 16); buf.writeUInt16LE(1, 20); buf.writeUInt16LE(1, 22);
    buf.writeUInt32LE(SAMPLE_RATE, 24); buf.writeUInt32LE(SAMPLE_RATE * 2, 28); buf.writeUInt16LE(2, 32); buf.writeUInt16LE(16, 34);
    buf.write('data', 36); buf.writeUInt32LE(n * 2, 40);
    for (let i = 0; i < n; i++) {
        let v = Math.max(-1, Math.min(1, samples[i]));
        buf.writeInt16LE(Math.round(v * 32767), 44 + i * 2);
    }
    fs.writeFileSync(file, buf);
}

/* ---- stream capture helpers ---- */
function decodeStreamHeader(hb) {
    const u16 = k => hb[k] | (hb[k + 1] << 8);
    const u32 = k => ((hb[k] | (hb[k + 1] << 8) | (hb[k + 2] << 16) | (hb[k + 3] << 24)) >>> 0);
    return {
        magic: hb[0], done: hb[1], count: u16(2), t0: u32(4), gf: u16(8), mode: hb[10], step: hb[11],
        maxrec: u16(12), es: hb[14], nsnap: hb[15], nsnapDone: hb[80],
        p1: { realPeriod: u16(28), duty: hb[30], vol: hb[31], cvol: hb[32], len: hb[33], en: hb[34], halt: hb[35], pos: hb[36], tper: u16(37), timer: u16(39) },
        p2: { realPeriod: u16(42), duty: hb[44], vol: hb[45], cvol: hb[46], len: hb[47], en: hb[48], halt: hb[49], pos: hb[50], tper: u16(51), timer: u16(53) },
        tri: { tper: u16(56), timer: u16(58), pos: hb[60], lin: hb[61], lctrl: hb[62], len: hb[63], en: hb[64], halt: hb[65] },
        nz: { tper: u16(66), timer: u16(68), mode: hb[70], shift: u16(71), vol: hb[73], cvol: hb[74], len: hb[75], en: hb[76], halt: hb[77] },
        sweep: [hb[78], hb[79]],
    };
}
function decodeStreamSnapshots(buf, n) {
    const out = [];
    const u16 = (b, k) => b[k] | (b[k + 1] << 8);
    for (let i = 0; i < n; i++) {
        const b = buf.slice(i * SNAP_ES, i * SNAP_ES + SNAP_ES);
        out.push({
            d: (b[0] | (b[1] << 8) | (b[2] << 16) | (b[3] << 24)) >>> 0, step: b[4],
            p1: { pos: b[5], vol: b[6], len: b[7], timer: u16(b, 8), realPeriod: u16(b, 10), tper: u16(b, 12) },
            p2: { pos: b[14], vol: b[15], len: b[16], timer: u16(b, 17), realPeriod: u16(b, 19), tper: u16(b, 21) },
            tri: { pos: b[23], timer: u16(b, 24), tper: u16(b, 26), lin: b[28], len: b[29] },
            nz: { mode: b[30], shift: u16(b, 31), timer: u16(b, 33), tper: u16(b, 35), vol: b[37], len: b[38], cvol: b[39] },
        });
    }
    return out;
}
async function readStream(withSnapshots) {
    const hb = await readBytes(CHR_HDR, 128, 'NesChrRam');
    const header = decodeStreamHeader(hb);
    const count = Math.min(header.count, STREAM_MAX);
    const recBytes = await readBytes(CHR_STREAM, count * 6, 'NesChrRam');
    const writes = [];
    for (let i = 0; i < count; i++) {
        const o = i * 6;
        writes.push([(recBytes[o] | (recBytes[o + 1] << 8) | (recBytes[o + 2] << 16) | (recBytes[o + 3] << 24)) >>> 0, recBytes[o + 4], recBytes[o + 5]]);
    }
    let snapshots = [];
    if (withSnapshots) {
        const sn = Math.min(header.nsnapDone, SNAP_MAX);
        const sb = await readBytes(CHR_SNAP, sn * SNAP_ES, 'NesChrRam');
        snapshots = decodeStreamSnapshots(sb, sn);
    }
    return { header, writes, snapshots };
}
/* retrigger accounting on a real write stream (register numbers are the low
 * byte of the $4000+ address): a $4003/$4007 write resets the pulse
 * sequencer; "avoidable" = written while the channel was already sounding
 * and the upper period bits did not change. */
function streamStats(cap) {
    const h = cap.header;
    const total = cap.writes.length ? cap.writes[cap.writes.length - 1][0] : 0;
    const frames = total / 29780.5;
    const hist = {};
    for (const [d, a, v] of cap.writes) hist[a] = (hist[a] || 0) + 1;
    let retrig = 0, soundingRetrig = 0, avoidable = 0;
    let lastHi = [h.p1.realPeriod >> 8, h.p2.realPeriod >> 8];
    const pvol = [h.p1.vol, h.p2.vol], plen = [h.p1.len, h.p2.len];
    for (const [d, a, v] of cap.writes) {
        if (a === 0x00) pvol[0] = v & 15;
        if (a === 0x04) pvol[1] = v & 15;
        if (a === 0x15) { if (!(v & 1)) plen[0] = 0; if (!(v & 2)) plen[1] = 0; }
        if (a === 0x03 || a === 0x07) {
            const ch = a === 0x03 ? 0 : 1;
            retrig++;
            const hi = v & 7;
            const snd = pvol[ch] > 0 && plen[ch] > 0;
            if (snd) soundingRetrig++;
            if (snd && hi === lastHi[ch]) avoidable++;
            lastHi[ch] = hi;
            if (plen[ch] === 0) plen[ch] = 30; /* $4003 loads the length when enabled */
        }
    }
    return {
        records: cap.writes.length, done: h.done, frames, writesPerFrame: frames ? cap.writes.length / frames : 0,
        hist, retrig, soundingRetrig, avoidable,
        triangleWrites: (hist[0x08] || 0) + (hist[0x0a] || 0) + (hist[0x0b] || 0),
        retriggerRate: frames ? soundingRetrig / frames : 0,
    };
}

/* ---- reference helpers ---- */
function loadAtari(scenario) {
    return JSON.parse(fs.readFileSync(path.join(POKEY_REF, `atari_sound_${scenario}.json`), 'utf8'));
}
/* title: first POKEY snapshot per music step (mode 1); verify consistency */
function titleRef() {
    const d = loadAtari('title_attract');
    const ref = new Map();
    const conflicts = [];
    for (const r of d.frames) {
        if (r.c[0] !== 1) continue;
        const step = r.c[9];
        const p = r.p;
        if (!ref.has(step)) ref.set(step, { p, f: r.f });
        else {
            const q = ref.get(step).p;
            for (let i = 0; i < 8; i++) if (q[i] !== p[i]) { conflicts.push([step, r.f]); break; }
        }
    }
    return { ref, conflicts, frames: d.frames };
}
/* play: real captured (AUDF1,AUDC1,AUDF2,AUDC2) variants per (sfx84,sfx85),
 * and the ch3/ch4 patterns with the $14 phase derived from the capture. */
function playRef() {
    const names = ['play_fire', 'type7_window', 'p2_fire'];
    const frames = [];
    for (const nm of names) {
        const d = loadAtari(nm);
        for (const r of d.frames) if (r.c[0] === 0) frames.push({ ...r, src: nm });
    }
    const shotMap = new Map(), boomMap = new Map();
    const add = (m, c, v) => {
        if (!m.has(c)) m.set(c, []);
        const arr = m.get(c);
        if (!arr.some(x => x[0] === v[0] && x[1] === v[1])) arr.push(v);
    };
    for (const r of frames) {
        add(shotMap, r.c[7], [r.p[0], r.p[1]]);
        add(boomMap, r.c[8], [r.p[2], r.p[3]]);
    }
    const sfx = { shotMap, boomMap };
    let phase4 = null;
    for (let phi = 0; phi < 64; phi++) {
        const slots = new Array(16).fill(null);
        let ok = true;
        for (const r of frames) {
            if (r.c[5] !== 7) continue;
            const j = ((r.f + phi) >> 2) & 15;
            if (slots[j] === null) slots[j] = r.p[7];
            else if (slots[j] !== r.p[7]) { ok = false; break; }
        }
        if (ok) { phase4 = phi; break; }
    }
    const pat4 = new Array(16).fill(null);
    const pat3 = new Array(16).fill(null);
    if (phase4 !== null) {
        for (const r of frames) {
            if (r.c[5] === 7) pat4[((r.f + phase4) >> 2) & 15] = r.p[7];
            if (r.c[4] === 5 || r.c[4] === 6 || r.c[5] === 5 || r.c[5] === 6 || r.c[6] === 5 || r.c[6] === 6) {
                pat3[(r.f + phase4) & 15] = r.p[5];
            }
        }
    }
    return { sfx, pat3, pat4, phase4, frames };
}

/* ---- comparison rows ---- */
const results = [];
function check(name, ok, detail = '') {
    results.push({ name, ok, detail });
    console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`);
}
const hx = b => b.toString(16).padStart(2, '0');
function writeRef(scenario) {
    const src = path.join(POKEY_REF, `atari_sound_${scenario}.json`);
    fs.copyFileSync(src, path.join(EVID, `pokey_ref_${scenario}.json`));
}

async function arm(scenario) {
    const out = await callTool('mesen_run_lua_script', { code: buildLua(scenario), waitMs: 120, persistent: true });
    const sid = /Script #(\d+)/.exec(out);
    if (!sid) throw new Error('arm failed: ' + out.slice(0, 400));
    return Number(sid[1]);
}
async function armStream(trigger, snapshots) {
    const out = await callTool('mesen_run_lua_script', { code: streamLua(trigger, snapshots), waitMs: 120, persistent: true });
    const sid = /Script #(\d+)/.exec(out);
    if (!sid) throw new Error('arm stream failed: ' + out.slice(0, 400));
    return Number(sid[1]);
}
async function disarm(sid) {
    try { await callTool('mesen_remove_lua_script', { scriptId: sid }); } catch (e) {}
}
async function releaseButtons() {
    try {
        await callTool('mesen_run_lua_script', {
            code: `for p=0,1 do local t=emu.getInput(p) for k,v in pairs(t) do t[k]=false end emu.setInput(t,p) end`,
            waitMs: 80,
        });
    } catch (e) {}
}
async function waitGf(min) {
    for (let i = 0; i < 200; i++) {
        const b = await readBytes(GF, 2);
        if ((b[0] | (b[1] << 8)) >= min) return;
        await sleep(50);
    }
}

/* =================== renderer validation (paused steps) ===================
 * Mesen's endFrame-callback state export shows the running counters ~50
 * cycles ahead of the cycle count in real-time runs, so the renderer phase
 * is validated on FRESH getState() reads at paused frame boundaries:
 *  - pause, arm a write-stream recorder (absolute cycle counts, CHR),
 *  - read the full APU state (fresh Lua call),
 *  - step one PPU frame, read the fresh state again (12 frames),
 *  - render the recorded writes from the first state and compare every
 *    field at the exact cycle of each fresh read. */
const STATE_LUA = `
local s = emu.getState()
local function g(k, d) local v = s[k]; if v == nil then return d end; return v end
local b = {g('cpu.cycleCount', 0), g('apu.square1.realPeriod', 0), g('apu.square1.duty', 0), g('apu.square1.envelope.volume', 0), g('apu.square1.envelope.constantVolume', false) and 1 or 0,
  g('apu.square1.envelope.lengthCounter.counter', 0), g('apu.square1.envelope.lengthCounter.enabled', false) and 1 or 0, g('apu.square1.envelope.lengthCounter.halt', false) and 1 or 0,
  g('apu.square1.dutyPos', 0), g('apu.square1.timer.period', 0), g('apu.square1.timer.timer', 0),
  g('apu.square2.realPeriod', 0), g('apu.square2.duty', 0), g('apu.square2.envelope.volume', 0), g('apu.square2.envelope.constantVolume', false) and 1 or 0,
  g('apu.square2.envelope.lengthCounter.counter', 0), g('apu.square2.envelope.lengthCounter.enabled', false) and 1 or 0, g('apu.square2.envelope.lengthCounter.halt', false) and 1 or 0,
  g('apu.square2.dutyPos', 0), g('apu.square2.timer.period', 0), g('apu.square2.timer.timer', 0),
  g('apu.triangle.timer.period', 0), g('apu.triangle.timer.timer', 0), g('apu.triangle.sequencePosition', 0), g('apu.triangle.linearCounter', 0),
  g('apu.triangle.linearControlFlag', false) and 1 or 0, g('apu.triangle.lengthCounter.counter', 0), g('apu.triangle.lengthCounter.enabled', false) and 1 or 0,
  g('apu.noise.timer.period', 0), g('apu.noise.timer.timer', 0), g('apu.noise.modeFlag', false) and 1 or 0, g('apu.noise.shiftRegister', 0),
  g('apu.noise.envelope.volume', 0), g('apu.noise.envelope.constantVolume', false) and 1 or 0, g('apu.noise.envelope.lengthCounter.counter', 0),
  g('apu.noise.envelope.lengthCounter.enabled', false) and 1 or 0, g('apu.square1.sweepEnabled', false) and 1 or 0, g('apu.square2.sweepEnabled', false) and 1 or 0}
emu.log('STATE ' .. table.concat(b, ','))
`;
function parseFreshState(txt) {
    const m = /STATE (\d+(?:,\d+)*)/.exec(txt);
    if (!m) throw new Error('no STATE: ' + txt.slice(0, 160));
    const b = m[1].split(',').map(Number);
    return {
        cc: b[0],
        p1: { realPeriod: b[1], duty: b[2], vol: b[3], cvol: b[4], len: b[5], en: b[6], halt: b[7], pos: b[8], tper: b[9], timer: b[10] },
        p2: { realPeriod: b[11], duty: b[12], vol: b[13], cvol: b[14], len: b[15], en: b[16], halt: b[17], pos: b[18], tper: b[19], timer: b[20] },
        tri: { tper: b[21], timer: b[22], pos: b[23], lin: b[24], lctrl: b[25], len: b[26], en: b[27] },
        nz: { tper: b[28], timer: b[29], mode: b[30], shift: b[31], vol: b[32], cvol: b[33], len: b[34], en: b[35] },
        sweep: [b[36], b[37]],
    };
}
const recLua = `
local MAXREC = ${STREAM_MAX}
local rec = 0
local function c8(off, v) emu.write(off, math.floor(v) % 256, emu.memType.nesChrRam) end
for i = 0, 15 do c8(${CHR_HDR} + i, 0) end
c8(${CHR_HDR}, 0x54)
emu.addMemoryCallback(function(addr, value)
  if not (addr <= 0x4013 or addr == 0x4015 or addr == 0x4017) then return end
  if rec >= MAXREC then return end
  local c = emu.getCpuCycleCount()
  local o = rec * 10
  c8(o, c % 256); c8(o+1, math.floor(c/256) % 256); c8(o+2, math.floor(c/65536) % 256); c8(o+3, math.floor(c/16777216) % 256)
  c8(o+4, addr); c8(o+5, value)
  rec = rec + 1
  c8(${CHR_HDR} + 2, rec % 256); c8(${CHR_HDR} + 3, math.floor(rec/256) % 256)
end, emu.callbackType.write, 0x4000, 0x4017, emu.cpuType.nes)
emu.log('renderer-validation write recorder armed')
`;
async function rendererValidation() {
    console.log('\n--- renderer validation: paused frame steps, fresh Mesen APU state ---');
    await callTool('mesen_load_rom', { filepath: ROM });
    await callTool('mesen_playback', { action: 'resume' });
    await waitGf(30);
    /* wait until the boot CHR plan has finished draining (sprite CHR $0000 is
     * the scratch buffer); the title music is active by then */
    if (UPA) {
        for (let i = 0; i < 240; i++) {
            const b = await readBytes(UPA, 1);
            if (!b[0]) break;
            await sleep(50);
        }
        await sleep(300);
    } else await sleep(1500);
    await callTool('mesen_playback', { action: 'pause' });
    await sleep(350);
    let last = -1;
    for (let i = 0; i < 20; i++) {
        const st = await callTool('mesen_get_status');
        const m = /frame=(\d+)/.exec(st);
        if (m && Number(m[1]) === last) break;
        last = m ? Number(m[1]) : -1;
        await sleep(120);
    }
    const sid = (await callTool('mesen_run_lua_script', { code: recLua, waitMs: 80, persistent: true }));
    const states = [];
    const FRAMES = 12;
    for (let i = 0; i <= FRAMES; i++) {
        if (i > 0) await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
        states.push(parseFreshState(await callTool('mesen_run_lua_script', { code: STATE_LUA, waitMs: 120 })));
    }
    const hdr = await readBytes(CHR_HDR, 8, 'NesChrRam');
    const count = Math.min(hdr[2] | (hdr[3] << 8), STREAM_MAX);
    const chr = await readBytes(0, count * 10, 'NesChrRam');
    const allWrites = [];
    for (let i = 0; i < count; i++) {
        const o = i * 10;
        allWrites.push([(chr[o] | (chr[o + 1] << 8) | (chr[o + 2] << 16) | (chr[o + 3] << 24)) >>> 0, chr[o + 4], chr[o + 5]]);
    }
    try { await callTool('mesen_remove_lua_script', { scriptId: /Script #(\d+)/.exec(sid)?.[1] }); } catch (e) {}
    await callTool('mesen_playback', { action: 'resume' });
    await sleep(150);
    const cc0 = states[0].cc;
    const writes = allWrites.map(([c, a, v]) => [((c - cc0) % 4294967296), a, v]).filter(w => w[0] < 1e9);
    const s0 = states[0];
    const header = {
        magic: 0x53, done: 0, count: writes.length, t0: cc0, gf: 0, mode: 1, step: 0, maxrec: STREAM_MAX, es: SNAP_ES, nsnap: states.length,
        p1: { ...s0.p1 }, p2: { ...s0.p2 },
        tri: { ...s0.tri, halt: 1 }, nz: { ...s0.nz, halt: 1 },
        sweep: s0.sweep,
    };
    const snapshots = states.map(s => ({
        d: ((s.cc - cc0) % 4294967296),
        p1: { pos: s.p1.pos, vol: s.p1.vol, len: s.p1.len, timer: s.p1.timer, realPeriod: s.p1.realPeriod, tper: s.p1.tper },
        p2: { pos: s.p2.pos, vol: s.p2.vol, len: s.p2.len, timer: s.p2.timer, realPeriod: s.p2.realPeriod, tper: s.p2.tper },
        tri: { pos: s.tri.pos, timer: s.tri.timer, tper: s.tri.tper, lin: s.tri.lin, len: s.tri.len },
        nz: { mode: s.nz.mode, shift: s.nz.shift, timer: s.nz.timer, tper: s.nz.tper, vol: s.nz.vol, len: s.nz.len },
    }));
    const cap = { header, writes, snapshots };
    const r = renderStream(cap);
    fs.writeFileSync(path.join(EVID, `renderer_validation_${TAG}.json`), JSON.stringify({
        tag: TAG, rom: ROM, frames: states.length, writes: writes.length, header, states, writes_list: writes, mismatches: r.snapshotMismatches,
    }, null, 1) + '\n');
    check('software 2A03 renderer timing validated against Mesen APU state (paused frame steps, fresh reads)',
        r.snapshotMismatches.length === 0 && r.snapshotsChecked === states.length && states.length >= 8,
        `${states.length - r.snapshotMismatches.length}/${states.length} frame states match (pulse dutyPos/timer/volume/length, triangle seq/timer/linear/length, noise shift/timer/mode/volume/length), ${writes.length} APU writes replayed` +
        (r.snapshotMismatches.length ? `; first mismatch cycle ${r.snapshotMismatches[0].cycle}: ${r.snapshotMismatches[0].diffs.slice(0, 3).join('; ')}` : ''));
    return { states: states.length, mismatches: r.snapshotMismatches.length, writes: writes.length };
}

/* ============================ title gate ============================ */
async function titleGate() {
    console.log('\n--- title_attract: real POKEY capture vs NES APU (per music step) ---');
    await callTool('mesen_load_rom', { filepath: ROM });
    await callTool('mesen_playback', { action: 'resume' });
    await waitGf(30);
    await writeBytes(RING, new Array(NE * ES).fill(0));
    collected.clear();
    const sid = await arm('title_attract');
    const okSpan = await collectUntil(() => {
        const l = listNow();
        return l.length > 1 && (l[l.length - 1].gf - l[0].gf) >= 850;
    }, 90000);
    await disarm(sid);
    await releaseButtons();
    const trace = listNow();
    fs.writeFileSync(path.join(EVID, `nes_apu_title_attract_${TAG}.json`),
        JSON.stringify({ scenario: 'title_attract', tag: TAG, rom: ROM, ring: { base: RING, ne: NE, es: ES },
            input_timeline: [], trace }, null, 1) + '\n');
    writeRef('title_attract');
    const { ref, conflicts, frames } = titleRef();
    let refPropOk = true, refPropDetail = '';
    for (const r of frames) {
        if (r.c[0] !== 1) continue;
        const active = (r.p[1] & 15) || (r.p[3] & 15) || (r.p[5] & 15) || (r.p[7] & 15);
        if (!active) continue;
        if (r.p[1] !== 0xA6 || r.p[3] !== 0xA4 || r.p[5] !== 0xA4 || (r.p[7] & 0xF0) !== 0xA0) {
            refPropOk = false; refPropDetail = `f${r.f} AUDC=${[r.p[1], r.p[3], r.p[5], r.p[7]].map(hx).join('/')}`; break;
        }
    }
    check('title reference: real capture active steps are AUDC $A6/$A4/$A4/$A0|vol (4 pure-tone voices)',
        refPropOk && conflicts.length === 0,
        refPropOk ? `333 step edges, 0 snapshot conflicts` : refPropDetail);
    let start = 0;
    for (let i = 1; i < trace.length; i++) if (trace[i].music !== trace[0].music) { start = i; break; }
    const rows = [];
    const stepsSeen = new Set();
    let matched = 0, activeFrames = 0, audFail = 0, audExample = '';
    const chanFail = {};
    const bump = (ch, row) => { chanFail[ch] = (chanFail[ch] || 0) + 1; rows.push(row); };
    for (let i = start; i < trace.length; i++) {
        const e = trace[i];
        if (e.mode !== 1) continue;
        const rr = ref.get(e.music);
        if (!rr) continue;
        matched++;
        stepsSeen.add(e.music);
        const p = rr.p;
        const v1 = p[1] & 15, v2 = p[3] & 15, v3 = p[5] & 15, v4 = p[7] & 15;
        const active = (v1 | v2 | v3 | v4) !== 0;
        const pokey = `f${rr.f} step${e.music} AUDF/AUDC1-4=${hx(p[0])}/${hx(p[1])} ${hx(p[2])}/${hx(p[3])} ${hx(p[4])}/${hx(p[5])} ${hx(p[6])}/${hx(p[7])}`;
        const base = { gf: e.gf, atari_frame: rr.f, step: e.music, pokey };
        if (!active) {
            if (e.p1vol !== 0) bump('pulse1', { ...base, channel: 'pulse1', expected_pokey: pokey, actual_apu: `vol=${e.p1vol}`, conversion: 'AUDC4 vol 0 -> pulse1 volume 0' });
            if (e.p2vol !== 0) bump('pulse2', { ...base, channel: 'pulse2', expected_pokey: pokey, actual_apu: `vol=${e.p2vol}`, conversion: 'AUDC3 vol 0 -> pulse2 volume 0' });
            if (e.nzvol !== 0) bump('noise', { ...base, channel: 'noise', expected_pokey: pokey, actual_apu: `vol=${e.nzvol}`, conversion: 'silent block -> noise volume 0' });
            if (e.trilc !== 0) bump('triangle', { ...base, channel: 'triangle', expected_pokey: pokey, actual_apu: `lc=${e.trilc}`, conversion: 'silent block -> triangle disabled (AUDC1=0)' });
            continue;
        }
        activeFrames++;
        /* AUDIBLE check: the real APU must have every expected voice on:
         * channel enabled, length counter loaded (halt freezes it), volume
         * register non-zero (plus the triangle counter).  This is what the
         * old register-image gate did not look at - the noise length counter
         * was 0, so the bass/shot/boom were silent.  Round 3: the title bass
         * is on pulse 1 (clean 50% square), voice 3 on pulse 2, voice 1 on
         * the triangle; voice 2 is folded, the noise channel must stay silent. */
        const audibleOk = e.p1en && e.p2en && e.p1halt && e.p2halt && e.trihalt &&
            e.p1len > 0 && e.p2len > 0 && e.trilc > 0 && e.tril > 0 && e.nzvol === 0;
        if (!audibleOk) {
            audFail++;
            if (!audExample) audExample = `gf ${e.gf} step ${e.music}: p1(len=${e.p1len},en=${e.p1en},vol=${e.p1vol}) p2(len=${e.p2len},en=${e.p2en},vol=${e.p2vol}) noise(len=${e.nzlen},en=${e.nzen},vol=${e.nzvol}) tri(len=${e.trilc},lin=${e.tril},halt=${e.trihalt})`;
        }
        /* round-3 mapping: POKEY voice 4 (bass) -> pulse 1; voice 3 -> pulse 2;
         * voice 1 -> triangle; voice 2 folded; noise silent. */
        const expP1p = pulsePeriod(p[6]), expP1v = vol6(v4);
        const expP2p = pulsePeriod(p[4]), expP2v = vol6(v3);
        const expTrip = triPeriod(p[0]);
        if (e.p1vol !== expP1v || (expP1v && e.p1 !== expP1p))
            bump('pulse1', { ...base, channel: 'pulse1', expected_pokey: pokey, actual_apu: `period=${e.p1} vol=${e.p1vol}`, conversion: `bass AUDF4=${hx(p[6])} (${pokeyTone(p[6]).toFixed(1)} Hz) -> pulse period ${expP1p}; AUDC4 vol ${v4} * 15/6 -> ${expP1v} (clean square, not noise)` });
        if (e.p2vol !== expP2v || (expP2v && e.p2 !== expP2p))
            bump('pulse2', { ...base, channel: 'pulse2', expected_pokey: pokey, actual_apu: `period=${e.p2} vol=${e.p2vol}`, conversion: `AUDF3=${hx(p[4])} -> pulse period ${expP2p}; AUDC3 vol ${v3} * 15/6 -> ${expP2v}` });
        if (e.nzvol !== 0)
            bump('noise', { ...base, channel: 'noise', expected_pokey: pokey, actual_apu: `vol=${e.nzvol}`, conversion: 'title bass no longer on noise: noise channel must stay silent' });
        if (e.tri !== expTrip || e.tril !== 127 || e.trilc === 0)
            bump('triangle', { ...base, channel: 'triangle', expected_pokey: pokey, actual_apu: `period=${e.tri} lin=${e.tril} lc=${e.trilc}`, conversion: `AUDF1=${hx(p[0])} -> triangle period ${expTrip}; AUDC1 vol ${v1} fixed full level; $4008=$FF/$400B length 31 sustain` });
    }
    const activeSteps = [...stepsSeen].filter(s => s < 0x80).length;
    const silentSteps = [...stepsSeen].filter(s => s >= 0x80).length;
    check('title tune vs real POKEY capture: bass/voice3/voice1 periods+volumes on pulse1/pulse2/triangle, noise silent, mute blocks match',
        okSpan && matched > 700 && activeSteps === 128 && silentSteps === 128 && rows.length === 0,
        `${matched} frames compared, ${rows.length} mismatches, steps seen active=${activeSteps} silent=${silentSteps} (want 128/128)`);
    check('title audibility (real APU state): pulse1 (bass), pulse2, triangle enabled with length counters loaded and volumes > 0 on every active frame; noise silent',
        audFail === 0 && activeFrames >= 350 && audExample === '',
        `${activeFrames} active frames checked, ${audFail} frames with a silent expected voice` + (audExample ? `; first: ${audExample}` : ''));
    console.log('      title mismatches by channel:', JSON.stringify(chanFail));
    fs.writeFileSync(path.join(EVID, `mismatch_title_attract_${TAG}.json`),
        JSON.stringify({ scenario: 'title_attract', tag: TAG, frames_compared: matched,
            steps_active: activeSteps, steps_silent: silentSteps, mismatches: rows.length,
            by_channel: chanFail, active_frames_audibility_checked: activeFrames, audibility_failures: audFail, rows }, null, 1) + '\n');
    return { matched, rows: rows.length, traceFrames: trace.length, dropped: traceDrops(trace), activeFrames, audFail };
}
function traceDrops(trace) {
    let d = 0;
    for (let i = 1; i < trace.length; i++) if (trace[i].gf !== trace[i - 1].gf + 1) d++;
    return d;
}

/* ====== title bass tonality (round 3) ======
 * The round-2 ROM put the title bass on the noise channel in 93-step short
 * mode; the user rejected that timbre ("some sort of noise"; it should be a
 * regular periodic tone).  The round-3 mapping puts the bass on pulse 1 as a
 * 50% square.  Tonality is measured on the rendered real write stream:
 *   - identify the bass channel: the old mapping drives the noise channel in
 *     short mode (noise volume > 0), the new one drives pulse 1 (noise silent);
 *   - every interval between that channel's own register writes is a
 *     constant pitch+volume segment; the pitch is the POKEY AUDF pitch that
 *     the register image encodes (pulse period / short-noise timer);
 *   - fit harmonics 1..6 of that pitch (least squares, Hann window, DC in the
 *     model but NOT counted as harmonic energy) and take HNR = harmonic
 *     energy / residual energy in dB.
 * Reference values (44.1 kHz render, 50 ms steps): ideal 50% square ~+11 dB,
 * triangle ~+25 dB, the old short-noise bass ~ -2 dB.  The check needs a
 * median > +5 dB, so the old noise-bass mapping FAILS it.
 * Segmenting by writes keeps the pitch/volume schedule exactly as the ROM
 * emitted it (no dependence on the driver's C tables). */
function titleBassTonality(cap, render) {
    const h = cap.header;
    const noiseBass = (h.nz.vol > 0) || cap.writes.some(w => w[1] === 0x0c && (w[2] & 15) > 0) ||
        cap.writes.some(w => w[1] === 0x0e && (w[2] & 0x80));
    const channel = noiseBass ? 'noise (old short-mode bass mapping)' : 'pulse1';
    const st = noiseBass
        ? { vol: h.nz.vol, idx: NOISE_PERIOD.indexOf(h.nz.tper + 1), mode: h.nz.mode, en: h.nz.en }
        : { period: h.p1.realPeriod, vol: h.p1.vol, en: h.p1.en };
    const isBassWrite = a => noiseBass ? (a === 0x0c || a === 0x0e || a === 0x0f || a === 0x15)
        : (a === 0x00 || a === 0x02 || a === 0x03 || a === 0x15);
    const bassPitch = () => noiseBass
        ? (st.mode ? CPU_HZ / (93 * (NOISE_PERIOD[st.idx] || 1)) : CPU_HZ / (32767 * (NOISE_PERIOD[st.idx] || 1)))
        : CPU_HZ / (16 * (st.period + 1));
    const applyBass = (a, v) => {
        if (noiseBass) {
            if (a === 0x0c) st.vol = v & 15;
            else if (a === 0x0e) { st.mode = (v >> 7) & 1; st.idx = v & 15; }
            else if (a === 0x15) st.en = (v >> 3) & 1;
        } else {
            if (a === 0x00) st.vol = v & 15;
            else if (a === 0x02) st.period = (st.period & 0x700) | v;
            else if (a === 0x03) st.period = (st.period & 0xFF) | ((v & 7) << 8);
            else if (a === 0x15) st.en = v & 1;
        }
    };
    const chan = render.chans[noiseBass ? 3 : 0];
    const HARM = 6;
    function hnr(x, f) {
        const N = x.length;
        if (N < 400) return null;
        const w = new Float64Array(N);
        for (let i = 0; i < N; i++) w[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (N - 1));
        const ncol = 1 + 2 * HARM;
        const cols = [new Float64Array(N)];
        for (let i = 0; i < N; i++) cols[0][i] = w[i];
        for (let k = 1; k <= HARM; k++) {
            const c = new Float64Array(N), s = new Float64Array(N);
            const om = 2 * Math.PI * k * f / SAMPLE_RATE;
            for (let i = 0; i < N; i++) { c[i] = w[i] * Math.cos(om * i); s[i] = w[i] * Math.sin(om * i); }
            cols.push(c, s);
        }
        /* normal equations (small): A[j][k] = sum cols[j]*cols[k] */
        const A = Array.from({ length: ncol }, () => new Float64Array(ncol + 1));
        for (let j = 0; j < ncol; j++)
            for (let k = j; k < ncol; k++) {
                let s = 0; for (let i = 0; i < N; i++) s += cols[j][i] * cols[k][i];
                A[j][k] = s; A[k][j] = s;
            }
        for (let j = 0; j < ncol; j++) {
            let s = 0; for (let i = 0; i < N; i++) s += cols[j][i] * x[i];
            A[j][ncol] = s;
        }
        /* Gaussian elimination with partial pivoting */
        for (let c = 0; c < ncol; c++) {
            let piv = c;
            for (let r = c + 1; r < ncol; r++) if (Math.abs(A[r][c]) > Math.abs(A[piv][c])) piv = r;
            if (Math.abs(A[piv][c]) < 1e-12) return null;
            if (piv !== c) { const t = A[c]; A[c] = A[piv]; A[piv] = t; }
            for (let r = c + 1; r < ncol; r++) {
                const fct = A[r][c] / A[c][c];
                for (let k = c; k <= ncol; k++) A[r][k] -= fct * A[c][k];
            }
        }
        const coef = new Float64Array(ncol);
        for (let c = ncol - 1; c >= 0; c--) {
            let s = A[c][ncol];
            for (let k = c + 1; k < ncol; k++) s -= A[c][k] * coef[k];
            coef[c] = s / A[c][c];
        }
        /* windowed fit energy per component = coef_j^2 * ||cols_j||^2 (columns non-orthogonal;
         * harmonic energy is measured as fit(x) energy minus its DC (coef[0]*cols[0]) part) */
        /* build fit and residual directly */
        const fit = new Float64Array(N);
        for (let j = 0; j < ncol; j++) if (coef[j]) for (let i = 0; i < N; i++) fit[i] += coef[j] * cols[j][i];
        let fitE = 0, dcE = 0, resE = 0;
        for (let i = 0; i < N; i++) {
            const y = x[i] * w[i];
            fitE += fit[i] * fit[i]; resE += (y - fit[i]) * (y - fit[i]);
            dcE += (coef[0] * w[i]) * (coef[0] * w[i]);
        }
        const harE = Math.max(fitE - dcE, 1e-30);
        return 10 * Math.log10(harE / Math.max(resE, 1e-30));
    }
    const wEnd = cap.writes.length ? cap.writes[cap.writes.length - 1][0] : 0;
    const end = Math.min(wEnd ? wEnd : render.nSamples * CPU_HZ / SAMPLE_RATE, render.nSamples * CPU_HZ / SAMPLE_RATE);
    const segs = [];
    let last = 0;
    const close = d => {
        if (d <= last) return;
        if (st.en && st.vol > 0) {
            const s0 = Math.floor(last * SAMPLE_RATE / CPU_HZ), s1 = Math.floor(d * SAMPLE_RATE / CPU_HZ);
            const trim = Math.floor(0.002 * SAMPLE_RATE);
            if (s1 - s0 > trim * 2 + 600) segs.push({ t0: last, t1: d, pitch: bassPitch(), vol: st.vol, idx: noiseBass ? st.idx : 0, s0: s0 + trim, s1: s1 - trim });
        }
        last = d;
    };
    for (const [d, a, v] of cap.writes) {
        if (!isBassWrite(a)) continue;
        close(d);
        applyBass(a, v);
    }
    close(Math.max(last, end));
    const vals = [];
    for (const sg of segs) {
        const x = chan.subarray(sg.s0, Math.min(sg.s1, chan.length));
        const v = hnr(x, sg.pitch);
        if (v !== null) vals.push({ pitch: sg.pitch, vol: sg.vol, hz: (sg.t1 - sg.t0) * SAMPLE_RATE / CPU_HZ / SAMPLE_RATE * 1000, hnr: v });
    }
    vals.sort((a, b) => a.hnr - b.hnr);
    const med = vals.length ? vals[Math.floor(vals.length / 2)].hnr : -99;
    const worst = vals.length ? vals[0] : null;
    return { channel, noiseBass, segments: vals.length, hnrMedian: med, hnrMin: worst ? worst.hnr : -99,
        hnrMax: vals.length ? vals[vals.length - 1].hnr : -99, worst, vals: vals.map(v => ({ pitchHz: v.pitch, vol: v.vol, ms: v.hz, hnr: v.hnr })) };
}

/* ====== title write-stream gate: retrigger + audible render ====== */
async function titleStreamGate() {
    console.log('\n--- title_attract: real APU register-write stream (retrigger + audible render) ---');
    await writeBytes(CHR_HDR, new Array(128).fill(0), 'NesChrRam');
    const sid = await armStream('title', true);
    const tEnd = Date.now() + 30000;
    let hdr = null, seenAt = 0;
    while (Date.now() < tEnd) {
        await sleep(250);
        hdr = await readBytes(CHR_HDR, 16, 'NesChrRam');
        if (hdr[0] === 0x53 && !seenAt) seenAt = Date.now();
        if (hdr[0] === 0x53 && (hdr[1] === 1 || (seenAt && Date.now() - seenAt > 7400))) break;
    }
    const cap = await readStream(true);
    await disarm(sid);
    fs.writeFileSync(path.join(EVID, `apu_stream_title_${TAG}.json`),
        JSON.stringify({ scenario: 'title_attract', tag: TAG, rom: ROM, header: cap.header, writes: cap.writes, snapshots: cap.snapshots }, null, 0) + '\n');
    const st = streamStats(cap);
    const render = renderStream(cap);
    const n = render.nSamples;
    const rmsCh = [0, 1, 2, 3].map(k => rms(render.chans[k]));
    wav16(render.samples, path.join(EVID, `audio_title_${TAG}.wav`));
    const filled = st.done === 1;
    console.log(`      stream: ${st.records} writes over ${st.frames.toFixed(1)} frames (${st.writesPerFrame.toFixed(2)} writes/frame), buffer full=${filled}, start step=${cap.header.step}`);
    console.log(`      pulse retriggers: $4003/$4007=${st.retrig}, while sounding=${st.soundingRetrig}, avoidable (same upper period bits)=${st.avoidable}, rate=${st.retriggerRate.toFixed(3)}/frame; triangle sustain writes=${st.triangleWrites}`);
    console.log(`      rendered ${n} samples (${(n / SAMPLE_RATE).toFixed(2)} s): RMS pulse1=${rmsCh[0].toFixed(3)} pulse2=${rmsCh[1].toFixed(3)} triangle=${rmsCh[2].toFixed(3)} noise=${rmsCh[3].toFixed(3)} mix=${rms(render.samples).toFixed(4)}; snapshots=${render.snapshotsChecked}`);
    const spanFrames = st.frames;
    check('title write stream: no avoidable pulse retrigger ($4003/$4007 only on upper-period changes / after silence)',
        spanFrames > 60 && st.avoidable === 0 && st.soundingRetrig <= Math.max(6, Math.ceil(spanFrames / 25)) && st.retriggerRate <= 0.04,
        `${st.soundingRetrig} retriggers while sounding in ${spanFrames.toFixed(1)} frames (${st.retriggerRate.toFixed(3)}/frame), ${st.avoidable} avoidable (round 3: the bass on pulse 1 crosses the 256-period boundary ~8 times per 250 frames - those upper-bit writes are unavoidable and all 0 avoidable); limit <= ${Math.max(6, Math.ceil(spanFrames / 25))}`);
    check('title write stream: no per-frame register churn (writes/frame <= 1.0, triangle not rewritten every frame)',
        st.writesPerFrame <= 1.0 && st.triangleWrites <= Math.max(4, Math.ceil(spanFrames / 20)),
        `${st.writesPerFrame.toFixed(2)} writes/frame, triangle ${st.triangleWrites} writes (${(st.triangleWrites / Math.max(1, spanFrames)).toFixed(2)}/frame)` +
        `; registers ${Object.entries(st.hist).sort((a, b) => Number(a[0]) - Number(b[0])).map(([k, v]) => '$' + (0x4000 + Number(k)).toString(16).toUpperCase() + ':' + v).join(' ')}`);
    check('title audible render (real APU write stream through the validated 2A03 renderer): pulse1 bass + pulse2 + triangle audible, noise silent',
        n > SAMPLE_RATE * 1.0 && rmsCh[0] > 1 && rmsCh[1] > 1 && rmsCh[2] > 1 && rmsCh[3] < 0.5,
        `RMS raw channel output: pulse1(bass)=${rmsCh[0].toFixed(2)} pulse2=${rmsCh[1].toFixed(2)} triangle=${rmsCh[2].toFixed(2)} noise=${rmsCh[3].toFixed(2)} (bass must NOT be noise); mixer RMS ${rms(render.samples).toFixed(4)}`);
    /* round-3 tonality gate: the rendered bass must be a harmonically
     * concentrated periodic tone; the round-2 short-noise bass FAILS. */
    const ton = titleBassTonality(cap, render);
    check('title bass tonality (rendered real write stream): periodic harmonic tone, not noise (HNR of harmonics 1..6 vs residual)',
        ton.segments >= 20 && ton.hnrMedian >= 5 && ton.hnrMin >= 1,
        `bass channel=${ton.channel}; ${ton.segments} constant-pitch/volume segments, HNR median ${ton.hnrMedian.toFixed(2)} dB, min ${ton.hnrMin.toFixed(2)} dB, max ${ton.hnrMax.toFixed(2)} dB` +
        (ton.worst ? ` (worst pitch ${ton.worst.pitch.toFixed(1)} Hz)` : '') + '; thresholds median >= 5 dB, min >= 1 dB; old short-noise bass is ~ -2 dB');
    fs.writeFileSync(path.join(EVID, `bass_tonality_title_${TAG}.json`),
        JSON.stringify({ scenario: 'title_attract', tag: TAG, rom: ROM, channel: ton.channel, noiseBass: ton.noiseBass,
            method: 'Hann-windowed least-squares fit of harmonics 1..6 of the POKEY pitch derived from the bass channel register writes; HNR = harmonic fit energy (DC excluded) / residual energy, dB; 2 ms trimmed per segment',
            segments: ton.segments, hnrMedian: ton.hnrMedian, hnrMin: ton.hnrMin, hnrMax: ton.hnrMax, vals: ton.vals }, null, 1) + '\n');
    fs.writeFileSync(path.join(EVID, `apu_render_title_${TAG}.json`),
        JSON.stringify({ scenario: 'title_attract', tag: TAG, stats: st, render: { samples: n, seconds: n / SAMPLE_RATE,
            rms: { pulse1: rmsCh[0], pulse2: rmsCh[1], triangle: rmsCh[2], noise: rmsCh[3], mix: rms(render.samples) } },
            tonality: { channel: ton.channel, segments: ton.segments, hnrMedian: ton.hnrMedian, hnrMin: ton.hnrMin },
            snapshotPhaseNote: 'live endFrame running-counter export lags the cycle count (~50 cycles/frame); renderer phase is validated by renderer_validation_*.json', wav: `audio_title_${TAG}.wav` }, null, 1) + '\n');
    return { stats: st, rms: rmsCh, samples: n, tonality: ton };
}

/* ============================ play gate ============================ */
async function playGate() {
    console.log('\n--- play_fire: real inputs, real POKEY capture reference vs NES APU ---');
    const atari = loadAtari('play_fire');
    const timeline = atari.meta.input_timeline ?? [];
    const total = timeline.reduce((a, s) => a + (s.frames ?? 1), 0);
    await callTool('mesen_load_rom', { filepath: ROM });
    await callTool('mesen_playback', { action: 'resume' });
    await waitGf(30);
    await writeBytes(RING, new Array(NE * ES).fill(0));
    await writeBytes(CHR_HDR, new Array(128).fill(0), 'NesChrRam');
    collected.clear();
    const sid = await arm('play_fire');
    const sidStream = await armStream('play', false);
    const okMain = await collectUntil(() => maxN() >= total + 90, 120000);
    const nBeforePlant = maxN();
    await writeBytes(ST + 0x45, [1, 1, 0]);   /* occupied: slot 0, slot 1 */
    await writeBytes(ST + 0x48, [5, 7, 0]);   /* type 5, type 7 */
    const okSupp = await collectUntil(() => maxN() >= nBeforePlant + 110, 40000);
    const cap = await readStream(false);
    await disarm(sid);
    await disarm(sidStream);
    await releaseButtons();
    const trace = listNow();
    fs.writeFileSync(path.join(EVID, `nes_apu_play_fire_${TAG}.json`),
        JSON.stringify({ scenario: 'play_fire', tag: TAG, rom: ROM, ring: { base: RING, ne: NE, es: ES },
            input_timeline: timeline, plant_at_n: nBeforePlant, trace }, null, 1) + '\n');
    fs.writeFileSync(path.join(EVID, `apu_stream_play_${TAG}.json`),
        JSON.stringify({ scenario: 'play_fire', tag: TAG, rom: ROM, header: cap.header, writes: cap.writes }, null, 0) + '\n');
    writeRef('play_fire'); writeRef('type7_window'); writeRef('p2_fire');
    const { sfx, pat3, pat4, phase4, frames } = playRef();
    const patOK = pat3.every(x => x !== null) && pat4.every(x => x !== null);
    check('play reference: real capture $14 phase/patterns for ch3/ch4 derived (all 16 entries filled)',
        phase4 !== null && patOK,
        `phase mod 64=${phase4}; ch3 pattern=${pat3.map(x => x === null ? '--' : hx(x)).join(' ')}; ch4=${pat4.map(x => x === null ? '--' : hx(x)).join(' ')}`);
    const firstPlay = trace.find(e => e.mode === 0);
    check('START -> INIT mute: first play frame all volumes 0, triangle off',
        !!firstPlay && firstPlay.p1vol === 0 && firstPlay.p2vol === 0 && firstPlay.nzvol === 0 && firstPlay.trilc === 0,
        firstPlay ? `gf ${firstPlay.gf}: p1=${firstPlay.p1vol} p2=${firstPlay.p2vol} nz=${firstPlay.nzvol} tri.lc=${firstPlay.trilc}` : 'no play frame');
    const ch4Period = pulsePeriod(0x60);
    const counters = new Set();
    let firstBoom = null, firstShot = null;
    for (const e of trace) {
        if (e.mode !== 0) continue;
        if (e.sfx84 && !firstShot) firstShot = e.gf;
        if (e.sfx85 && !firstBoom) firstBoom = e.gf;
        counters.add(`${e.sfx84},${e.sfx85}`);
    }
    function evalPlay(delta) {
        const rows = [], chanFail = {};
        let matched = 0, uncovered = 0, holdFrames = 0;
        let ch3Obs = 0, ch4Obs = 0, ch3Audible = 0, ch4Audible = 0;
        let audFrames = 0, audFail = 0, audExample = '';
        const bump = (ch, row) => { chanFail[ch] = (chanFail[ch] || 0) + 1; rows.push(row); };
        for (const e of trace) {
            if (e.mode !== 0) continue;
            if (e.ch3) ch3Obs++;
            if (e.ch4) ch4Obs++;
            const key = `${e.sfx84},${e.sfx85}`;
            const shotVars = sfx.shotMap.get(e.sfx84);
            const boomVars = sfx.boomMap.get(e.sfx85);
            const ch4Vol = e.ch4 ? (pat4[((e.gf + delta) >> 2) & 15] & 15) : 0;
            const ch3Vol = e.ch3 ? (pat3[(e.gf + delta) & 15] & 15) : 0;
            if (ch4Vol) ch4Audible++;
            if (ch3Vol) ch3Audible++;
            const noiseHold = (e.sfx84 === 0x1F || e.sfx85 === 0x20);
            if (!shotVars || !boomVars) { uncovered++; continue; }
            matched++;
            let ok = false, expDesc = '', actualDesc = '', expNzChosen = null;
            const combos = [];
            for (const sv of shotVars) for (const bv of boomVars) combos.push([sv, bv]);
            for (const [sv, bv] of combos) {
                const au1 = sv[0], ac1 = sv[1], au2 = bv[0], ac2 = bv[1];
                const boomVol = ac2 & 15, shotVol = ac1 & 15;
                let expNz;
                if (boomVol) { expNz = { vol: boomVol, period: NOISE_PERIOD[noiseRateIndex(pokeyNoiseRate(au2))] - 1, mode: 0, src: 'ch2 boom' }; }
                else if (shotVol) { expNz = { vol: shotVol, period: NOISE_PERIOD[noiseRateIndex(pokeyNoiseRate(au1))] - 1, mode: 0, src: 'ch1 shot' }; }
                else if (ch3Vol) { expNz = { vol: ch3Vol, period: NOISE_PERIOD[13] - 1, mode: 1, src: 'ch3 buzz' }; }
                else { expNz = { vol: 0, src: 'silent' }; }
                const nzOk = noiseHold ? true : (expNz.vol === 0
                    ? e.nzvol === 0
                    : (e.nzvol === expNz.vol && e.nz === expNz.period && e.nzmode === expNz.mode));
                const p1Ok = ch4Vol === 0 ? e.p1vol === 0 : (e.p1vol === ch4Vol && e.p1 === ch4Period);
                const p2Ok = e.p2vol === 0;
                const triOk = e.trilc === 0;
                if (nzOk && p1Ok && p2Ok && triOk) { ok = true; expNzChosen = expNz; break; }
                if (!expDesc) {
                    expDesc = `ch1 AUDC/AUDF=${hx(ac1)}/${hx(au1)} ch2 AUDC/AUDF=${hx(ac2)}/${hx(au2)} -> noise[${expNz.src}] vol ${expNz.vol}${expNz.vol ? ` period ${expNz.period} mode ${expNz.mode}` : ''}; ch4 pulse period ${ch4Period} vol ${ch4Vol}; pulse2 vol 0; triangle off`;
                    actualDesc = `noise period=${e.nz} vol=${e.nzvol} short=${e.nzmode}; p1 period=${e.p1} vol=${e.p1vol}; p2 vol=${e.p2vol}; tri.lc=${e.trilc}`;
                }
            }
            if (!ok) {
                const p1ok = ch4Vol === 0 ? e.p1vol === 0 : (e.p1vol === ch4Vol && e.p1 === ch4Period);
                if (noiseHold && p1ok && e.p2vol === 0 && e.trilc === 0) holdFrames++;
                else {
                    const sv = shotVars[0], bv = boomVars[0];
                    const pokey = `ch1 ${hx(sv[1])}/${hx(sv[0])} ch2 ${hx(bv[1])}/${hx(bv[0])} (capture counter ${e.sfx84}/${e.sfx85})`;
                    const row = { gf: e.gf, n: e.n, atari_state_key: key, channel: 'noise+pulse1',
                        expected_pokey: pokey, actual_apu: actualDesc, conversion: expDesc,
                        flags: { ch3: e.ch3, ch4: e.ch4, noiseHold } };
                    bump('noise', row);
                }
                continue;
            }
            /* AUDIBILITY on the real APU state: whenever the expected
             * conversion has the noise or the pulse-1 ch4 tone non-zero, the
             * channel must actually be enabled with a loaded length counter
             * (volume register alone is not audible on the 2A03). */
            const wantNz = expNzChosen && expNzChosen.vol > 0;
            audFrames++;
            const nzAudible = e.nzen && e.nzlen > 0 && e.nzconst;
            const p1Audible = e.p1en && e.p1len > 0;
            if ((wantNz && !nzAudible) || (ch4Vol > 0 && !p1Audible)) {
                audFail++;
                if (!audExample) audExample = `gf ${e.gf}: expected ${wantNz ? `noise vol ${expNzChosen.vol}` : ''}${wantNz && ch4Vol ? '+' : ''}${ch4Vol ? ` ch4 pulse1 vol ${ch4Vol}` : ''}; real state noise(len=${e.nzlen},en=${e.nzen},vol=${e.nzvol}) pulse1(len=${e.p1len},en=${e.p1en},vol=${e.p1vol})`;
            }
        }
        return { delta, rows, chanFail, matched, uncovered, holdFrames, ch3Obs, ch4Obs, ch3Audible, ch4Audible, audFrames, audFail, audExample };
    }
    let best = null;
    for (let d = 0; d < 64; d += 2) {
        const r = evalPlay(d);
        if (!best || r.rows.length < best.rows.length) best = r;
    }
    const { rows, chanFail, matched, uncovered, holdFrames, ch3Obs, ch4Obs, ch3Audible, ch4Audible, audFrames, audFail, audExample } = best;
    check('play SFX/tone vs real POKEY capture: shot, boom, ch3/ch4 patterns, priority, periods, volumes',
        okMain && matched > 700 && rows.length === 0 && uncovered === 0,
        `${matched} play frames compared vs captured register variants, ${rows.length} mismatches, ${uncovered} uncovered states, ` +
        `${counters.size} distinct (sfx84,sfx85) states, ${holdFrames} history-hold re-arm frames; ` +
        `phase delta=${best.delta} (mod 64); first shot gf=${firstShot}, first boom gf=${firstBoom}`);
    check('play audibility (real APU state): noise and ch4-pulse voices enabled with length counters loaded whenever expected non-zero',
        audFrames > 50 && audFail === 0 && audExample === '',
        `${audFrames} frames with a noise/ch4 voice expected, ${audFail} frames with the channel silent (length counter 0 or disabled)` + (audExample ? `; first: ${audExample}` : ''));
    check('ch3/ch4 supplement: planted type-5/type-7 presence observed (real-capture patterns checked)',
        okSupp && ch3Obs > 0 && ch4Obs > 0 && ch3Audible > 0 && ch4Audible > 0,
        `ch3 flag frames=${ch3Obs} (vol>0=${ch3Audible}), ch4 flag frames=${ch4Obs} (vol>0=${ch4Audible}), plant at n=${nBeforePlant}`);
    console.log('      play mismatches by channel:', JSON.stringify(chanFail));
    console.log(`      play trace: ${trace.length} game frames, gf ${trace[0] ? trace[0].gf : '-'}..${trace[trace.length - 1] ? trace[trace.length - 1].gf : '-'}, consecutive-gf gaps=${traceDrops(trace)}`);
    fs.writeFileSync(path.join(EVID, `mismatch_play_fire_${TAG}.json`),
        JSON.stringify({ scenario: 'play_fire', tag: TAG, frames_compared: matched,
            uncovered_states: uncovered, mismatches: rows.length, by_channel: chanFail,
            states_seen: [...counters], first_shot_gf: firstShot, first_boom_gf: firstBoom,
            ch3_flag_frames: ch3Obs, ch4_flag_frames: ch4Obs, phase_mod64: phase4,
            phase_delta: best.delta, history_hold_frames: holdFrames,
            audibility_frames_checked: audFrames, audibility_failures: audFail, aud_failure_example: audExample,
            pat3, pat4, rows }, null, 1) + '\n');
    /* audible render of the play stream (real APU writes) */
    const st = streamStats(cap);
    const render = renderStream(cap);
    const n = render.nSamples;
    const rmsCh = [0, 1, 2, 3].map(k => rms(render.chans[k]));
    wav16(render.samples, path.join(EVID, `audio_play_${TAG}.wav`));
    let noiseOn = 0;
    for (let i = 0; i < n; i++) if (render.chans[3][i] !== 0) noiseOn++;
    console.log(`      play stream: ${st.records} writes over ${st.frames.toFixed(1)} frames (${st.writesPerFrame.toFixed(2)}/frame), buffer full=${cap.header.done === 1}, start nz.len=${cap.header.nz.len}; noise control writes=${st.hist[0x0c] || 0}, noise period writes=${st.hist[0x0e] || 0}`);
    console.log(`      rendered ${n} samples (${(n / SAMPLE_RATE).toFixed(2)} s): RMS pulse1=${rmsCh[0].toFixed(3)} pulse2=${rmsCh[1].toFixed(3)} triangle(DC hold)=${rmsCh[2].toFixed(3)} noise=${rmsCh[3].toFixed(3)} mix=${rms(render.samples).toFixed(4)}; noise non-zero samples=${noiseOn}`);
    check('play audible render (real APU write stream through the validated 2A03 renderer): noise SFX audible',
        cap.header.nz.len > 0 && (st.hist[0x0c] || 0) > 10 && rmsCh[3] > 0.5 && noiseOn > 1000,
        `noise channel RMS=${rmsCh[3].toFixed(2)} over ${noiseOn} non-zero samples of ${n}; ${st.hist[0x0c] || 0} $400C volume writes, ${st.hist[0x0e] || 0} $400E period writes; header noise length=${cap.header.nz.len}`);
    fs.writeFileSync(path.join(EVID, `apu_render_play_${TAG}.json`),
        JSON.stringify({ scenario: 'play_fire', tag: TAG, stats: st, render: { samples: n, seconds: n / SAMPLE_RATE,
            noiseNonZeroSamples: noiseOn, rms: { pulse1: rmsCh[0], pulse2: rmsCh[1], triangleDcHold: rmsCh[2], noise: rmsCh[3], mix: rms(render.samples) } },
            wav: `audio_play_${TAG}.wav` }, null, 1) + '\n');
    return { matched, rows: rows.length, uncovered, traceFrames: trace.length, ch3Obs, ch4Obs, holdFrames, audFrames, audFail, stream: st, rms: rmsCh };
}

/* ============================ main ============================ */
await init();
const sha = crypto.createHash('sha256').update(fs.readFileSync(ROM)).digest('hex').toUpperCase();
console.log(`NES sound gate: ROM=${ROM} SHA256=${sha} tag=${TAG} ring=$${RING.toString(16)} NE=${NE} ES=${ES}`);
let valid, title, titleStream, play;
try {
    valid = await rendererValidation();
    title = await titleGate();
    titleStream = await titleStreamGate();
    play = await playGate();
} catch (e) {
    console.error('SOUND GATE ERROR:', e && e.stack || e);
    process.exit(2);
}
let encDetail = '';
try {
    const snap = await callTool('mesen_run_lua_script', {
        code: `local s = emu.getState()
emu.log('d1=' .. tostring(s['apu.square1.duty']) .. ',c1=' .. tostring(s['apu.square1.envelope.constantVolume']) ..
       ',d2=' .. tostring(s['apu.square2.duty']) .. ',c2=' .. tostring(s['apu.square2.envelope.constantVolume']) .. ',nlen=' .. tostring(s['apu.noise.envelope.lengthCounter.counter']))`,
        waitMs: 500,
    });
    const sm = /d1=(\d),c1=(\w+),d2=(\d),c2=(\w+),nlen=(\d+)/.exec(snap);
    encDetail = sm ? `duty1=${sm[1]} const1=${sm[2]} duty2=${sm[3]} const2=${sm[4]} noiseLen=${sm[5]}` : String(snap).slice(0, 120);
    check('pulse control encoding (50% duty, constant volume) on real APU state',
        !!sm && sm[1] === '2' && sm[2] === 'true' && sm[3] === '2' && sm[4] === 'true', encDetail);
} catch (e) { check('pulse control encoding', false, String(e).slice(0, 120)); }

const summary = {
    rom: ROM, sha256: sha, tag: TAG, ring: { base: RING, ne: NE, es: ES },
    renderer_validation: valid, title, titleStream, play,
    results: results.map(r => ({ name: r.name, ok: r.ok, detail: r.detail })),
};
fs.writeFileSync(path.join(EVID, `sound_gate_summary_${TAG}.json`), JSON.stringify(summary, null, 1) + '\n');
const failed = results.filter(r => !r.ok);
console.log(failed.length ? `SOUND FAIL (${failed.length})` : 'SOUND PASS');
process.exit(failed.length ? 1 : 0);
