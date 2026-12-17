/* ppu_composite.mjs - render a frame from live PPU state reads.
 *
 * SUPERSEDED (2026-12-16): the Stage-5 helper; use tools/render_scene.py (the
 * generated tables, true PPU semantics) and real Mesen screenshots instead.
 * Kept for history only.  Palette table + PPU rule were updated so it no
 * longer shows the old "common NES palette" / wrong entry-0 colours.
 *
 * The Mesen screenshot pipeline on this host returns corrupted frames
 * (aliasing/blank fills) even though PPU memory reads work.  This script
 * reads nametable+attributes, pattern RAM and palette RAM through MCP and
 * composites the background layer into a PNG - i.e. exactly the pixels the
 * PPU fetches.  Sprite layer is not composited (OAM not needed for the HUD
 * check).  Output is labelled as a composite, never as an emulator shot.
 *
 * usage: node build/nmisrc/ppu_composite.mjs <attract|play> <out.png>
 */
import fs from 'node:fs';
import path from 'node:path';
import zlib from 'node:zlib';
import { init, callTool, readBytes, writeBytes, sleep } from '../tests/mcp_client.mjs';

const MODE = process.argv[2] === 'play' ? 'play' : 'attract';
const OUT = process.argv[3] || 'shots/stage5/composite_play.png';

/* Measured Mesen default master palette (2026-12-16). */
const NES_PAL = [
    0x666666, 0x002A88, 0x1412A7, 0x3B00A4, 0x5C007E, 0x6E0040, 0x6C0600, 0x561D00,
    0x333500, 0x0B4800, 0x005200, 0x004F08, 0x00404D, 0x000000, 0x000000, 0x000000,
    0xADADAD, 0x155FD9, 0x4240FF, 0x7527FE, 0xA01ACC, 0xB71E7B, 0xB53120, 0x994E00,
    0x6B6D00, 0x388700, 0x0C9300, 0x008F32, 0x007C8D, 0x000000, 0x000000, 0x000000,
    0xFFFEFF, 0x64B0FF, 0x9290FF, 0xC676FF, 0xF36AFF, 0xFE6ECC, 0xFE8170, 0xEA9E22,
    0xBCBE00, 0x88D800, 0x5CE430, 0x45E082, 0x48CDDE, 0x4F4F4F, 0x000000, 0x000000,
    0xFFFEFF, 0xC0DFFF, 0xD3D2FF, 0xE8C8FF, 0xFBC2FF, 0xFEC4EA, 0xFECCC5, 0xF7D8A5,
    0xE4E594, 0xCFEF96, 0xBDF4AB, 0xB3F3CC, 0xB5EBF2, 0xB8B8B8, 0x000000, 0x000000,
];

await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: path.resolve('roms/seawolf2.nes') })).trim());
await sleep(1500);
await callTool('mesen_playback', { action: 'pause' });
const step = async n => { for (let i = 0; i < n; i++) await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' }); };
const rd16 = async a => { const b = await readBytes(a, 2); return b[0] | (b[1] << 8); };

for (let i = 0; i < 300; i++) { if ((await rd16(0x301)) > 0) break; await step(1); }
await step(30);

if (MODE === 'play') {
    await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
    await step(2);
    await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
    let seen = false;
    for (let i = 0; i < 420; i++) {
        const a = (await readBytes(0x310, 1))[0];   /* up_active */
        if (a) seen = true; else if (seen) break;
        await step(1);
    }
    await step(40);   /* let the HUD queue drain (invalidate-after-upload path) */
}

/* PPU state */
const ntAttr = Buffer.from(await readBytes(0x0000, 1024, 'NesNametableRam'));  /* $2000-$27FF view */
const chr = Buffer.from(await readBytes(0x1000, 0xF80, 'NesChrRam'));          /* bg tiles 0..247 */
const pal = Buffer.from(await readBytes(0x0000, 32, 'NesPaletteRam'));         /* $3F00-$3F1F */
const nt = ntAttr.subarray(0, 960);
const attr = ntAttr.subarray(960, 1024);
console.log('attr nonzero bytes:', attr.filter(v => v !== 0).length, 'of', attr.length);

const W = 256, H = 240;
const px = Buffer.alloc(W * H * 3);
for (let y = 0; y < H; y++) {
    const ty = y >> 3;
    for (let x = 0; x < W; x++) {
        const tileX = x >> 3;
        const tile = nt[ty * 32 + tileX];
        const a = ty / 4 | 0, ax = tileX / 4 | 0;
        const attrByte = attr[a * 8 + ax];
        const quad = ((y >> 4) & 1) * 2 + ((x >> 4) & 1);
        const palBase = ((attrByte >> (quad * 2)) & 3) * 4;
        const pAddr = tile * 16 + (y & 7);
        const lo = chr[pAddr], hi = chr[pAddr + 8];
        const bit = 7 - (x & 7);
        const cix = ((lo >> bit) & 1) | (((hi >> bit) & 1) << 1);
        /* True PPU rule: colour index 0 is the universal backdrop ($3F00). */
        const idx = cix === 0 ? 0 : palBase + cix;
        const c = NES_PAL[pal[idx] & 63];
        const o = (y * W + x) * 3;
        px[o] = (c >> 16) & 255; px[o + 1] = (c >> 8) & 255; px[o + 2] = c & 255;
    }
}

/* minimal PNG writer */
function chunk(type, data) {
    const len = Buffer.alloc(4); len.writeUInt32BE(data.length);
    const td = Buffer.concat([Buffer.from(type, 'ascii'), data]);
    const crcTable = chunk._t || (chunk._t = (() => {
        const t = new Int32Array(256);
        for (let n = 0; n < 256; n++) { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320 ^ (c >>> 1) : c >>> 1; t[n] = c; }
        return t;
    })());
    let c = ~0;
    for (let i = 0; i < td.length; i++) c = crcTable[(c ^ td[i]) & 255] ^ (c >>> 8);
    const crc = Buffer.alloc(4); crc.writeUInt32BE((~c) >>> 0);
    return Buffer.concat([len, td, crc]);
}
const ihdr = Buffer.alloc(13);
ihdr.writeUInt32BE(W, 0); ihdr.writeUInt32BE(H, 4);
ihdr[8] = 8; ihdr[9] = 2; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
const raw = Buffer.alloc(H * (1 + W * 3));
for (let y = 0; y < H; y++) { raw[y * (1 + W * 3)] = 0; px.copy(raw, y * (1 + W * 3) + 1, y * W * 3, (y + 1) * W * 3); }
const png = Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A]),
    chunk('IHDR', ihdr), chunk('IDAT', zlib.deflateSync(raw)), chunk('IEND', Buffer.alloc(0)),
]);
fs.mkdirSync(path.dirname(OUT), { recursive: true });
fs.writeFileSync(OUT, png);
console.log('wrote', OUT, png.length, 'bytes');