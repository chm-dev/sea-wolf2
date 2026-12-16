const PORT='9117'; const MCP_URL=`http://127.0.0.1:${PORT}/mcp`; let sessionId=null, nextId=1;
function parseSse(text){const out=[];for(const block of text.split(/\r?\n\r?\n/)){const data=block.split(/\r?\n/).filter(l=>l.startsWith('data:')).map(l=>l.slice(5).trimStart()).join('\n');if(data)out.push(JSON.parse(data));}return out;}
async function post(body,useSession=true){const headers={'Content-Type':'application/json',Accept:'application/json, text/event-stream'};if(useSession&&sessionId)headers['Mcp-Session-Id']=sessionId;const res=await fetch(MCP_URL,{method:'POST',headers,body:JSON.stringify(body)});const txt=await res.text();const sid=res.headers.get('mcp-session-id');if(sid)sessionId=sid;if(!res.ok)throw new Error(`MCP HTTP ${res.status}: ${txt}`);return parseSse(txt);}
async function callTool(name,args={}){const m=await post({jsonrpc:'2.0',id:nextId++,method:'tools/call',params:{name,arguments:args}});const msg=m.find(x=>x&&x.result);if(!msg)throw new Error(name+': '+(m.find(x=>x&&x.error)?.error?.message||'no result'));if(msg.result.isError)throw new Error(name+': '+(msg.result.content||[]).filter(c=>c.type==='text').map(c=>c.text).join('\n'));return {text:(msg.result.content||[]).filter(c=>c.type==='text').map(c=>c.text).join('\n')};}
await post({jsonrpc:'2.0',id:nextId++,method:'initialize',params:{protocolVersion:'2024-11-05',capabilities:{},clientInfo:{name:'probe',version:'1.0'}}},false);
await post({jsonrpc:'2.0',method:'notifications/initialized',params:{}});
const r = await callTool('mesen_get_palette', {cpuType:'Nes'});
console.log('PAL:', JSON.stringify(r).slice(0, 1200));
const t = await callTool('mesen_get_tilemap_info', {cpuType:'Nes'});
console.log('TM:', JSON.stringify(t).slice(0, 1200));
