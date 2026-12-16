import sys, json
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18200.token')
a.pause(); a.frame(1); a.clock(); a.pause()
open(r'lead_probe_out/live_pmg_on.png','wb').write(a.screenshot())
# turn P/M DMA off, let one frame render
a.hwpoke(0xD01D, 0x00)
a.frame(1); a.clock(); a.pause()
open(r'lead_probe_out/live_pmg_off.png','wb').write(a.screenshot())
print("wrote both")
a.close()
