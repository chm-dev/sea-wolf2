// Lead: pause, dump the full live PPU state (CHR, NT, palette, OAM, PPU regs)
// into files for offline rendering, then resume.
// Usage: node tests/lead_ppu_snapshot.mjs <outDir> [port]
import { writeFileSync, mkdirSync } from 'node:fs';
const outDir = process.argv[2];
const PORT = process.argv[3] || '9100';
const MCP_URL = `http://127.0.0.1:${PORT}/mcp`;
mkdirSync(outDir, { recursive: true });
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
  return (msg.result.content || []).filter((c) => c.type === 'text').map((c) => c.text).join('\n');
}
const lua = (code, waitMs = 200) => callTool('mesen_run_lua_script', { code, waitMs, persistent: false });
async function readMem(addr, len, type) {
  const t = await callTool('mesen_read_memory', { address: `0x${addr.toString(16)}`, length: len, memoryType: type });
  return Buffer.from(t.trim().split(/\s+/).filter(Boolean).map((h) => parseInt(h, 16)));
}
await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'lead', version: '1.0' } } }, false);
await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });

await callTool('mesen_playback', { action: 'pause' });
await sleep(400);
const st = await lua(`
local s = emu.getState()
emu.log('STATE ' .. string.format('frame=%s pc=%04X sl=%s cy=%s', tostring(s['frameCount']), s['cpu.pc'], tostring(s['ppu.scanline']), tostring(s['ppu.cycle'])))
emu.log('CTRL bg=%s sp=%s nmi=%s')
local t = {}
for k,v in pairs(s) do if k:sub(1,4)=='ppu.' and (k:find('control') or k:find('mask') or k:find('scroll') or k:find('ram')) then t[#t+1]=k..'='..tostring(v) end end
table.sort(t); emu.log('REGS '..table.concat(t,' ; '))
`);
console.log(st.trim());
// CHR: full 8K via two chunks (read_memory max 4096; use 0x0000-0x1FFF on NesChrRam? range was 8192; try full)
// Full 8K CHR: MCP read caps at 4 KB; dump both halves via Lua hex in 1 KB chunks
const chrLo = await lua(`for base=0x0000,0x1FC0,0x40 do local s='' for a=base,base+0x3F do s=s..string.format('%02X', emu.read(a, emu.memType.nesChrRam)) end emu.log('H'..string.format('%04X',base)..' '..s) end`, 2000);
console.log('chrLo lines:', chrLo.split(/\r?\n/).length);
const chrParts = [];
for (const line of chrLo.split(/\r?\n/)) {
  const m = line.match(/H([0-9A-F]{4}) ([0-9A-F]+)/);
  if (m) chrParts.push({ off: parseInt(m[1], 16), data: Buffer.from(m[2], 'hex') });
}
if (chrParts.length !== 128) console.log('WARN chr chunks', chrParts.length);
chrParts.sort((a, b) => a.off - b.off);
const chr = Buffer.concat(chrParts.map((p) => p.data));
console.log('chr chunks:', chrParts.map((p) => `${p.off.toString(16)}:${p.data.length}`).join(' '));
writeFileSync(`${outDir}/chr.bin`, chr);
const nt = await readMem(0x0000, 2048, 'NesNametableRam');
writeFileSync(`${outDir}/nametable.bin`, nt);
const pal = await readMem(0x0000, 32, 'NesPaletteRam');
writeFileSync(`${outDir}/palette.bin`, pal);
const oam = await readMem(0x0000, 256, 'NesSpriteRam');
writeFileSync(`${outDir}/oam.bin`, oam);
const ram = await readMem(0x0000, 2048, 'NesMemory');
writeFileSync(`${outDir}/ram.bin`, ram);
const nz = (b) => b.reduce((a, x) => a + (x ? 1 : 0), 0);
console.log(`chr=${chr.length} nonzero=${nz(chr)} nt=${nt.length} nonzero=${nz(nt)} oam nonzero=${nz(oam)}`);
console.log('pal:', pal.toString('hex'));
await callTool('mesen_playback', { action: 'resume' });
