import sys
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18180.token')
a.pause()
# Align to the top of a frame, then step scanlines to y=160-180
a.frame(1)
# read status: cycles per line = 114
for i in range(262):
    if i in (0, 8, 32, 40, 48, 80, 128, 152, 160, 168, 176, 184, 192, 200):
        hw = a.hwstate(); g = hw.get('gtia') or hw
        print(i, 'COLPM', g.get('COLPM0'), g.get('COLPM1'), g.get('COLPM2'), g.get('COLPM3'), 'HPOSP', g.get('HPOSP0'), g.get('HPOSP1'), g.get('HPOSP2'), g.get('HPOSP3'))
    a.scanlines(1); a.clock()
a.close()
