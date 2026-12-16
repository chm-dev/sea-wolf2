/*
 * nes_stage5_shot.mjs - Stage 5 evidence screenshots.
 *
 * shots/stage5/nes_title.png    - attract/title after the NMI upload boot
 * shots/stage5/nes_play_hud.png - play scene with the HUD text rows written
 *                                 by the NMI dirty-tile queue
 *
 * Requires Mesen on http://localhost:9100/mcp (see info/MESEN_MCP_NOTES.md).
 * Run: node tests/nes_stage5_shot.mjs
 */
import fs from 'node:fs';
import path from 'node:path';
import { init, callTool, readBytes, writeBytes, sleep } from './mcp_client.mjs';

const ROM = path.resolve(process.env.NES_ROM ?? 'roms/seawolf2.nes');
const NOI = path.resolve(process.env.NES_NOI ?? 'roms/seawolf2.noi');

await init();
console.log('load:', (await callTool('mesen_load_rom', { filepath: ROM })).trim());
await sleep(1200);
await callTool('mesen_playback', { action: 'pause' });
const step = async n => { for (let i = 0; i < n; i++) await callTool('mesen_step', { cpuType: 'Nes', count: 1, stepType: 'PpuFrame' }); };
const rd16 = async a => { const b = await readBytes(a, 2); return b[0] | (b[1] << 8); };

/* the sym table comes from the caller's environment otherwise; read the .noi */
const SYMS = {};
for (const line of fs.readFileSync(NOI, 'utf8').split('\n')) {
    const m = line.match(/^DEF\s+(\S+)\s+0x([0-9A-Fa-f]+)/);
    if (m) SYMS[m[1]] = parseInt(m[2], 16);
}
const S = n => SYMS['_' + n];

/* boot: the title scene floods in across vblanks inside platform_boot */
let booted = -1;
for (let i = 0; i < 240; i++) {
    if ((await rd16(S('game_frames'))) > 0) { booted = i; break; }
    await step(1);
}
console.log('booted after', booted, 'extra frames');
await step(20);

fs.mkdirSync('shots/stage5', { recursive: true });
const tPath = path.resolve('shots/stage5/nes_title.png');
await callTool('mesen_take_screenshot', { outputFile: tPath });
console.log('title shot ->', tPath);

/* start a round, settle the scene flood, then poke a richer HUD state */
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: 'Start' });
await step(2);
await callTool('mesen_input_override', { action: 'set', port: 0, buttons: '' });
let seen = false, done = -1;
for (let i = 0; i < 420; i++) {
    const a = (await readBytes(S('up_active'), 1))[0];
    if (a) seen = true; else if (seen) { done = i; break; }
    await step(1);
}
console.log('play scene flooded in', done, 'frames');

const OS = S('sw_os'), ST = S('sw_st');
await writeBytes(OS + 0, [0x12, 0x00, 0x34, 0x00, 0x56, 0x00]);  /* may be re-derived */
await writeBytes(OS + 8, [0x01, 0x00, 0x00]);                    /* best = 000001 */
await writeBytes(ST + 0x87, [0x75]);                             /* timer 75 */
await writeBytes(ST + 0x41, [2]);                                /* p0 ammo 2 */
await writeBytes(S('gs_msg'), [1]);                              /* bonus message */
await writeBytes(ST + 0xAE, [0x25]);
await writeBytes(ST + 0xAF, [0x34]);                             /* threshold 3425 */
await step(24);                                                  /* HUD queue drain */

const pPath = path.resolve('shots/stage5/nes_play_hud.png');
await callTool('mesen_take_screenshot', { outputFile: pPath });
console.log('play+HUD shot ->', pPath);

for (const p of [tPath, pPath]) {
    const b = fs.readFileSync(p);
    console.log(path.basename(p) + ':', b.readUInt32BE(16) + 'x' + b.readUInt32BE(20));
}