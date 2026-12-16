// Lead real-frame gate: after the ROM is loaded and the title settled, press
// START, wait for the play scene, pause, step one frame, screenshot.
// Usage: node tests/lead_gate_play.mjs <outPng> [settleMs] [port]
import { writeFileSync } from 'node:fs';

const outFile = process.argv[2];
const settleMs = parseInt(process.argv[3] || '2000', 10);
const PORT = process.argv[4] || process.env.MESEN_PORT || '9100';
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
await callTool('mesen_playback', { action: 'resume' });
await sleep(500);
// press START (hold ~6 frames then release)
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await sleep(400);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await sleep(settleMs);
await callTool('mesen_playback', { action: 'pause' });
await sleep(500);
const a = (await callTool('mesen_get_status')).text.trim();
await sleep(500);
const b = (await callTool('mesen_get_status')).text.trim();
console.log('paused A:', a.split('\n')[0]);
console.log('paused B:', b.split('\n')[0]);
await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
await sleep(200);
const shot = await callTool('mesen_take_screenshot', { outputFile: outFile });
console.log('screenshot:', shot.text.trim(), 'images:', shot.images.length);
if (shot.images.length) {
  writeFileSync(outFile, Buffer.from(shot.images[0].data, 'base64'));
  console.log('wrote', outFile);
}
await callTool('mesen_playback', { action: 'resume' });
