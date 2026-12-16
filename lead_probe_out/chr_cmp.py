import re
from pathlib import Path
txt = Path("src/nes/gfx_display_title.c").read_text()
m = re.search(r'gd_title_chr\s*\[[^\]]*\]\s*=\s*\{(.*?)\}', txt, re.S)
gen = [int(v,0) for v in re.findall(r'0x[0-9A-Fa-f]+|\d+', re.sub(r'/\*.*?\*/','',m.group(1),flags=re.S))]
raw = Path("lead_probe_out/nes_chr_head.txt").read_text().split("---")[0].split()
real = [int(x,16) for x in raw]
print("gen tiles", len(gen)//16, "real bytes", len(real))
for t in range(0, 8):
    g = gen[t*16:(t+1)*16]; r = real[t*16:(t+1)*16]
    print("tile", t, "match", g == r, "gen", g[:8], g[8:], "| real", r[:8], r[8:])
