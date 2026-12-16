import re
from pathlib import Path
s = Path("lead_probe_out/nes_mem.mjs").read_text()
s = s.replace("address:'0x0000',length:192,memoryType:'NesNametableRam'", "address:'0x2000',length:192,memoryType:'NesPpuMemory'")
s = s.replace("address:'0x03C0',length:64,memoryType:'NesNametableRam'", "address:'0x23C0',length:64,memoryType:'NesPpuMemory'")
s = s.replace("address:'0x00',length:32,memoryType:'NesPaletteRam'", "address:'0x3F00',length:32,memoryType:'NesPpuMemory'")
s = s.replace("console.log(nt.slice(0,600));", "console.log('status:', (await callTool('mesen_get_status')).text.split('\\n')[0]); console.log(nt.slice(0,600));")
Path("lead_probe_out/nes_mem2.mjs").write_text(s)
