// Lead: frame-stepped title -> SELECT (ENSiGN) -> OPTION (level) frames.
// Usage: node lead_probe_out/nes_flow_shot.mjs <port> <outdir>
import { writeFileSync } from 'node:fs';
const PORT = process.argv[2] || '9112';
const DIR = process.argv[3] || 'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\lead_probe_out';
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
const step = async n => { for (let i = 0; i < n; i++) await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' }); };
const lua = async (code, waitMs = 100) => (await callTool('mesen_run_lua_script', { code, waitMs, persistent: false })).text;
const ram = async () => {
  const t = await lua(`local s={} for a=0x043E,0x043E+0x0F do s[#s+1]=string.format('%02X', emu.read(a, emu.memType.nesMemory)) end emu.log('O '..table.concat(s))`, 200);
  return (t.match(/O ([0-9A-F]+)/) || [])[1];
};
async function shot(name) {
  await callTool('mesen_playback', { action: 'pause' });
  await sleep(300);
  await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
  await sleep(150);
  const r = await callTool('mesen_take_screenshot', { outputFile: `${DIR}\\${name}.png` });
  if (r.images.length) writeFileSync(`${DIR}\\${name}.png`, Buffer.from(r.images[0].data, 'base64'));
  console.log('shot', name);
}
await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'lead-flow', version: '1.0' } } }, false);
await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });
const rom = 'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\roms\\seawolf2.nes';
await callTool('mesen_load_rom', { filepath: rom });
await sleep(2500);
// RESET the console so the boot is deterministic (faucet: the ROM may be mid-attract otherwise)
await callTool('mesen_reset', { type: 'soft' });
await sleep(1200);
await callTool('mesen_playback', { action: 'pause' });
await sleep(300);
console.log('OS title', await ram());
// SELECT edge -> player toggle? (B = OPTION level in port: pad0 B toggles $04CE)
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'B' });
await step(4);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(20);
console.log('OS after B (level)', await ram());
await shot('flow_title_level1');
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Select' });
await step(4);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(20);
console.log('OS after SELECT (player)', await ram());
await shot('flow_title_p1');
