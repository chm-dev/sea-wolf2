/*
 * nes_title_fams.mjs - title boat/wake art-family animation (MesenCE-MCP).
 *
 * The Atari title screen rewrites the 7-cell top+bottom block of each of the
 * three scrolling row-pairs (visible rows 6-11) to one of four boat/wake
 * glyph families.  The event frames and family ids are the 25 screen-RAM
 * rewrite events of tests/data/atari_trace_attract_timeout.json (source:
 * lead_probe_out/title_anim_schedule.json; family code sets in
 * tools/gen_nes_titlefams.py).  This test steps the title frame by frame and
 * checks, at every event, the runtime family state (title_fam), the sprite
 * descriptor count and the first descriptor tile of each boat (absolute CHR
 * tile: family A 15..33, B/C/D at the shared tile area starting at 186).
 *
 * Usage: MESEN_MCP_URL=http://127.0.0.1:9100/mcp node tests/nes_title_fams.mjs [maxFrame]
 * maxFrame defaults to 1300 (events through frame 1158, all four families).
 */
import path from 'node:path';
import { init, callTool, readBytes, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';

const maxFrame = parseInt(process.argv[2] || '1300', 10);
const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const SYM = symbolsFromNoi(path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi'));
const S = n => requireSymbol(SYM, n);
const TF = S('tf_frame'), FAM = S('title_fam'), CNT = S('title_desc_count'), DESC = S('title_desc_ram');
const BOATX = S('title_boat_x');
/* art extent per family (A from gfx_title_boats.c, B/C/D from gfx_titlefams.c) */
const AMIN = [[6, 6, 0], [6, 6, 0], [6, 6, 0], [6, 6, 0]];
const AMAX = [[50, 50, 44], [44, 44, 38], [31, 31, 25], [31, 31, 25]];
/* expected title_boat_x at selected frames (Atari trace S deltas, 1/5 px) */
const POSX = {
  100: [-40, 33, 214], 117: [-53, 19, 228], 280: [78, -47, 262],
  300: [94, -31, 230], 541: [-39, 163, -45], 600: [8, 209, 49],
  1000: [252, -16, 60], 2000: [-53, 240, -45], 3000: [0, 145, -45],
  4000: [254, 256, 70]
};
async function readBoatX() {
  const b = await readBytes(BOATX, 6);
  return [0, 1, 2].map(i => { const v = b[i * 2] | (b[i * 2 + 1] << 8); return v >= 0x8000 ? v - 0x10000 : v; });
}

/* sorted Atari screen-RAM rewrite events: [frame, pair 0..2, family id]
 * family ids: 0=A (f1 art), 1=B, 2=C, 3=D */
const EVENTS = [
  [117, 0, 1], [274, 1, 1], [280, 2, 2], [524, 0, 0], [541, 2, 3],
  [749, 2, 0], [978, 1, 3], [1158, 2, 2], [1381, 2, 1], [1699, 0, 2],
  [1980, 1, 1], [2017, 0, 0], [2136, 2, 0], [2612, 1, 3], [2862, 1, 1],
  [3065, 2, 3], [3324, 0, 1], [3336, 1, 0], [3362, 2, 0], [3558, 2, 2],
  [3721, 0, 3], [3760, 2, 1], [4059, 0, 1], [4065, 1, 1], [4168, 2, 0]
];
const COUNTS = { 0: [13, 13, 12], 1: [11, 11, 10], 2: [7, 7, 8], 3: [8, 8, 7] };
const FIRST = { 0: [15, 15, 26], 1: [186, 186, 196], 2: [203, 203, 210], 3: [217, 217, 224] };

const results = [];
function check(name, ok, detail) {
  results.push({ name, ok, detail });
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`);
}

await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await sleep(200);
await callTool('mesen_playback', { action: 'pause' });
await sleep(200);

let started = false;
let frame = 0;
let prevFam = null;
let expFam = [0, 0, 0];
let firstDescriptorOk = true;
let descDetail = '';
let eventCount = 0;
let nextEvent = 0;

while (frame < maxFrame) {
  await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
  const tfB = await readBytes(TF, 2);
  const nf = tfB[0] | (tfB[1] << 8);
  let xbCache = null;
  const boatX = async () => (xbCache ??= await readBoatX());
  if (!started && nf > 0) {
    started = true;
    check('title animation starts (tf_frame=1)', nf === 1, `tf_frame=${nf}`);
    // family A descriptors must be loaded at the first title frame
    for (let b = 0; b < 3; b++) {
      const d = await readBytes(DESC + b * 42, 3);
      if (d[2] !== FIRST[0][b]) {
        firstDescriptorOk = false;
        descDetail += ` boat${b} tile=${d[2]}!=${FIRST[0][b]}`;
      }
    }
    const bx0 = await boatX();
    check('initial boat positions (Atari f1 x0)', bx0[0] === 40 && bx0[1] === 112 && bx0[2] === 136,
          `got ${bx0.join(',')} expected 40,112,136`);
  }
  frame = (nf > 4400) ? 1 : nf;
  if (!started) continue;
  const fam = await readBytes(FAM, 3);
  if (prevFam !== null && (fam[0] !== prevFam[0] || fam[1] !== prevFam[1] || fam[2] !== prevFam[2])) {
    while (nextEvent < EVENTS.length && EVENTS[nextEvent][0] < frame) nextEvent++;
    const ev = EVENTS[nextEvent];
    if (!ev || ev[0] !== frame) {
      check(`event at frame ${frame} is in the Atari schedule`, false,
            `next expected event ${ev ? ev[0] : 'none'}`);
    } else {
      expFam = [...expFam];
      expFam[ev[1]] = ev[2];
      const same = fam[0] === expFam[0] && fam[1] === expFam[1] && fam[2] === expFam[2];
      check(`event f${frame}: family state`, same, `got ${fam.join(',')} expected ${expFam.join(',')}`);
      const cnt = await readBytes(CNT, 3);
      // counts are per boat: COUNTS[f][b], not the first index of the family
      const cexp2 = [0, 1, 2].map(b => COUNTS[expFam[b]][b]);
      check(`event f${frame}: descriptor counts`, cnt[0] === cexp2[0] && cnt[1] === cexp2[1] && cnt[2] === cexp2[2],
            `got ${cnt.join(',')} expected ${cexp2.join(',')}`);
      const d = await readBytes(DESC, 126);
      const tiles = [0, 1, 2].map(b => d[b * 42 + 2]);
      const texp = [0, 1, 2].map(b => FIRST[expFam[b]][b]);
      check(`event f${frame}: first sprite tile per boat`,
            tiles[0] === texp[0] && tiles[1] === texp[1] && tiles[2] === texp[2],
            `got ${tiles.join(',')} expected ${texp.join(',')}`);
      /* the rewritten boat must be fully off-screen (old and new art):
       * the 2026-12-17 bug swapped the sprite mid-screen */
      const xb = await boatX();
      const b = ev[1], x = xb[b];
      const oldF = prevFam[b], newF = ev[2];
      const oOff = x + AMAX[oldF][b] < 0 || x + AMIN[oldF][b] > 255;
      const nOff = x + AMAX[newF][b] < 0 || x + AMIN[newF][b] > 255;
      check(`event f${frame}: boat ${b} off-screen (no mid-screen swap)`, oOff && nOff,
            `x=${x} old[${x + AMIN[oldF][b]},${x + AMAX[oldF][b]}] new[${x + AMIN[newF][b]},${x + AMAX[newF][b]}]`);
      nextEvent++;
      eventCount++;
    }
  }
  if (frame in POSX) {
    const bx = await boatX(), ex = POSX[frame];
    check(`frame ${frame}: Atari-scheduled boat x`, bx[0] === ex[0] && bx[1] === ex[1] && bx[2] === ex[2],
          `got ${bx.join(',')} expected ${ex.join(',')}`);
  }
  prevFam = [...fam];
}
check('title family A descriptors at start', firstDescriptorOk, descDetail.trim());
check('events observed', eventCount === EVENTS.filter(e => e[0] <= frame).length,
      `${eventCount} events through tf_frame ${frame}`);
const failed = results.filter(r => !r.ok);
console.log(failed.length ? `TITLE FAMS FAIL (${failed.length})` : 'TITLE FAMS PASS');
process.exit(failed.length ? 1 : 0);
