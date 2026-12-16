import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
d, regions = reconstruct(ROOT/"tests"/"data"/"atari_trace_title_attract.json", 1)
os_ = regions["os"]
# OS shadow $02C0-$02C3 is outside the captured 'os' region? check keys/sizes
print({k: len(v) for k, v in regions.items()})
print("os first bytes", os_[:64].hex())
