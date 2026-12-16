import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-18200.token')
a.pause()
h = a.hwstate()
print("live $14 =", hex(a.peek(0x0014,1)[0]), "$15=", hex(a.peek(0x0015,1)[0]), "$3002=", hex(a.peek(0x3002,1)[0]))
a.close()
# trace frames
from analyse_display import reconstruct
from pathlib import Path
for scen, fr in [("title_attract",1),("play_idle",1)]:
    d, regions = reconstruct(Path(f"tests/data/atari_trace_{scen}.json"), fr)
    blk = regions["blk"]
    print(scen, fr, "blk len", len(blk), "key names", list(regions.keys()))
    # find $14/$15: blk region base? print its address range from meta
    print("  meta regions:", {k:(v if not isinstance(v, list) else len(v)) for k,v in d["meta"]["format"]["regions"].items()})
