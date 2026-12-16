import re
from pathlib import Path
txt = Path("src/nes/gfx_display_title.c").read_text()
def parse(name):
    m = re.search(re.escape(name) + r'\s*\[[^\]]*\]\s*=\s*\{(.*?)\}', txt, re.S)
    body = re.sub(r'/\*.*?\*/', '', m.group(1), flags=re.S)
    return [int(v,0) for v in re.findall(r'0x[0-9A-Fa-f]+|\d+', body)]
mp = parse("gd_title_map"); at = parse("gd_title_attr"); ch = parse("gd_title_chr"); pal = parse("gd_title_pal")
print("title pal", [hex(x) for x in pal])
for r in range(0, 7):
    print("gen row", r, mp[r*32:(r+1)*32])
print("gen attr[0..15]", [hex(x) for x in at[:16]])
print("tile0", ch[0:16], "tile3", ch[48:64], "tile5", ch[80:96])
# real dump
real = Path("lead_probe_out/nes_nt_top.txt").read_text()
nt = [int(x,16) for x in real.split("---ATTR---")[0].split()]
att = [int(x,16) for x in real.split("---ATTR---")[1].split("---PAL---")[0].split()]
print("real rows:")
for r in range(0,6):
    print("real row", r, nt[r*32:(r+1)*32])
print("real attr[0..15]", [hex(x) for x in att[:16]])
