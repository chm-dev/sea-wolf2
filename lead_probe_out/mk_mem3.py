import re
from pathlib import Path
s = Path("lead_probe_out/nes_mem2.mjs").read_text()
s = s.replace("const nt = (await callTool('mesen_read_memory'", "console.log('shot:', (await callTool('mesen_take_screenshot',{outputFile:'C:\\\\dev\\\\AI\\\\!ATARI_PORTS\\\\sea-wolf2\\\\lead_probe_out\\\\nes_mem_title.png'})).text.trim().slice(0,100));\nconst nt = (await callTool('mesen_read_memory'")
Path("lead_probe_out/nes_mem3.mjs").write_text(s)
