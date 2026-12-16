// Lead: drive the running ROM with real input (START, then hold Right/A),
// capturing real screenshots at defined points, so the title-disappears
// and gameplay gates can be judged from the actual picture.
// Usage: node tests/lead_input_probe.mjs <tag> [port]
import { writeFileSync } from 'node:fs';
const tag = process.argv[2] || 'probe';
const PORT = process.argv[3] || '9100';
const MCP_URL = `http://127.0.0.1:${PORT}/mcp`;
const OUT = (n) => `C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\shots\\remediation\\${tag}_${n}.png`;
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
const lua = async (code, waitMs = 80) => (await callTool('mesen_run_lua_script', { code, waitMs, persistent: false })).text;
await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'lead', version: '1.0' } } }, false);
await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });

async function shot(name) {
  const r = await callTool('mesen_take_screenshot', { outputFile: OUT(name) });
  if (r.images.length) writeFileSync(OUT(name), Buffer.from(r.images[0].data, 'base64'));
  console.log('shot', name, '->', OUT(name));
}
const state = `local function g(a) return emu.read(a, emu.memType.nesMemory) end
local s = emu.getState()
emu.log(string.format('frame=%s pc=%04X mode=%d up_active=%d up_done=%d idx=%d timer=%02X score=%02X%02X%02X', tostring(s['frameCount']), s['cpu.pc'], g(0x43E+6), g(0x312), g(0x313), g(0x314), g(0x3087), g(0x43E), g(0x43E+2), g(0x43E+4)))`;

const status = async (label) => console.log(label, (await lua(state)).split('\n').filter((l) => l.startsWith('frame=')).join(' | '));

// boot -> title
await callTool('mesen_playback', { action: 'resume' });
await sleep(1500);
await callTool('mesen_playback', { action: 'pause' });
await shot('01_title');
await callTool('mesen_playback', { action: 'resume' });
await status('boot');

// START pulse
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await sleep(250);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await sleep(1200);
await callTool('mesen_playback', { action: 'pause' });
await shot('02_after_start');
await callTool('mesen_playback', { action: 'resume' });
await status('after START');

// hold Right 20 frames
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Right' });
await sleep(350);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await sleep(200);
await status('after Right');

// hold A (fire) 1.5 s
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'A' });
await sleep(1500);
await callTool('mesen_playback', { action: 'pause' });
await shot('03_after_fire');
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await callTool('mesen_playback', { action: 'resume' });
await sleep(300);
await status('after fire');
