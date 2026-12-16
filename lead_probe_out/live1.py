import sys, json
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18200.token')
al.boot(a)
a.pause()
print("ANTIC", json.dumps(a.antic(), default=str)[:600])
print("PMG", json.dumps(a.pmg(), default=str)[:800])
a.close()
