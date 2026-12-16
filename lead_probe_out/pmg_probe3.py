import sys
from pathlib import Path
from collections import Counter
from PIL import Image
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
colt = regions["colt"]
print("colt", [hex(x) for x in colt])
# $1F6A..: 2A 2A 2A 2A 24 04 2A 00
# Check for $1F6A value used by DLI2 - COLPM0-3 = 0x2A
# So players all gold. Then the black sub can't be players.
# Look at the display list for the boat rows: mode4 rows at 20-23 (vis 20-23). Hmm.
# What about $30xx "player X" PM positions? The shots / player1 ships? The surface boats ($303B-$303E) are HPOSP0-3 every VBI ($0994).
# In the title the surface boats are the 3 ships in rows 10-11 - the PMG shape = $3620 (player2) & $3720? The report says the gold ship (y181-190 x192-255) = PMG player shape $3620.
# Wait the sub is also a boat. Look again: the frame ships at rows 10-11 (3 ships) are mode4 glyphs; the sub at rows 20-23 is... also glyphs (B8-C0, code 38-40 = 0x38..) hmm
# Let me check: are the ships in rows 10-11 the same as the "boat" state $303B-$303E? Or is the sub the true PMG boat?
