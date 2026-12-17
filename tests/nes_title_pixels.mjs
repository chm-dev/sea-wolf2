/*
 * nes_title_pixels.mjs - live-PPU pixel check (MesenCE-MCP).
 *
 * The display-chain bug class this guards: the PPU holds the right bytes but
 * the *rendered* picture is wrong (wrong attribute table / palette bank /
 * tile bytes), which nametable-only checks miss.  This test reads the live
 * PPU state (nametable + attribute table + palette RAM + CHR where the
 * emulator exposes it), renders it palette-correctly in JS with true NES
 * semantics (8x8 tiles, 2bpp planes, 8x8-grid of 32x32 attribute blocks with
 * four 2-bit quadrant fields - nesdev "PPU attribute tables" - and the
 * universal-backdrop rule: colour index 0 always shows palette RAM entry 0 =
 * $3F00, never the drawing palette's own entry 0), using the measured Mesen
 * default master palette (2026-12-16), and:
 *
 *   1. byte-compares live nametable/attribute/palette against the generated
 *      scene tables (title, then play after START);
 *   2. asserts title structure on the live render (sky/hills/water bands,
 *      HUD row colours, distinct-colour count) so noise/garbage fails;
 *   3. renders the same view from the generated tables and requires the two
 *      renders to be pixel-identical (upload path end-to-end);
 *   4. takes native screenshots (shots/stage7/) for the record.
 *
 * Requires Mesen already up (MESEN_MCP_URL, default :9100).  Run:
 *   node tests/nes_title_pixels.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { init, callTool, readBytes, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';

const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const SYM = symbolsFromNoi(path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi'));
const S = n => requireSymbol(SYM, n);

function cArray(file, name) {
    const src = fs.readFileSync(file, 'utf8');
    const m = src.match(new RegExp(`const (?:unsigned )?char ${name}\\[[^\\]]*\\] = \\{([\\s\\S]*?)\\};`));
    if (!m) throw new Error(`${name} not found in ${file}`);
    return m[1].match(/-?\d+/g).map(Number);
}

/* Measured Mesen default master palette (mesen_get_palette, 2026-12-16). */
const NES = [
    0x666666, 0x002A88, 0x1412A7, 0x3B00A4, 0x5C007E, 0x6E0040, 0x6C0600, 0x561D00,
    0x333500, 0x0B4800, 0x005200, 0x004F08, 0x00404D, 0x000000, 0x000000, 0x000000,
    0xADADAD, 0x155FD9, 0x4240FF, 0x7527FE, 0xA01ACC, 0xB71E7B, 0xB53120, 0x994E00,
    0x6B6D00, 0x388700, 0x0C9300, 0x008F32, 0x007C8D, 0x000000, 0x000000, 0x000000,
    0xFFFEFF, 0x64B0FF, 0x9290FF, 0xC676FF, 0xF36AFF, 0xFE6ECC, 0xFE8170, 0xEA9E22,
    0xBCBE00, 0x88D800, 0x5CE430, 0x45E082, 0x48CDDE, 0x4F4F4F, 0x000000, 0x000000,
    0xFFFEFF, 0xC0DFFF, 0xD3D2FF, 0xE8C8FF, 0xFBC2FF, 0xFEC4EA, 0xFECCC5, 0xF7D8A5,
    0xE4E594, 0xCFEF96, 0xBDF4AB, 0xB3F3CC, 0xB5EBF2, 0xB8B8B8, 0x000000, 0x000000,
];

/* palette-correct render of one nametable view (256x240) */
function renderScene(nt, attr, pal, chr, W = 256, H = 240) {
    const px = new Uint8Array(W * H * 3);
    for (let y = 0; y < H; y++) {
        const row = (y >> 3) * 32;
        for (let x = 0; x < W; x++) {
            const tile = nt[row + (x >> 3)] || 0;
            const abase = (y >> 5) * 8 + (x >> 5);
            const q = ((y >> 4) & 1) * 2 + ((x >> 4) & 1);
            const a = attr[abase] || 0;
            const p = (a >> (q * 2)) & 3;
            const lo = chr[tile * 16 + (y & 7)];
            const hi = chr[tile * 16 + 8 + (y & 7)];
            const b = 7 - (x & 7);
            const ci = ((lo >> b) & 1) | (((hi >> b) & 1) << 1);
            /* True PPU rule: colour index 0 is the universal backdrop ($3F00). */
            const entry = ci === 0 ? pal[0] : pal[p * 4 + ci];
            const c = NES[entry & 63];
            const o = (y * W + x) * 3;
            px[o] = (c >> 16) & 255; px[o + 1] = (c >> 8) & 255; px[o + 2] = c & 255;
        }
    }
    return px;
}

