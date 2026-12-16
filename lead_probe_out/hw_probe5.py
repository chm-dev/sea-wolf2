import sys, json
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18180.token')
al.boot(a, 320)
a.pause()
# read the current frame position / line
for i in range(3):
    a.frame(1)
    hw = a.hwstate()
    g = hw.get('gtia') or hw
    print(i, {k: g.get(k) for k in ('COLPM0','COLPM1','COLPM2','COLPM3','HPOSP0','HPOSP1','HPOSP2','HPOSP3','SIZEP0','GRACTL','PRIOR')})
a.close()
