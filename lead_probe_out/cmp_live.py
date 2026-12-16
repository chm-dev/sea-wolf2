import sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct, decode_frame, load_scenario, CMAP
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
sc = load_scenario("title_attract")
img, meta = decode_frame(regions, sc["row_table"], next(f for f in sc["frames"] if f["f"]==1))
ref = Image.open(r"lead_probe_out/live_pmg_on.png").convert("RGB")   # live title capture
# crop active
ref = ref.crop((8,0,328,216))
same=0; tot=0; rows={}
for y in range(216):
    rs=0; rt=0
    for x in range(320):
        tot+=1; rt+=1
        if CMAP.get(img[y][x],(255,0,255)) == ref.getpixel((x,y)): same+=1; rs+=1
    rows[y]=(rs,rt)
print(f"match {same}/{tot} = {100*same/tot:.2f}%")
bad = [(y, rt-rs) for y,(rs,rt) in rows.items() if rs<rt]
print("rows with diffs:", [(y,n) for y,n in bad][:60])