/* Overlay OAM sprites on a 256x240 BG render (8x8, lower OAM index on top).
 * OAM y is one less than the screen y (GBDK convention), x is the left edge.
 * Sprite palettes live at $3F10 + 4*(prop & 3); sprite CHR is at PPU $0000. */
function overlaySprites(px, oam, pal, chr, W = 256, H = 240) {
    for (let i = 0; i < 64; i++) {
        const sy = oam[i * 4] + 1, tile = oam[i * 4 + 1], prop = oam[i * 4 + 2], sx = oam[i * 4 + 3];
        if (sy >= H) continue;
        for (let row = 0; row < 8; row++) {
            const y = sy + row;
            if (y < 0 || y >= H) continue;
            const lo = chr[tile * 16 + row], hi = chr[tile * 16 + 8 + row];
            for (let col = 0; col < 8; col++) {
                const x = sx + col;
                if (x >= W) continue;
                const b = 7 - col;
                const ci = ((lo >> b) & 1) | (((hi >> b) & 1) << 1);
                if (!ci) continue;
                const entry = pal[16 + (prop & 3) * 4 + ci];
                const c = NES[entry & 63];
                const o = (y * W + x) * 3;
                px[o] = (c >> 16) & 255; px[o + 1] = (c >> 8) & 255; px[o + 2] = c & 255;
            }
        }
    }
}

function pngWrite(file, px, W, H) {
    const chunk = (t, d) => {
        const len = Buffer.alloc(4); len.writeUInt32BE(d.length);
        const td = Buffer.concat([Buffer.from(t), d]);
        const crc = Buffer.alloc(4); crc.writeUInt32BE(zlib.crc32(td) >>> 0);
        return Buffer.concat([len, td, crc]);
    };
    const raw = Buffer.alloc(H * (1 + W * 3));
    for (let y = 0; y < H; y++) {
        raw[y * (1 + W * 3)] = 0;
        px.copy ? px.copy(raw, y * (1 + W * 3) + 1, y * W * 3, (y + 1) * W * 3)
               : Buffer.from(px.buffer, y * W * 3, W * 3).copy(raw, y * (1 + W * 3) + 1);
    }
    const ihdr = Buffer.alloc(13);
    ihdr.writeUInt32BE(W, 0); ihdr.writeUInt32BE(H, 4);
    ihdr[8] = 8; ihdr[9] = 2;
    fs.writeFileSync(file, Buffer.concat([
        Buffer.from([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]),
        chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0))]));
}

