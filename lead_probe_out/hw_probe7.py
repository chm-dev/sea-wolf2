import sys, json
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18180.token')
a.frame(320); a.pause()
# scan one full frame in 4-scanline steps
prev = None
for i in range(262//2):
    hw = a.hwstate(); g = hw.get('gtia') or hw
    cur = (g.get('COLPM0'), g.get('HPOSP0'), g.get('HPOSP1'), g.get('COLPM2'), g.get('HPOSP2'))
    if cur != prev:
        print(i*2, 'line~', cur)
        prev = cur
    a.scanlines(2); a.clock()
a.close()
