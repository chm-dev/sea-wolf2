// Real-PPU readback for the palette gate (MesenCE-MCP).
//
// Loads the ROM, settles, pauses, checks the frame counter is stable, steps
// one frame, then reads the live PPU state through Mesen MCP:
//   NesPpuMemory $3F00 len 32   palette RAM (BG 16 + sprite 16 bytes)
//   NesPpuMemory $2000 len 960  nametable
//   NesPpuMemory $23C0 len 64   attribute table
//   NesPpuMemory $1000 len 4096 BG CHR (pattern table $1000)
// and compares it with the generated title tables (src/nes/gfx_display_title.c).
// Asserts: $3F00 == 0x21 and every BG palette entry 0 ($3F00/04/08/0C) == 0x21;
// palette 16/16, attributes 64/64, CHR scene tiles byte-equal; nametable
// mismatches only in the runtime-streamed HUD rows (NT 20/25/26 -> visible
// rows 19/24/25, the HUD_CELLS rows nes_hud.c streams glyphs into over the
// flattened cells).
//
// usage: node tests/lead_palette_readback.mjs <rom> <outJson> [settleMs] [port]
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname } from 'node:path';

const rom = process.argv[2] || 'roms/seawolf2.nes';
const outFile = process.argv[3] || 'shots/gates/title_palette/ppu_readback.json';
const settleMs = parseInt(process.argv[4] || '2500', 10);
const PORT = process.argv[5] || process.env.MESEN_PORT || '9320';
const MCP_URL = `http://127.0.0.1:${PORT}/mcp`;
let sessionId = null, nextId = 1;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function parseSse(text) {
    const out = [];
    for (const block of text.split(/\r?\n\r?\n/)) {
        const data = block.split(/\r?\n/).filter((l) => l.startsWith('data:')).map((l) => l.slice(5).trimStart()).join('\n');
        if (data) out.push(JSON.parse(data));
    }
    return out;
}
async function post(body, useSession = true) {
    const headers = { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' };
    if (useSession && sessionId) headers['Mcp-Session-Id'] = sessionId;
    const res = await fetch(MCP_URL, { method: 'POST', headers, body: JSON.stringify(body) });
    const text = await res.text();
    const sid = res.headers.get('mcp-session-id'); if (sid) sessionId = sid;
    if (!res.ok) throw new Error(`MCP HTTP ${res.status}: ${text}`);
    return parseSse(text);
}
async function callTool(name, args = {}) {
    const messages = await post({ jsonrpc: '2.0', id: nextId++, method: 'tools/call', params: { name, arguments: args } });
    const msg = messages.find((m) => m && m.result);
    if (!msg) { const err = messages.find((m) => m && m.error); throw new Error(`${name}: ${err ? err.error.message : 'no result'}`); }
    if (msg.result.isError) throw new Error(`${name}: ` + (msg.result.content || []).filter((c) => c.type === 'text').map((c) => c.text).join('\n'));
    const content = msg.result.content || [];
    return { text: content.filter((c) => c.type === 'text').map((c) => c.text).join('\n'), images: content.filter((c) => c.type === 'image') };
}
function cArray(file, name) {
    const src = readFileSync(file, 'utf8');
    const m = src.match(new RegExp(`const (?:unsigned )?char ${name}\\[[^\\]]*\\] = \\{([\\s\\S]*?)\\};`));
    if (!m) throw new Error(`${name} not found in ${file}`);
    return m[1].match(/-?\d+/g).map(Number);
}
async function readBytes(addr, length, memoryType = 'NesPpuMemory') {
    const t = (await callTool('mesen_read_memory', { address: `0x${addr.toString(16)}`, length, memoryType })).text;
    return t.trim().split(/\s+/).filter(Boolean).map((h) => parseInt(h, 16));
}
const hex = (a) => a.map((v) => v.toString(16).padStart(2, '0')).join(' ');

await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'palette-readback', version: '1.0' } } }, false);
await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });
console.log('load:', (await callTool('mesen_load_rom', { filepath: rom })).text.trim().slice(0, 200));
// make sure a previous script left the emulator running before settling
await callTool('mesen_playback', { action: 'resume' });
await sleep(settleMs);
const s0 = (await callTool('mesen_get_status')).text.trim();
console.log('status after settle:', s0.split('\n')[0]);
await callTool('mesen_playback', { action: 'pause' });
await sleep(400);
const a = (await callTool('mesen_get_status')).text.trim();
await sleep(600);
const b = (await callTool('mesen_get_status')).text.trim();
console.log('paused A:', a.split('\n')[0]);
console.log('paused B:', b.split('\n')[0]);
const frameStable = a.split('\n')[0] === b.split('\n')[0];
await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
await sleep(200);

