// Lead: title-page runtime state check (OPTION -> ENSIGN rank, high score).
// Self-contained MCP client; frame-stepped (deterministic).
// Usage: node lead_probe_out/nes_title_flow.mjs <port> <outdir>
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
  for (let attempt = 0; attempt < 5; attempt++) {
    try {
      const res = await fetch(MCP_URL, { method: 'POST', headers, body: JSON.stringify(body) });
      const text = await res.text();
      const sid = res.headers.get('mcp-session-id'); if (sid) sessionId = sid;
      if (!res.ok) throw new Error(`MCP HTTP ${res.status}: ${text}`);
      return parseSse(text);
    } catch (e) {
      if (attempt === 4) throw e;
      await sleep(500);
    }
  }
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
await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'lead-flow', version: '1.0' } } }, false);
await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });
const rom = 'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\roms\\seawolf2.nes';
console.log('load:', (await callTool('mesen_load_rom', { filepath: rom })).text.slice(0, 80));
await sleep(2500);
await callTool('mesen_playback', { action: 'pause' });
await sleep(400);
const st = (await callTool('mesen_get_status')).text.split('\n')[0];
console.log('status:', st);
const ram = async () => {
  const t = await lua(`local s={} for a=0x043E,0x043E+0x0F do s[#s+1]=string.format('%02X', emu.read(a, emu.memType.nesMemory)) end emu.log('O '..table.concat(s))`, 200);
  return (t.match(/O ([0-9A-F]+)/) || [])[1];
};
console.log('OS0', await ram());
// press B (pad0 = OPTION/level toggle in the port) for 3 frames
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'B' });
await step(3);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(20);
console.log('OS after B (level toggle)', await ram());
const shot = await callTool('mesen_take_screenshot', { outputFile: `${DIR}\\flow_title_ensign.png` });
if (shot.images.length) {
  const { writeFileSync } = await import('node:fs');
  writeFileSync(`${DIR}\\flow_title_ensign.png`, Buffer.from(shot.images[0].data, 'base64'));
  console.log('wrote flow_title_ensign.png');
}
