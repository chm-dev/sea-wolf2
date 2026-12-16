// Lead gameplay probe on the NES (MesenCE-MCP, real input over frames).
// Usage: node lead_probe_out/nes_gameplay_probe.mjs [port] [outdir]
import { writeFileSync, mkdirSync } from 'node:fs';
const PORT = process.argv[2] || '9111';
const OUT = process.argv[3] || 'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\lead_probe_out';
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

const rom = 'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\roms\\seawolf2.nes';
console.log('load:', (await callTool('mesen_load_rom', { filepath: rom })).text.trim().slice(0, 120));

// frame-stepped input: resume, wait N frames, pause.
async function frames(n) {
  await callTool('mesen_playback', { action: 'resume' });
  await sleep(Math.max(30, Math.ceil(n * 1000 / 60) + 40));
  await callTool('mesen_playback', { action: 'pause' });
  await sleep(60);
  await callTool('mesen_step', { cpuType: 'Nes', count: 0, stepType: 'PpuFrame' }).catch(() => {});
}
async function runFrames(n) {
  // exact frame count via Lua: resume and wait for n PPU frames using emu frame count.
  const start = await frameCount();
  await callTool('mesen_playback', { action: 'resume' });
  for (let i = 0; i < 400; i++) {
    await sleep(20);
    const fc = await frameCount();
    if (fc - start >= n) break;
  }
  await callTool('mesen_playback', { action: 'pause' });
  await sleep(40);
}
async function frameCount() {
  const t = await lua(`emu.log('FC '..tostring(emu.getState()['frameCount']))`, 60);
  const m = t.match(/FC (\d+)/); return m ? parseInt(m[1], 10) : -1;
}
async function snap(tag) {
  // dump NES RAM 0x3000-0x3100 mirror and 0x0400-0x0500 mirror
  const t = await lua(`local s = {} for a=0x038B,0x038B+0xB2 do s[#s+1]=string.format('%02X', emu.read(a, emu.memType.nesMemory)) end emu.log('S '..table.concat(s))`, 200);
  const m = t.match(/S ([0-9A-F]+)/);
  const s = m ? m[1] : '';
  const t2 = await lua(`local s = {} for a=0x043E,0x043E+0x0F do s[#s+1]=string.format('%02X', emu.read(a, emu.memType.nesMemory)) end emu.log('O '..table.concat(s))`, 200);
  const m2 = t2.match(/O ([0-9A-F]+)/);
  console.log(tag, 'frame', await frameCount());
  console.log(tag, 'S3000:', s);
  const img = await callTool('mesen_take_screenshot', { outputFile: `${OUT}\\nes_${tag}.png` });
  if (img.images.length) writeFileSync(`${OUT}\\nes_${tag}.png`, Buffer.from(img.images[0].data, 'base64'));
}

// boot 200 frames -> title
await runFrames(200);
await snap('title');

// START pulse: 6 frames down, then release
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await runFrames(6);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await runFrames(54);
await snap('play60');

// right 30
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Right' });
await runFrames(30);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await snap('right30');
// right+fire 20
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Right,A' });
await runFrames(20);
await snap('rightfire20');
await runFrames(15);
await snap('rightfire35');
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await runFrames(20);
await snap('released');