const results = [];
function check(name, ok, detail) {
    results.push({ name, ok, detail });
    console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${detail ? '  ' + detail : ''}`);
}

async function livePpu(scene) {
    const ntFull = await readBytes(0x0000, 1024, 'NesNametableRam');
    const attr = ntFull.slice(960, 1024);
    const pal = await readBytes(0x0000, 32, 'NesPaletteRam');
    let chrLive = null, sprChr = null;
    for (const mt of ['NesChrRam', 'NesPpuMemory']) {
        try {
            const c = await readBytes(0x1000, 4096, mt);
            if (c.some(v => v !== 0)) { chrLive = c; break; }
        } catch (e) { /* not exposed */ }
    }
    for (const mt of ['NesChrRam', 'NesPpuMemory']) {
        try {
            const c = await readBytes(0x0000, 4096, mt);
            if (c.some(v => v !== 0)) { sprChr = c; break; }
        } catch (e) { /* not exposed */ }
    }
    return { nt: ntFull.slice(0, 960), attr, pal, chrLive, sprChr };
}

await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await sleep(1200);
await callTool('mesen_playback', { action: 'pause' });
const gfAddr = S('game_frames');
const rd16 = async a => (await readBytes(a, 2))[0] | ((await readBytes(a + 1, 1))[0] << 8);
for (let i = 0; i < 300 && (await rd16(gfAddr)) === 0; i++) {
    await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
}
for (let i = 0; i < 60; i++) {
    await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
}

fs.mkdirSync('shots/stage7', { recursive: true });
fs.mkdirSync('build/diag', { recursive: true });

async function sceneChecks(name, genBase, expectTitle) {
    const gen = {
        map: cArray(`src/nes/gfx_display_${genBase}.c`, `gd_${genBase}_map`),
        chr: cArray(`src/nes/gfx_display_${genBase}.c`, `gd_${genBase}_chr`),
        attr: cArray(`src/nes/gfx_display_${genBase}.c`, `gd_${genBase}_attr`),
        pal: cArray(`src/nes/gfx_display_${genBase}.c`, `gd_${genBase}_pal`),
    };
    const live = await livePpu(name);
    /* HUD-owned rows are streamed live after the scene flood (nes_hud.c
     * HUD_CELLS NT rows 20/25/26 -> visible rows 19/24/25); everything else
     * must equal the generated map. */
    const HUD_ROWS = new Set([20, 25, 26]);
    let bad = -1;
    for (let i = 0; i < gen.map.length; i++) {
        if (HUD_ROWS.has((i / 32) | 0)) continue;
        if (live.nt[i] !== gen.map[i]) { bad = i; break; }
    }
    check(`${name}: live nametable == generated map (non-HUD rows)`, bad < 0,
        bad < 0 ? `${gen.map.length} bytes` : `mismatch @${bad}`);
    bad = -1;
    for (let i = 0; i < gen.attr.length; i++) if (live.attr[i] !== gen.attr[i]) { bad = i; break; }
    check(`${name}: live attribute table == generated 64B hw table`, bad < 0,
        bad < 0 ? '64 bytes' : `mismatch @${bad}: got ${live.attr[bad]} want ${gen.attr[bad]}`);
    bad = -1;
    for (let i = 0; i < 16; i++) if (live.pal[i] !== gen.pal[i]) { bad = i; break; }
    check(`${name}: live palette RAM $3F00-0F == generated pal`, bad < 0,
        bad < 0 ? '16 bytes' : `mismatch @${bad}: got ${live.pal[bad]} want ${gen.pal[bad]}`);

    const chr = live.chrLive && live.chrLive.length >= 4096 ? live.chrLive : gen.chr;
    check(`${name}: CHR read live from emulator`, !!live.chrLive,
        live.chrLive ? 'NesChrRam/NesPpuMemory returned data' : 'not exposed - generated CHR used');

    const lv = renderScene(live.nt, live.attr, live.pal, chr);
    const gv = renderScene(gen.map, gen.attr, gen.pal, chr);
    let diff = 0;
    for (let y = 0; y < 240; y++) {
        if (HUD_ROWS.has(y >> 3)) continue;
        for (let o = y * 256 * 3; o < (y + 1) * 256 * 3; o++) if (lv[o] !== gv[o]) diff++;
    }
    check(`${name}: live render == generated render (non-HUD rows)`, diff === 0,
        diff === 0 ? 'identical' : `${diff} differing channel bytes`);

    if (expectTitle) {
        /* Structure without naming exact art: coherent horizontal runs,
         * >=4 distinct colours, and three bands with distinct dominant
         * colours (sky / mid / water).  Noise or a wrong palette fails all
         * of these; a monochrome or garbled screen fails the first. */
        const distinct = new Set();
        for (let i = 0; i < lv.length; i += 3) distinct.add(lv[i] << 16 | lv[i + 1] << 8 | lv[i + 2]);
        check('title: distinct colours >= 4', distinct.size >= 4, `${distinct.size} colours`);
        let runs = 0, tot = 0;
        for (let y = 8; y < 232; y++) for (let x = 1; x < 256; x++) {
            const a = (y * 256 + x) * 3, b = a - 3;
            tot++;
            if (lv[a] === lv[b] && lv[a + 1] === lv[b + 1] && lv[a + 2] === lv[b + 2]) runs++;
        }
        check('title: horizontal run coherence (not per-pixel noise)', runs / tot > 0.5,
            `${(100 * runs / tot).toFixed(0)}% same-as-left neighbour`);
        const dom = (y0, y1) => {
            const c = new Map();
            for (let y = y0; y < y1; y++) for (let x = 0; x < 256; x++) {
                const o = (y * 256 + x) * 3;
                const k = (lv[o] << 16) | (lv[o + 1] << 8) | lv[o + 2];
                c.set(k, (c.get(k) || 0) + 1);
            }
            const [k, n] = [...c.entries()].sort((a, b) => b[1] - a[1])[0];
            return { k, frac: n / ((y1 - y0) * 256) };
        };
        const dSky = dom(10, 30), dMid = dom(44, 70), dWater = dom(100, 160);
        check('title: sky / mid / water bands distinct and coherent',
            dSky.frac > 0.5 && dMid.frac > 0.4 && dWater.frac > 0.5
            && dSky.k !== dMid.k && dMid.k !== dWater.k && dSky.k !== dWater.k,
            `sky ${(dSky.frac * 100).toFixed(0)}% mid ${(dMid.frac * 100).toFixed(0)}% water ${(dWater.frac * 100).toFixed(0)}%`);
    }
    const shot = path.resolve(`shots/stage7/live_${name}.png`);
    await callTool('mesen_take_screenshot', { outputFile: shot });
    pngWrite(path.resolve(`build/diag/ppu_render_${name}.png`), lv, 256, 240);
    return live;
}

await sceneChecks('title', 'title', true);

/* ---- right-hand gold submarine (sprite overlay) + one-way animation ------
 * The 4 BG palettes cannot hold gold+grey together (engine keeps 07/2D for the
 * left sub + HUD ink; slot 0/2/1 hold the horizon, sky and water boundary), so
 * the generator lifts the gold sub out of the background and it is drawn as
 * OAM sprites 38..51 with sprite palette 2 [21,2D,07,27].  Expected colours in
 * the region (image rows 176..191, x 152..215) come from the corrected Atari
 * title decode: gold 394, grey 123, brown 7 px. */
const SPRTILES = parseInt(fs.readFileSync('src/nes/gfx_sprites.h', 'utf8')
    .match(/#define GFX_SPR_TILES (\d+)/)[1], 10);
const tsubDesc = cArray('src/nes/gfx_title_boats.c', 'gd_tsub_desc');
const tsubX0 = cArray('src/nes/gfx_title_boats.c', 'gd_tsub_x0')[0];
const tsubY0 = cArray('src/nes/gfx_title_boats.c', 'gd_tsub_y0')[0];
const TSUB_FIRST = 38, TSUB_N = tsubDesc.length / 3;
function checkSubOam(oam, where) {
    let bad = '', ok = true;
    for (let s = 0; s < TSUB_N; s++) {
        const i = TSUB_FIRST + s;
        const y = oam[i * 4], t = oam[i * 4 + 1], p = oam[i * 4 + 2], x = oam[i * 4 + 3];
        if (y !== tsubY0 + tsubDesc[s * 3 + 1] || t !== SPRTILES + tsubDesc[s * 3 + 2]
            || p !== 0x02 || x !== tsubX0 + tsubDesc[s * 3]) {
            ok = false; bad = `#${i} y${y} t${t} p${p} x${x}`; break;
        }
    }
    check(`${where}: gold right sub = ${TSUB_N} OAM sprites at ${TSUB_FIRST}..${TSUB_FIRST + TSUB_N - 1} (front, palette 2)`,
        ok, ok ? 'matches gd_tsub_desc' : bad);
}
{
    const oam = await readBytes(0, 256, 'NesSpriteRam');
    checkSubOam(oam, 'title');
    const live = await livePpu('title');
    const lv = renderScene(live.nt, live.attr, live.pal, live.chrLive);
    let bgArt = 0;
    for (let y = 184; y < 200; y++) for (let x = 152; x < 216; x++) {
        const o = (y * 256 + x) * 3, k = (lv[o] << 16) | (lv[o + 1] << 8) | lv[o + 2];
        if (k !== 0x64B0FF) bgArt++;                 /* backdrop 0x21 = light water */
    }
    check('title: right-sub area of the background is plain water (sub lifted out of the BG)',
        bgArt === 0, `${bgArt} non-backdrop px`);
    const comp = Uint8Array.from(lv);
    if (live.sprChr) overlaySprites(comp, oam, live.pal, live.sprChr);
    const cnt = new Map();
    for (let y = 184; y < 200; y++) for (let x = 152; x < 216; x++) {
        const o = (y * 256 + x) * 3, k = (comp[o] << 16) | (comp[o + 1] << 8) | comp[o + 2];
        cnt.set(k, (cnt.get(k) || 0) + 1);
    }
    const want = { '07': [0x561D00, 7], '27': [0xEA9E22, 394], '2D': [0x4F4F4F, 123] };
    let colOk = true; const got = [];
    for (const k of Object.keys(want)) {
        const n = cnt.get(want[k][0]) || 0;
        got.push(`${k}:${n}/${want[k][1]}`);
        if (n !== want[k][1]) colOk = false;
    }
    check('title: composed frame right-sub colours == Atari decode (brown 7, gold 394, grey 123)',
        colOk && !!live.sprChr, live.sprChr ? got.join(' ') : 'sprite CHR not readable');
    /* one-way motion + 60 Hz loop: step real Mesen frames and track each boat */
    const bfirst = cArray('src/nes/gfx_title_boats.c', 'gd_tboat_first');
    const bcount = cArray('src/nes/gfx_title_boats.c', 'gd_tboat_count');
    const bdesc = cArray('src/nes/gfx_title_boats.c', 'gd_tboat_desc');
    const boatXs = (o) => {
        const r = [null, null, null];
        for (let b = 0; b < 3; b++) {
            for (let s = 0; s < bcount[b]; s++) {
                const i = bfirst[b] + s;
                if (o[i * 4] === 248) continue;       /* hidden sprite */
                r[b] = o[i * 4 + 3] - bdesc[i * 3];   /* x - dx = boat origin */
                break;
            }
        }
        return r;
    };
    const g0 = await readBytes(S('game_frames'), 2);
    const gfA = g0[0] | (g0[1] << 8);
    let prev = boatXs(oam), badStep = 0, moves = 0, wraps = 0;
    const NSTEP = 32;
    for (let f = 0; f < NSTEP; f++) {
        await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
        const o = await readBytes(0, 256, 'NesSpriteRam');
        const xs = boatXs(o);
        for (let b = 0; b < 3; b++) {
            if (xs[b] === null || prev[b] === null) continue;
            const d = xs[b] - prev[b];
            if (b < 2) {                              /* rows 6-9: right-to-left */
                if (d === 0) continue;
                if (d === -1) moves++; else if (d > 100) wraps++; else badStep++;
            } else {                                  /* rows 10-11: left-to-right */
                if (d === 0) continue;
                if (d === 1) moves++; else if (d < -100) wraps++; else badStep++;
            }
        }
        for (let b = 0; b < 3; b++) if (xs[b] !== null) prev[b] = xs[b];
    }
    const g1 = await readBytes(S('game_frames'), 2);
    const gfC = g1[0] | (g1[1] << 8);
    check('title: main loop runs 60 Hz (game_frames +1 per stepped PPU frame)',
        gfC - gfA === NSTEP, `+${gfC - gfA} game_frames over ${NSTEP} PPU frames`);
    check('title: boats move one way only (boat0/1 left, boat2 right), no reversal/pause jump',
        badStep === 0 && moves > 0, `moves=${moves} wraps=${wraps} bad=${badStep}`);
}

