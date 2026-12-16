// Lead: after a hard reset of the loaded ROM, wait N frames, pause, look at
// the PPU state and take a screenshot. This checks whether the flat blue is
// the steady state or whether something changes over time.
// Usage: node tests/lead_post_reset_probe.mjs <framesToWait> <outTag> [port]
import { writeFileSync } from 'node:fs';
const waitFrames = parseInt(process.argv[2] || '120', 10);
const tag = process.argv[3] || 'probe';
const PORT = process.argv[4] || '9100';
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
const lua = async (code, waitMs = 100) => (await callTool('mesen_run_lua_script', { code, waitMs, persistent: false })).text;
await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'lead', version: '1.0' } } }, false);
await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });

const state = `local function g(a) return emu.read(a, emu.memType.nesMemory) end
local s = emu.getState()
emu.log(string.format('frame=%s pc=%04X sl=%s cy=%s 22=%d up_active=%d up_done=%d idx=%d vblanks=%d', tostring(s['frameCount']), s['cpu.pc'], tostring(s['ppu.scanline']), tostring(s['ppu.cycle']), g(0x22), g(0x312), g(0x313), g(0x314), g(0x31F)+g(0x320)*256))`;

await callTool('mesen_playback', { action: 'pause' });
await callTool('mesen_reset', { type: 'hard' });
await callTool('mesen_playback', { action: 'resume' });
console.log('reset done; waiting frames via real time (60fps =>', waitFrames, 'frames ≈', Math.round(waitFrames / 60 * 1000), 'ms)');
await sleep(Math.round(waitFrames / 60 * 1000) + 200);
await callTool('mesen_playback', { action: 'pause' });
await sleep(300);
console.log((await lua(state)).trim());
const absShot = `C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\shots\\remediation\\${tag}.png`;
const shot = await callTool('mesen_take_screenshot', { outputFile: absShot });
console.log('shot:', shot.text.trim());
if (shot.images.length) writeFileSync(absShot, Buffer.from(shot.images[0].data, 'base64'));
// count non-backdrop pixels in the PNG via a quick zlib-free approach: use the raw PPU state instead
const luaCols = `local c={} for a=0x1000,0x1FFF do local v=emu.read(a, emu.memType.nesChrRam) if v~=0 then c[v]=(c[v] or 0)+1 end end emu.log('chr nonzero='..tostring((function() local n=0 for a=0x1000,0x1FFF do if emu.read(a, emu.memType.nesChrRam)~=0 then n=n+1 end end return n end)()))`;
console.log((await lua(luaCols, 500)).trim());
await callTool('mesen_playback', { action: 'resume' });
