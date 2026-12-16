import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
pmg = regions["pmgmem"]
# pmgmem: 1280 bytes = $3300-$37FF (PMBASE $30 → $3000 base; missiles $3300-$33FF, players $3400-$34FF?(cells $341C/$351C/$3620/$3720))
off = 0x341C - 0x3300
def show(off, n=16, label=""):
    print(label, " ".join(f"{b:02X}" for b in pmg[off:off+n]))
show(0x341C-0x3300, 24, "player0 $341C:")
show(0x351C-0x3300, 24, "player1 $351C:")
show(0x3620-0x3300, 24, "player2 $3620:")
show(0x3720-0x3300, 24, "player3 $3720:")
