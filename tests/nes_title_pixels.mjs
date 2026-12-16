/*
 * nes_title_pixels.mjs - live-PPU pixel check (MesenCE-MCP).
 *
 * The display-chain bug class this guards: the PPU holds the right bytes but
 * the *rendered* picture is wrong (wrong attribute table / palette bank /
 * tile bytes), which nametable-only checks miss.  This test reads the live
 * PPU state (nametable + attribute table + palette RAM + CHR where the
 * emulator exposes it), renders it palette-correctly in JS with canonical
 * NES semantics (8x8 tiles, 2bpp planes, 8x8-grid of 32x32 attribute blocks
 * with four 2-bit quadrant fields - nesdev "PPU attribute tables"), and:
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

const NES = [
    0x7C7C7C, 0x0000FC, 0x0000BC, 0x4428BC, 0x940084, 0xA80020, 0xA81000, 0x881400,
    0x503000, 0x007800, 0x006800, 0x005800, 0x004058, 0x000000, 0x000000, 0x000000,
    0xBCBCBC, 0x0078F8, 0x0058F8, 0x6844FC, 0xD800CC, 0xE40058, 0xF83800, 0xE45C10,
    0xAC7C00, 0x00B800, 0x00A800, 0x00A844, 0x008888, 0x000000, 0x000000, 0x000000,
    0xF8F8F8, 0x3CBCFC, 0x6888FC, 0x9878F8, 0xF878F8, 0xF85898, 0xF87858, 0xFCA044,
    0xF8B800, 0xB8F818, 0x58D854, 0x58F898, 0x00E8D8, 0x787878, 0x000000, 0x000000,
    0xF8F8F8, 0xA4E4FC, 0xB8B8F8, 0xD8B8F8, 0xF8B8F8, 0xF8A4C0, 0xF0D0B0, 0xFCE0A8,
    0xF8D878, 0xD8F878, 0xB8F8B8, 0xB8F8D8, 0x00FCFC, 0xF8D8F8, 0x000000, 0x000000,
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
            const c = NES[pal[p * 4 + ci] & 63];
            const o = (y * W + x) * 3;
            px[o] = (c >> 16) & 255; px[o + 1] = (c >> 8) & 255; px[o + 2] = c & 255;
        }
    }
    return px;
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
    let chrLive = null;
    for (const mt of ['NesChrRam', 'NesPpuMemory']) {
        try {
            const c = await readBytes(0x1000, 4096, mt);
            if (c.some(v => v !== 0)) { chrLive = c; break; }
        } catch (e) { /* not exposed */ }
    }
    return { nt: ntFull.slice(0, 960), attr, pal, chrLive };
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
    /* HUD-owned rows are streamed live after the scene flood (nes_flow.mjs
     * masks the same rows); everything else must equal the generated map. */
    const HUD_ROWS = new Set([16, 21, 26, 27]);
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

fs.writeFileSync('tests/data/nes_title_pixels.json',
    JSON.stringify({ results }, null, 1) + '\n');
const failed = results.filter(r => !r.ok);
console.log(failed.length ? `TITLE-PIXELS FAIL (${failed.length})` : 'TITLE-PIXELS PASS');
process.exit(failed.length ? 1 : 0);