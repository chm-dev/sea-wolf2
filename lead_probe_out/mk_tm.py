import re
from pathlib import Path
s = Path("lead_probe_out/nes_pal.mjs").read_text()
s = s.replace("const r = await callTool('mesen_get_palette');\nconsole.log(JSON.stringify(r).slice(0, 1500));", "for (const [x,y] of [[100,10],[100,30],[100,45],[100,60],[100,100],[100,150],[100,200]]) { const t = await callTool('mesen_get_tilemap_tile_info', {x, y, cpuType:'Nes'}); console.log(x, y, t.text.replace(/\\r?\\n/g,' | ').slice(0,400)); }")
Path("lead_probe_out/nes_tm.mjs").write_text(s)
