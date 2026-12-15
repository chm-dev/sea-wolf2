/*
 * Lead verification / measurement for the Stage 0 NES feasibility spike.
 * Requires Mesen on http://localhost:9100/mcp and build/feasibility/seawolf_spike.nes.
 *
 * node tests/verify_feasibility_spike.mjs [frames]
 *
 * Measures (via Lua callbacks on .noi symbols): NMI entry, mark_a (after vsync),
 * sprite-0 hit, kernel done, NMI->NMI frame, free windows, and the scanline/dot
 * range of $2005/$2006/$2007 writes while the kernel runs.
 */
import fs from 'node:fs';
import path from 'node:path';
import { init, callTool, readBytes, writeBytes, sleep, symbolsFromNoi, requireSymbol } from './mcp_client.mjs';

const FRAMES = Number(process.argv[2] ?? 60);
const MODE = process.argv[3] === undefined ? null : Number(process.argv[3]);
const ROM = path.resolve(process.env.SPIKE_ROM ?? 'build/feasibility/seawolf_spike.nes');
const NOI = path.resolve(process.env.SPIKE_NOI ?? 'build/feasibility/seawolf_spike.noi');
const SYM = symbolsFromNoi(NOI);
const S = n => requireSymbol(SYM, n);

async function stepFrames(n) {
    for (let i = 0; i < n; i++) {
        await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' });
    }
}

const names = [
    'nmi_to_a', 'win_a', 'band', 'win_b', 'frame',
    'hit_sl', 'hit_dot', 'done_sl', 'done_dot',
    'nmi_sl', 'w2005_dot', 'w2005_sl', 'w2006b_dot', 'w2007_dot', 'w2007_sl', 'w2007_count',
    'main_work', 'sprite_update',
];

const lua = `
local A_NMI = emu.read(0xFFFA, emu.memType.nesMemory) + 256 * emu.read(0xFFFB, emu.memType.nesMemory)
local A_MARKA, A_MARKB, A_HIT, A_DONE = ${S('mark_a')}, ${S('mark_b')}, ${S('k_hit')}, ${S('k_done')}
local A_KERNEL = ${S('spike_kernel')}
local names = {${names.map(n => `'${n}'`).join(',')}}
local st = {}
for i, n in ipairs(names) do st[n] = {65535, 0} end
local function upd(n, v) local s = st[n]; if v < s[1] then s[1] = v end; if v > s[2] then s[2] = v end end
local t = {}
local inband = false
local wc, tog = 0, 0
local frames = 0
local function now() local s = emu.getState(); return s["cpu.cycleCount"], s["ppu.scanline"], s["ppu.cycle"] end
emu.addMemoryCallback(function()
  local c, sl = now()
  if t.markb then upd('win_b', c - t.markb) end
  if t.nmi then upd('frame', c - t.nmi) end
  upd('nmi_sl', sl)
  t.nmi = c; t.markb = nil
end, emu.callbackType.exec, A_NMI)
emu.addMemoryCallback(function()
  local c = now()
  if t.nmi then upd('nmi_to_a', c - t.nmi) end
  t.marka = c
end, emu.callbackType.exec, A_MARKA)
emu.addMemoryCallback(function()
  local c = now()
  if t.marka then upd('sprite_update', c - t.marka) end
  t.kernel = c
end, emu.callbackType.exec, A_KERNEL)
emu.addMemoryCallback(function()
  local c, sl, dot = now()
  if t.marka then upd('win_a', c - t.marka) end
  upd('hit_sl', sl); upd('hit_dot', dot)
  t.hit = c; inband = true; wc = 0
end, emu.callbackType.exec, A_HIT)
emu.addMemoryCallback(function()
  local c, sl, dot = now()
  if t.hit then upd('band', c - t.hit) end
  inband = false
  upd('done_sl', sl); upd('done_dot', dot); upd('w2007_count', wc)
end, emu.callbackType.exec, A_DONE)
emu.addMemoryCallback(function()
  local c = now()
  if t.marka then upd('main_work', c - t.marka) end
  t.markb = c
  frames = frames + 1
end, emu.callbackType.exec, A_MARKB)
emu.addMemoryCallback(function(addr, value)
  if not inband then return end
  local c, sl, dot = now()
  if addr == 0x2005 then upd('w2005_dot', dot); upd('w2005_sl', sl)
  elseif addr == 0x2006 then tog = 1 - tog; if tog == 0 then upd('w2006b_dot', dot) end
  elseif addr == 0x2007 then upd('w2007_dot', dot); upd('w2007_sl', sl); wc = wc + 1 end
end, emu.callbackType.write, 0x2005, 0x2007)
emu.addEventCallback(function()
  local base = 0x1F00
  for i, n in ipairs(names) do
    local s = st[n]
    for j = 1, 2 do
      local v = s[j]; if v > 65535 then v = 65535 end
      emu.write(base, v & 255, emu.memType.nesChrRam)
      emu.write(base + 1, v >> 8, emu.memType.nesChrRam)
      base = base + 2
    end
  end
  emu.write(0x1FF0, frames & 255, emu.memType.nesChrRam)
  emu.write(0x1FF1, (frames >> 8) & 255, emu.memType.nesChrRam)
end, emu.eventType.endFrame)
emu.log('armed nmi=' .. string.format('%04X', A_NMI) .. ' mark_a=' .. string.format('%04X', A_MARKA))
`;

await init();
console.log(await callTool('mesen_load_rom', { filepath: ROM }));
await sleep(1500);
console.log(await callTool('mesen_playback', { action: 'pause' }));
await stepFrames(20);
if (MODE !== null) {
    if (SYM.spike_mode === undefined && SYM._spike_mode === undefined) {
        throw new Error('spike_mode symbol not found in .noi');
    }
    await writeBytes(S('spike_mode'), [MODE]);
    await stepFrames(5);
}
const log = await callTool('mesen_run_lua_script', { code: lua, waitMs: 300, persistent: true });
console.log('lua:', String(log).slice(0, 200));
await stepFrames(2);
await stepFrames(FRAMES);
const raw = await readBytes(0x1F00, 256, 'NesChrRam');
const res = { mode: MODE, frames_profiled: raw[0xF0] | (raw[0xF1] << 8) };
names.forEach((n, i) => {
    const o = i * 4;
    res[n] = { min: raw[o] | (raw[o + 1] << 8), max: raw[o + 2] | (raw[o + 3] << 8) };
});
console.log(JSON.stringify(res, null, 1));
fs.mkdirSync(path.resolve('tests/data'), { recursive: true });
const suffix = MODE === null ? '' : `_mode${MODE}`;
fs.writeFileSync(path.resolve(`tests/data/nes_spike_probe${suffix}.json`), JSON.stringify(res, null, 1));
fs.mkdirSync(path.resolve('shots/stage0'), { recursive: true });
const shot = path.resolve(`shots/stage0/nes_spike_verified${suffix}.png`);
console.log(await callTool('mesen_take_screenshot', { outputFile: shot }));
console.log('screenshot', shot);
try { await callTool('mesen_remove_lua_script', { scriptId: 1 }); } catch { /* ignore */ }
