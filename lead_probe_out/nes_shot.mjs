// Lead real-frame gate: load ROM, settle, pause (frame stable), step one frame,
// screenshot. Optional: press START and settle in play for a HUD frame.
// Usage: node lead_probe_out/nes_shot.mjs <port> <outPng> [play]
import { writeFileSync } from 'node:fs';
const PORT = process.argv[2] || '9112';
const OUT = process.argv[3] || 'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\shots\\remediation\\gate_title_35col.png';
const MODE = process.argv[4] || 'title';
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
await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'lead-gate', version: '1.0' } } }, false);
await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });
const rom = 'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\roms\\seawolf2.nes';
console.log('load:', (await callTool('mesen_load_rom', { filepath: rom })).text.trim().slice(0, 100));
await sleep(2500);
if (MODE === 'play') {
  await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
  await sleep(400);
  await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
  await sleep(1800);
}
const s0 = (await callTool('mesen_get_status')).text.trim().split('\n')[0];
await callTool('mesen_playback', { action: 'pause' });
await sleep(400);
const a = (await callTool('mesen_get_status')).text.trim().split('\n')[0];
await sleep(600);
const b = (await callTool('mesen_get_status')).text.trim().split('\n')[0];
console.log('status:', s0);
console.log('paused A:', a);
console.log('paused B:', b);
await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
await sleep(200);
const shot = await callTool('mesen_take_screenshot', { outputFile: OUT });
console.log('screenshot:', shot.text.trim(), 'images:', shot.images.length);
if (shot.images.length) {
  writeFileSync(OUT, Buffer.from(shot.images[0].data, 'base64'));
  console.log('wrote', OUT);
}
await callTool('mesen_playback', { action: 'resume' });
