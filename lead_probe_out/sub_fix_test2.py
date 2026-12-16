import sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
import analyse_display as A
from analyse_display import reconstruct, load_scenario
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
sc = load_scenario("title_attract")
fs = next((f for f in sc["frames"] if f["f"]==1), None)
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))
img0, _ = A.decode_frame(regions, sc["row_table"], fs)
def mism(img):
    bad=0
    for r in (20,21,22,23):
        for y in range(r*8, r*8+8):
            for x in range(320):
                if A.CMAP.get(img[y][x], (255,0,255)) != ref.getpixel((x,y)): bad += 1
    return bad
print("current", mism(img0))
A.REG_SCHEDULE.append((160, "PF1", 0x00))
A.REG_SCHEDULE.append((192, "PF1", 0x04))
img,_ = A.decode_frame(regions, sc["row_table"], fs)
print("PF1=0 160..191", mism(img))
A.REG_SCHEDULE.pop(); A.REG_SCHEDULE.pop()
# and the whole screen mismatch
def mismall(img):
    bad=0
    for y in range(216):
        for x in range(320):
            if A.CMAP.get(img[y][x], (255,0,255)) != ref.getpixel((x,y)): bad += 1
    return bad
print("current all", mismall(img0))
