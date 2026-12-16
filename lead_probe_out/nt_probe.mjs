// probe: after START, read NT row25/26 and the HUD ring/shadow state
const MCP_URL = `http://127.0.0.1:9113/mcp`;
let sessionId = null, nextId = 1;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function parseSse(text) { const out = []; for (const block of text.split(/\r?\n\r?\n/)) { const data = block.split(/\r?\n/).filter((l) => l.startsWith('data:')).map((l) => l.slice(5).trimStart()).join('\n'); if (data) out.push(JSON.parse(data)); } return out; }
async function post(body, useSession = true) { const headers = { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream' }; if (useSession && sessionId) headers['Mcp-Session-Id'] = sessionId; const res = await fetch(MCP_URL, { method: 'POST', headers, body: JSON.stringify(body) }); const text = await res.text(); const sid = res.headers.get('mcp-session-id'); if (sid) sessionId = sid; return parseSse(text); }
async function callTool(name, args = {}) { const messages = await post({ jsonrpc: '2.0', id: nextId++, method: 'tools/call', params: { name, arguments: args } }); const msg = messages.find((m) => m && m.result); if (!msg) throw new Error(name + ' no result'); if (msg.result.isError) throw new Error(name + ' error'); const content = msg.result.content || []; return { text: content.filter((c) => c.type === 'text').map((c) => c.text).join('\n'), images: content.filter((c) => c.type === 'image') }; }
const step = async n => { for (let i = 0; i < n; i++) await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' }); };
const lua = async (code) => (await callTool('mesen_run_lua_script', { code, waitMs: 150, persistent: false })).text;
await post({ jsonrpc: '2.0', id: nextId++, method: 'initialize', params: { protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'lead-probe', version: '1' } } }, false);
await post({ jsonrpc: '2.0', method: 'notifications/initialized', params: {} });
console.log('load', (await callTool('mesen_load_rom', { filepath: 'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\roms\\seawolf2.nes' })).text.slice(0, 60));
await sleep(2500);
await callTool('mesen_playback', { action: 'pause' });
await sleep(300);
const row = async (r) => (await lua(`local s={} for c=0,31 do s[#s+1]=string.format('%02X', emu.read(r*32+c, emu.memType.nesNametableRam)) end emu.log('R'..r..' '..table.concat(s))`)).match(/R\d+ ([0-9A-F]+)/)[1];
console.log('title NT25', (await row(25)).slice(0, 40));
console.log('title NT26', (await row(26)).slice(0, 40));
// START
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await step(4);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
await step(60);
console.log('play NT25', (await row(25)).slice(0, 60));
console.log('play NT26', (await row(26)).slice(0, 60));
const st = await lua(`emu.log('S '..string.format('%02X %02X %02X %02X', emu.read(0x43E+6, emu.memType.nesMemory), emu.read(0x43E+8, emu.memType.nesMemory), emu.read(0x38B+0x87, emu.memType.nesMemory), emu.read(0x38B+0x8D, emu.memType.nesMemory)))`);
console.log('state', st.match(/S ([0-9A-F ]+)/)[1]);