const palLive = await readBytes(0x3F00, 32, 'NesPpuMemory');
const ntLive = await readBytes(0x2000, 960, 'NesPpuMemory');
const attrLive = await readBytes(0x23C0, 64, 'NesPpuMemory');
const chrLive = await readBytes(0x1000, 4096, 'NesPpuMemory');
let palTool = '';
try { palTool = (await callTool('mesen_get_palette', { cpuType: 'Nes' })).text.trim(); } catch (e) { palTool = 'mesen_get_palette failed: ' + e.message; }

const gen = {
    chr: cArray('src/nes/gfx_display_title.c', 'gd_title_chr'),
    map: cArray('src/nes/gfx_display_title.c', 'gd_title_map'),
    attr: cArray('src/nes/gfx_display_title.c', 'gd_title_attr'),
    pal: cArray('src/nes/gfx_display_title.c', 'gd_title_pal'),
};
const checks = [];
function check(name, ok, detail) { checks.push({ name, ok, detail }); console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}  ${detail}`); }

check('frame counter stable while paused', frameStable, `${a.split('\n')[0]} | ${b.split('\n')[0]}`);
check('$3F00 == 0x21 (universal backdrop)', palLive[0] === 0x21, `$3F00=0x${palLive[0].toString(16).padStart(2, '0')}`);
for (const off of [4, 8, 12]) {
    check(`BG palette entry 0 at $3F${off.toString(16).padStart(2, '0')} == 0x21`, palLive[off] === 0x21, `$3F${off.toString(16).padStart(2, '0')}=0x${palLive[off].toString(16).padStart(2, '0')}`);
}
let palBad = -1;
for (let i = 0; i < 16; i++) if (palLive[i] !== gen.pal[i]) { palBad = i; break; }
check('live BG palette RAM $3F00-0F == gd_title_pal', palBad < 0, palBad < 0 ? `16 bytes: ${hex(palLive.slice(0, 16))}` : `mismatch @${palBad}: got ${palLive[palBad]} want ${gen.pal[palBad]}`);
const spritePal = palLive.slice(16, 32);
let attrBad = -1;
for (let i = 0; i < 64; i++) if (attrLive[i] !== gen.attr[i]) { attrBad = i; break; }
check('live attribute table $23C0 == gd_title_attr', attrBad < 0, attrBad < 0 ? '64 bytes' : `mismatch @${attrBad}: got ${attrLive[attrBad]} want ${gen.attr[attrBad]}`);
const ntMismatch = [];
for (let i = 0; i < 960; i++) if (ntLive[i] !== gen.map[i]) ntMismatch.push(i);
const ntRows = [...new Set(ntMismatch.map((i) => (i / 32) | 0))].sort((x, y) => x - y);
const hudRows = new Set([20, 25, 26]);   // HUD_CELLS rows streamed by nes_hud.c
const ntOnlyHud = ntMismatch.every((i) => hudRows.has((i / 32) | 0));
check('live nametable $2000 == gd_title_map outside streamed HUD rows',
    ntOnlyHud, `${960 - ntMismatch.length}/960 equal; ${ntMismatch.length} mismatches in NT rows [${ntRows.join(',')}] (HUD rows 20/25/26 are streamed by the runtime)`);
const chrN = gen.chr.length;
let chrBad = -1;
for (let i = 0; i < chrN; i++) if (chrLive[i] !== gen.chr[i]) { chrBad = i; break; }
check('live BG CHR $1000 == gd_title_chr (scene tiles)', chrBad < 0, chrBad < 0 ? `${chrN} bytes (first 16: ${hex(chrLive.slice(0, 16))})` : `mismatch @${chrBad}: got ${chrLive[chrBad]} want ${gen.chr[chrBad]}`);

const vote = {
    scenario: 'title', checks,
    ppu_palette_3f00_3f1f: palLive, ppu_bg_palette_3f00_3f0f: palLive.slice(0, 16),
    ppu_sprite_palette_3f10_3f1f: spritePal,
    generated_palette: gen.pal,
    ppu_entry0_bg: [palLive[0], palLive[4], palLive[8], palLive[12]],
    nametable_mismatches: ntMismatch.length, nametable_mismatch_rows: ntRows,
    first_nametable_bytes: ntLive.slice(0, 16),
    attribute_table: attrLive,
    chr_scene_bytes_compared: chrN, first_chr_bytes: chrLive.slice(0, 16),
    mesen_get_palette: palTool,
    paused_status: { A: a.split('\n')[0], B: b.split('\n')[0] },
    raw: { nametable: ntLive, chr_scene: chrLive.slice(0, chrN) },
};
mkdirSync(dirname(outFile), { recursive: true });
writeFileSync(outFile, JSON.stringify(vote, null, 1) + '\n');
await callTool('mesen_playback', { action: 'resume' });
const failed = checks.filter((c) => !c.ok);
console.log(failed.length ? `PALETTE-READBACK FAIL (${failed.length})` : 'PALETTE-READBACK PASS');
process.exit(failed.length ? 1 : 0);
