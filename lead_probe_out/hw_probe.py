import sys
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-13816.token')
al.boot(a, 320)
import json
hw = a.hwstate()
print(json.dumps({k:v for k,v in hw.items() if 'gtia' in k.lower() or 'GTIA' in k}, indent=1)[:2000])
# also try reading D000..D01F via peek (debug-safe)
print('peek D000-D01F:', a.peek(0xD000, 0x20).hex())
a.close()
