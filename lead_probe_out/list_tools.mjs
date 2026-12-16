const MCP_URL = "http://127.0.0.1:9111/mcp";
let sessionId = null, nextId = 1;
function parseSse(text) { const out = []; for (const block of text.split(/\r?\n\r?\n/)) { const data = block.split(/\r?\n/).filter(l => l.startsWith("data:")).map(l => l.slice(5).trimStart()).join("\n"); if (data) out.push(JSON.parse(data)); } return out; }
async function post(body, useSession = true) { const headers = { "Content-Type": "application/json", Accept: "application/json, text/event-stream" }; if (useSession && sessionId) headers["Mcp-Session-Id"] = sessionId; const res = await fetch(MCP_URL, { method: "POST", headers, body: JSON.stringify(body) }); const text = await res.text(); const sid = res.headers.get("mcp-session-id"); if (sid) sessionId = sid; return parseSse(text); }
await post({ jsonrpc: "2.0", id: nextId++, method: "initialize", params: { protocolVersion: "2024-11-05", capabilities: {}, clientInfo: { name: "lead", version: "1.0" } } }, false);
await post({ jsonrpc: "2.0", method: "notifications/initialized", params: {} });
const r = await post({ jsonrpc: "2.0", id: nextId++, method: "tools/list", params: {} });
const tools = r.find(m => m && m.result).result.tools;
for (const t of tools) console.log(t.name, "-", (t.description||"").slice(0,110).replace(/\n/g," "));
