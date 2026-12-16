import sys, json
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18180.token')
# run to frame 320 then pause; hwstate reads the state at current emulator cursor
a.frame(320)
a.pause()
for i in range(5):
    hw = a.hwstate()
    g = hw.get('gtia') or hw
    print(i, 'HPOSP0', g.get('HPOSP0'), 'HPOSP1', g.get('HPOSP1'), 'COLPM0', g.get('COLPM0'))
    a.scanlines(20)
    a.clock()
a.close()
