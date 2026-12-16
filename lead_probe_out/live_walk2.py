import sys
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18200.token')
a.frame(1); a.clock(); a.pause()
for _ in range(300):
    an = a.antic()
    bx = int(an['beam_x'])
    if bx < 20:
        break
    a.cycles(10); a.clock()
else:
    print("no boundary; bx=", bx)
an = a.antic(); bx = int(an['beam_x'])
a.cycles(90 - bx); a.clock()
an = a.antic(); print("start", an['beam_y'], an['beam_x'])
rows = []
for i in range(262):
    an = a.antic(); by = int(an['beam_y']); bx = int(an['beam_x'])
    p = a.pmg()
    rows.append((by, bx, p))
    a.cycles(114); a.clock()
prev = None
for by, bx, p in rows:
    key = (tuple(p['hposp']), tuple(p['sizep']), tuple(p['colpm']), tuple(p['colpf']), p['colbk'])
    if key != prev:
        print(by, bx, "hposp", p['hposp'], "colpm", p['colpm'], "colpf", p['colpf'], "colbk", p['colbk'])
        prev = key
