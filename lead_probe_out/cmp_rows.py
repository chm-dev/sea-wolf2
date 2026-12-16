import sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct, decode_frame, load_scenario, CMAP
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
sc = load_scenario("title_attract")
img, meta = decode_frame(regions, sc["row_table"], next(f for f in sc["frames"] if f["f"]==1))
ref = Image.open(r"lead_probe_out/live_pmg_on.png").convert("RGB").crop((8,0,328,216))
for y in list(range(0,40))+list(range(128,216)):
    n = sum(1 for x in range(320) if CMAP.get(img[y][x],(255,0,255)) != ref.getpixel((x,y)))
    if n: print(y, n)
