// read title PPU tables (nametable/attr/palette) after load + settle
import { writeFileSync } from 'node:fs';
const PORT = '9117';
const MCP_URL = `http://127.0.0.1:${PORT}/mcp`;
let sessionId = null, nextId = 1;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
function parseSse(text) { const out=[]; for (const block of text.split(/\r?\n\r?\n/)) { const data = block.split(/\r?\n/).filter(l=>l.startsWith('data:')).map(l=>l.slice(5).trimStart()).join('\n'); if (data) out.push(JSON.parse(data)); } return out; }
async function post(body, useSession = true) { const headers={'Content-Type':'application/json',Accept:'application/json, text/event-stream'}; if (useSession && sessionId) headers['Mcp-Session-Id']=sessionId; const res=await fetch(MCP_URL,{method:'POST',headers,body:JSON.stringify(body)}); const txt=await res.text(); const sid=res.headers.get('mcp-session-id'); if (sid) sessionId=sid; if (!res.ok) throw new Error(`MCP HTTP ${res.status}: ${txt}`); return parseSse(txt); }
async function callTool(name, args = {}) { const m=await post({jsonrpc:'2.0',id:nextId++,method:'tools/call',params:{name,arguments:args}}); const msg=m.find(x=>x&&x.result); if(!msg) throw new Error(name+': '+(m.find(x=>x&&x.error)?.error?.message||'no result')); if(msg.result.isError) throw new Error(name+': '+(msg.result.content||[]).filter(c=>c.type==='text').map(c=>c.text).join('\n')); return {text:(msg.result.content||[]).filter(c=>c.type==='text').map(c=>c.text).join('\n'), images:(msg.result.content||[]).filter(c=>c.type==='image')}; }
await post({jsonrpc:'2.0',id:nextId++,method:'initialize',params:{protocolVersion:'2024-11-05',capabilities:{},clientInfo:{name:'probe',version:'1.0'}}}, false);
await post({jsonrpc:'2.0',method:'notifications/initialized',params:{}});
console.log('load:', (await callTool('mesen_load_rom',{filepath:'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\roms\\seawolf2.nes'})).text.trim().slice(0,80));
await sleep(2500);
await callTool('mesen_playback',{action:'pause'}); await sleep(300);
console.log('shot:', (await callTool('mesen_take_screenshot',{outputFile:'C:\\dev\\AI\\!ATARI_PORTS\\sea-wolf2\\lead_probe_out\\nes_mem_title.png'})).text.trim().slice(0,100));
const nt = (await callTool('mesen_read_memory',{address:'0x2000',length:192,memoryType:'NesPpuMemory'})).text;
const at = (await callTool('mesen_read_memory',{address:'0x23C0',length:64,memoryType:'NesPpuMemory'})).text;
const pal = (await callTool('mesen_read_memory',{address:'0x3F00',length:32,memoryType:'NesPpuMemory'})).text;
writeFileSync('lead_probe_out/nes_nt_top.txt', nt+'\n---ATTR---\n'+at+'\n---PAL---\n'+pal);
console.log('status:', (await callTool('mesen_get_status')).text.split('\n')[0]); console.log(nt.slice(0,600)); console.log('---'); console.log(pal.slice(0,300));
await callTool('mesen_playback',{action:'resume'});

