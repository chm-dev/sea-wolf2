// Lead's PPU probe: while the emulator shows the real frame, read the PPU
// registers/state and memory (palette, nametable, CHR, OAM) and dump them.
// Usage: node tests/lead_ppu_probe.mjs <outdir> [port]
import { writeFileSync, mkdirSync } from 'node:fs';

const outDir = process.argv[2];
const PORT = process.argv[3] || '9100';
const MCP_URL = `http://127.0.0.1:${PORT}/mcp`;
mkdirSync(outDir, { recursive: true });
let sessionId = null;
let nextId = 1;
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
  const sid = res.headers.get('mcp-session-id');
  if (sid) sessionId = sid;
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
async function readMem(addr, len, type) {
  const t = await callTool('mesen_read_memory', { address: `0x${addr.toString(16)}`, length: len, memoryType: type });
  return Buffer.from(t.trim().split(/\s+/).filter(Boolean).map((h) => parseInt(h, 16)));
}
async function init() {
  await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'lead-probe', version: '1.0' } } }, false);
  await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });
}

await init();
await callTool('mesen_playback', { action: 'pause' });
await sleep(300);
const ppu = await callTool('mesen_get_state', { component: 'ppu', cpuType: 'Nes' });
console.log('PPU STATE:', ppu);
const cpu = await callTool('mesen_get_state', { component: 'cpu', cpuType: 'Nes' });
console.log('CPU STATE:', cpu);
const pal = await readMem(0x0000, 32, 'NesPaletteRam');
console.log('PALETTE RAM 3F00-3F1F:', pal.toString('hex').match(/../g).join(' '));
writeFileSync(`${outDir}/ppu_state.txt`, `PPU STATE: ${ppu}\nCPU STATE: ${cpu}\nPALETTE RAM: ${pal.toString('hex')}\n`);
const chr = await readMem(0x0000, 0x2000, 'NesChrRam');
writeFileSync(`${outDir}/chr.bin`, chr);
const nt = await readMem(0x0000, 0x800, 'NesNametableRam');
writeFileSync(`${outDir}/nametable.bin`, nt);
const oam = await readMem(0x0000, 256, 'NesSpriteRam');
writeFileSync(`${outDir}/oam.bin`, oam);
const ram = await readMem(0x0000, 0x800, 'NesMemory');
writeFileSync(`${outDir}/ram.bin`, ram);
function nz(buf) { let c = 0; for (const b of buf) if (b) c++; return c; }
console.log(`chr nonzero=${nz(chr)}/8192  nt nonzero=${nz(nt)}/4096  oam nonzero=${nz(oam)}/256  ram nonzero=${nz(ram)}/2048`);
console.log('NT[0..63]:', nt.subarray(0, 64).toString('hex').match(/../g).join(' '));
console.log('OAM[0..63]:', oam.subarray(0, 64).toString('hex').match(/../g).join(' '));
console.log('CHR[0..31]:', chr.subarray(0, 32).toString('hex').match(/../g).join(' '));
console.log('CHR[1000..1039]:', chr.subarray(0x1000, 0x1028).toString('hex').match(/../g).join(' '));
console.log('RAML', ram.subarray(0x300, 0x340).toString('hex').match(/../g).join(' '));
// PPU registers via Lua (emu.getState exposes ppu.* keys)
const lua = `
local s = emu.getState()
local keys = {'ppu.control','ppu.mask','ppu.status','ppu.oamAddr','ppu.scrollX','ppu.scrollY','ppu.bgPatternAddr','ppu.spritePatternAddr','ppu.backgroundPatternAddr','ppu.verticalMirroring','ppu.frameCount'}
for _,k in ipairs(keys) do emu.log('PPUKEY '..k..'='..tostring(s[k])) end
local all = {}
for k,v in pairs(s) do if k:sub(1,4)=='ppu.' then all[#all+1]=k..'='..tostring(v) end end
table.sort(all)
emu.log('PPUALL '..table.concat(all,' ; '))
`;
const luaOut = await callTool('mesen_run_lua_script', { code: lua, waitMs: 300, persistent: false });
console.log('LUA:', luaOut);
// CPU RAM view: also dump $2000-$2030 mirror region used for ZP? (NesMemory is CPU view)
console.log('ZP[0..63]:', ram.subarray(0, 64).toString('hex').match(/../g).join(' '));
await callTool('mesen_playback', { action: 'resume' });
