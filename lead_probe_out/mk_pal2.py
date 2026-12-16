import re
from pathlib import Path
s = Path("lead_probe_out/nes_pal.mjs").read_text()
s = s.replace("const r = await callTool('mesen_get_palette');\nconsole.log(JSON.stringify(r).slice(0, 1500));", "const r = await callTool('mesen_get_palette', {cpuType:'Nes'});\nconsole.log('PAL:', JSON.stringify(r).slice(0, 1200));\nconst t = await callTool('mesen_get_tilemap_info', {cpuType:'Nes'});\nconsole.log('TM:', JSON.stringify(t).slice(0, 1200));")
Path("lead_probe_out/nes_pal2.mjs").write_text(s)
