import re
from pathlib import Path
s = Path("lead_probe_out/nes_mem2.mjs").read_text()
s = s.replace("const nt = (await callTool('mesen_read_memory',{address:'0x2000',length:192,memoryType:'NesPpuMemory'})).text;", "const nt = (await callTool('mesen_read_memory',{address:'0x1000',length:256,memoryType:'NesPpuMemory'})).text;")
s = s.replace("lead_probe_out/nes_nt_top.txt", "lead_probe_out/nes_chr_head.txt")
Path("lead_probe_out/nes_chr.mjs").write_text(s)
