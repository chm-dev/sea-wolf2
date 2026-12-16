import sys, json, time
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
from PIL import Image
from io import BytesIO
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18200.token')
# make sure we are in the title (boot was run by live1.py). Advance a few frames.
a.pause()
a.frame(60); a.clock()
a.pause()
# save screenshot of settled title frame
shot = a.screenshot()
open(r'lead_probe_out/live_title.png','wb').write(shot)
im = Image.open(BytesIO(shot)).convert('RGB')
print("shot size", im.size)
# advance to just after vblank start: step cycles until beam_y <= 4
for _ in range(400):
    an = a.antic()
    if int(an['beam_y']) <= 4:
        break
    a.cycles(114); a.clock()
an = a.antic(); print("start beam", an['beam_y'], an['beam_x'])
rows = []
for i in range(262):
    an = a.antic(); p = a.pmg()
    rows.append((int(an['beam_y']), int(an['beam_x']), p))
    a.cycles(114); a.clock()
# summarize: print scanlines where pmg state changes
prev = None
for by, bx, p in rows:
    key = (tuple(p['hposp']), tuple(p['sizep']), tuple(p['colpm']), tuple(p['colpf']), p['colbk'], p['prior'], p['gractl'], p['vdelay'])
    if key != prev:
        print(by, bx, "hposp", p['hposp'], "sizep", p['sizep'], "colpm", p['colpm'], "colpf", p['colpf'], "colbk", p['colbk'], "prior", p['prior'], "gractl", p['gractl'])
        prev = key
json.dump([(by,bx,p) for by,bx,p in rows], open(r'lead_probe_out/live_walk.json','w'))
