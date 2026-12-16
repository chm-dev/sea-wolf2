// Lead real-frame gate: load the rebuilt ROM on a fresh Mesen, settle, pause,
// check frame stable, step one frame, take a real screenshot.
// Usage: node tests/lead_gate_shot.mjs <rom> <outPng> [settleMs] [port]
import { writeFileSync } from 'node:fs';

const rom = process.argv[2];
const outFile = process.argv[3];
const settleMs = parseInt(process.argv[4] || '2500', 10);
const PORT = process.argv[5] || process.env.MESEN_PORT || '9100';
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
const lr = await callTool('mesen_load_rom', { filepath: rom });
console.log('load:', lr.text.trim().slice(0, 200));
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
await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
await sleep(200);
const shot = await callTool('mesen_take_screenshot', { outputFile: outFile });
console.log('screenshot:', shot.text.trim(), 'images:', shot.images.length);
if (shot.images.length) {
  writeFileSync(outFile, Buffer.from(shot.images[0].data, 'base64'));
  console.log('wrote', outFile);
}
await callTool('mesen_playback', { action: 'resume' });
