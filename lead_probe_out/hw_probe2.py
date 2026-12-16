import sys, json
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-13816.token')
hw = a.hwstate()
g = hw.get('gtia') or hw
print('keys', list(g.keys())[:40])
for f in (0, 60, 120):
    a.frame(60)
    h = a.hwstate()['gtia'] if 'gtia' in a.hwstate() else a.hwstate()
    print(f, 'COLPM', h.get('COLPM0'), h.get('COLPM1'), 'SIZEP', h.get('SIZEP0'), 'HPOSP', h.get('HPOSP0'), 'PRIOR', h.get('PRIOR'))
print('HPOSP0-3:', [h.get(k) for k in ('HPOSP0','HPOSP1','HPOSP2','HPOSP3')])
a.close()
