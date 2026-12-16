// Lead's gate-0 probe: bare MCP client (no startGame helper), pause, frame-step,
// take a real Mesen screenshot of the boot (title) screen and print status.
// Args: <outfile.png> [settleMs] [port]
import { writeFileSync } from 'node:fs';

const PORT = process.argv[4] || process.env.MESEN_PORT || '9100';
const MCP_URL = `http://127.0.0.1:${PORT}/mcp`;
const outFile = process.argv[2];
const settleMs = parseInt(process.argv[3] || '3000', 10);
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
  const text = (msg.result.content || []).filter((c) => c.type === 'text').map((c) => c.text).join('\n');
  const images = (msg.result.content || []).filter((c) => c.type === 'image');
  return { text, images };
}
async function init() {
  await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'lead-probe', version: '1.0' } } }, false);
  await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });
}

await init();
console.log('status:', (await callTool('mesen_get_status')).text.trim());
await sleep(settleMs);
console.log('status after settle:', (await callTool('mesen_get_status')).text.trim());
// pause so the frame is stable, then step one frame and screenshot
await callTool('mesen_playback', { action: 'pause' });
await sleep(300);
const s1 = (await callTool('mesen_get_status')).text.trim();
await sleep(500);
const s2 = (await callTool('mesen_get_status')).text.trim();
console.log('paused status A:', s1);
console.log('paused status B:', s2);
const shot = await callTool('mesen_take_screenshot', { outputFile: outFile });
console.log('screenshot:', shot.text.trim(), 'images:', shot.images.length);
if (shot.images.length) {
  writeFileSync(outFile, Buffer.from(shot.images[0].data, 'base64'));
  console.log('wrote bytes from image block:', outFile);
}
await callTool('mesen_playback', { action: 'resume' });
