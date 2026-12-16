import sys
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18180.token')
a.pause()
# align to a frame boundary
a.frame(1)
prev=None
rows=[]
for i in range(262):
    hw = a.hwstate(); g = hw.get('gtia') or hw
    cur = (g.get('COLPM0'), g.get('COLPM1'), g.get('COLPM2'), g.get('COLPM3'), g.get('HPOSP0'), g.get('HPOSP1'), g.get('HPOSP2'), g.get('HPOSP3'))
    if cur != prev:
        rows.append((i, cur)); prev = cur
    a.scanlines(1); a.clock()
for r in rows: print(r)
a.close()