/* START -> play scene */
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
for (let i = 0; i < 4; i++) await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
let seen = false, drained = -1;
for (let i = 0; i < 420; i++) {
    const a = (await readBytes(S('up_active'), 1))[0];
    if (a) seen = true;
    else if (seen) { drained = i; break; }
    await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
}
check('play scene upload completes', drained >= 0, drained >= 0 ? `~${drained} frames` : 'up_active never cleared');
for (let i = 0; i < 8; i++) await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
await sceneChecks('play', 'play', false);

/* ---- play: final OAM map (2026-12-17 true-object rewrite) ---------------
 * Play draws 8x16 sprite pairs (PPUCTRL bit 5 set on play scene entry; the
 * title branch keeps 8x8).  Entries:
 *   0..7   shots: P0 slots 0-3 (missiles, prop 3 black) / P1 slots 4-7
 *          (players, prop 1 gold); hidden until fired (shadow life >= 16)
 *   8..25  target ships / explosion art: 3 slots x 6 sprite columns
 *          (art tiles from gfx_ship_base, prop 2 normal / 3 inverse, band
 *          y 55/71/87)
 *  26..40  wave mines: 3 wave pairs x 5 entries (tile GFX_MINE_BASE, prop 3,
 *          y 103/119/135; hidden while the wave is at k=0 - off-screen)
 *  41..48  clouds: 4 PMG clouds ($303B-$303E) x 2 columns, prop 0, y 19/23
 *  49..55  left black player sub: 7 columns, tiles 48..60 step 2, prop 3,
 *          y 167; at px0=$60 the origin is 48 (x 48..96)
 *  56..62  right gold player sub: 7 columns, tiles 62..74 step 2, prop 2,
 *          y 183; at px1=$A0 the origin is 152 (x 152..200)
 *  63      hidden
 */
{
    const oam = await readBytes(0, 256, 'NesSpriteRam');
    const hdr = fs.readFileSync('src/nes/gfx_display_lsub.h', 'utf8');
    const num = k => {
        const m = hdr.match(new RegExp(`#define\\s+${k}\\s+(0x[0-9a-fA-F]+|\\d+)`));
        if (!m) throw new Error(`#define ${k} not found in src/nes/gfx_display_lsub.h`);
        return parseInt(m[1], m[1].startsWith('0x') ? 16 : 10);
    };
    const ppuctrl = (await readBytes(S('shadow_PPUCTRL'), 1))[0];
    check('play: PPUCTRL sprite size = 8x16 (BG $1000, sprite table $0000)',
        (ppuctrl & 0x20) !== 0 && (ppuctrl & 0x10) !== 0 && (ppuctrl & 0x08) === 0,
        `PPUCTRL shadow = 0x${ppuctrl.toString(16)}`);
    const L_BASE = num('GFX_LSUB_BASE'), L_Y0 = num('GFX_LSUB_Y0'), L_PROPS = num('GFX_LSUB_PROPS');
    let bad = '';
    for (let c = 0; c < 7; c++) {
        const i = 49 + c;
        const y = oam[i * 4], t = oam[i * 4 + 1], p = oam[i * 4 + 2], x = oam[i * 4 + 3];
        if (y !== L_Y0 || t !== L_BASE + 2 * c || p !== L_PROPS || x !== 48 + 8 * c)
            bad += `#${i}(y${y},t${t},p${p},x${x}) `;
    }
    check('play: left player sub = 7 columns at OAM 49..55 (tiles 48..60 step 2, prop 0x03, x 48..96)',
        bad === '', bad || 'px0=$60 -> art box 64 -> origin 48');
    const P_BASE = num('GFX_PSUB_BASE'), P_Y0 = num('GFX_PSUB_Y0'), P_PROPS = num('GFX_PSUB_PROPS');
    bad = '';
    for (let c = 0; c < 7; c++) {
        const i = 56 + c;
        const y = oam[i * 4], t = oam[i * 4 + 1], p = oam[i * 4 + 2], x = oam[i * 4 + 3];
        if (y !== P_Y0 || t !== P_BASE + 2 * c || p !== P_PROPS || x !== 152 + 8 * c)
            bad += `#${i}(y${y},t${t},p${p},x${x}) `;
    }
    check('play: right gold player sub = 7 columns at OAM 56..62 (tiles 62..74 step 2, prop 0x02, x 152..200)',
        bad === '', bad || 'px1=$A0 -> art box 192 -> origin 152');
    bad = '';
    const cx0 = [26, 38, 230, 243];
    for (let i = 0; i < 4; i++) {
        for (let col = 0; col < 2; col++) {
            const e = 41 + i * 2 + col;
            const y = oam[e * 4], t = oam[e * 4 + 1], p = oam[e * 4 + 2], x = oam[e * 4 + 3];
            const wy = i < 2 ? 19 : 23;
            if (y !== wy || t !== num('GFX_CLOUD_BASE' + i) + 2 * col || p !== 0 || x !== cx0[i] + 8 * col)
                bad += `#${e}(y${y},t${t},p${p},x${x}) `;
        }
    }
    check('play: 4 clouds = 8 sprites at OAM 41..48 (tiles 166/170/174/178, prop 0x00, y 19/23)',
        bad === '', bad || 'PMG players P0-P3 at $303B.. = 64,72,192,200');
    let holes = '';
    for (const i of [0, 1, 2, 3, 4, 5, 6, 7, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36,
                     37, 38, 39, 40, 63]) {
        if (oam[i * 4] !== 248) holes += `#${i} visible(y=${oam[i * 4]},t=${oam[i * 4 + 1]},x=${oam[i * 4 + 3]}) `;
    }
    check('play: shots 0..7, wave mines 26..40 (wave k=0, off-screen) and entry 63 hidden',
        holes === '', holes || 'all y=248');
    const shipProp = cArray('src/nes/gfx_display_lsub.c', 'gfx_ship_prop');
    let sbad = '', svis = 0;
    for (let s = 0; s < 3; s++) {
        for (let j = 0; j < 6; j++) {
            const i = 8 + s * 6 + j;
            const y = oam[i * 4], t = oam[i * 4 + 1], p = oam[i * 4 + 2];
            if (y === 248) continue;
            svis++;
            if (y !== 55 + 16 * s || (p !== 2 && p !== 3) || (t & 1) || t < L_BASE)
                sbad += `#${i}(y${y},t${t},p${p}) `;
        }
    }
    check('play: visible target-ship entries are 8x16 pairs in the ship art range at band y 55/71/87',
        sbad === '' && shipProp.length === 10, sbad || `${svis} ship columns visible`);
    let leak = '';
    for (let i = 0; i < 64; i++) {
        if (oam[i * 4] === 248) continue;
        const t = oam[i * 4 + 1];
        if (t >= SPRTILES && t < SPRTILES + 33) leak += `#${i}(tile ${t}) `;
    }
    check(`play: no title-boat art leaking (no visible sprite with tile ${SPRTILES}..${SPRTILES + 32})`,
        leak === '', leak || '64 entries scanned, none in the title tile range');
}

