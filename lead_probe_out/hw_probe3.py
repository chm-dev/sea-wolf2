import sys, json
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-13816.token')
hw = a.hwstate()
g = hw.get('gtia') or hw
print('HPOSP', [g.get(k) for k in ('HPOSP0','HPOSP1','HPOSP2','HPOSP3')])
print('COLPM', [g.get(k) for k in ('COLPM0','COLPM1','COLPM2','COLPM3')])
print('SIZEP', [g.get(k) for k in ('SIZEP0','SIZEP1','SIZEP2','SIZEP3')], 'PRIOR', g.get('PRIOR'), 'GRACTL', g.get('GRACTL'))
print('GRAFP', [g.get(k) for k in ('GRAFP0','GRAFP1','GRAFP2','GRAFP3')])
# dam / vdel
print('VDELAY', g.get('VDELAY'))
a.close()