/* The results file is rewritten at the end.  An external process on this host
 * occasionally holds it open/mapped (writeFileSync -> "UNKNOWN: unknown error,
 * open ..."), so retry a few times and warn cleanly instead of throwing. */
let jsonWrote = false, jsonErr = null;
const JSON_PATH = 'tests/data/nes_title_pixels.json';
const jsonText = JSON.stringify({ results }, null, 1) + '\n';
for (let attempt = 1; attempt <= 6 && !jsonWrote; attempt++) {
    try {
        fs.writeFileSync(JSON_PATH, jsonText);
        jsonWrote = true;
    } catch (e) {
        jsonErr = e;
        await sleep(200 * attempt);
    }
}
if (!jsonWrote) {
    /* Another process sometimes has the results file mapped open (write ->
     * UNKNOWN).  Write a temp file and swap it in; if the destination cannot
     * be replaced in place, move it aside once and retry. */
    const tmp = JSON_PATH + '.tmp';
    try {
        fs.writeFileSync(tmp, jsonText);
        try {
            fs.renameSync(tmp, JSON_PATH);
            jsonWrote = true;
        } catch (e2) {
            const bak = JSON_PATH + '.stale';
            try { fs.renameSync(JSON_PATH, bak); } catch (e3) { /* ignore */ }
            fs.renameSync(tmp, JSON_PATH);
            jsonWrote = true;
            try { fs.unlinkSync(bak); } catch (e4) { /* ignore */ }
        }
    } catch (e5) {
        jsonErr = e5;
        try { fs.unlinkSync(tmp); } catch (e6) { /* ignore */ }
    }
}
const failed = results.filter(r => !r.ok);
if (!jsonWrote) {
    console.log(`WARN  could not write tests/data/nes_title_pixels.json after 6 attempts: ${jsonErr && jsonErr.message}`);
    console.log(`      results: ${results.length} checks, ${results.length - failed.length} PASS, ${failed.length} FAIL (printed above)`);
}
console.log(failed.length ? `TITLE-PIXELS FAIL (${failed.length})` : 'TITLE-PIXELS PASS');
process.exit(failed.length ? 1 : 0);