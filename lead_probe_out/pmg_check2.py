import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import reconstruct
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
TRACE = ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(TRACE, 1)
pmg = regions["pmgmem"]; blk = regions["blk"]
print("blk 0x2B-0x33 (shot X):", [hex(b) for b in blk[0x2B:0x33]])
print("blk 0x3B-0x3E:", [hex(b) for b in blk[0x3B:0x3F]])
# The DLI at $1462 (band after DLI3) sets HPOSP from $302F-$3032 (P1 shots, zero in attract).
# The VBI $0994 sets HPOSP from $303B-$303E at the START of the frame (scanline ~0/8?).
# Player pixels appear from the scanline on which HPOS is written until rewritten: 
# VBI write at top (line ~8) → players at x=0x41..0xC7 start at top; DLI writes HPOS=0 at line ~40 → off.
# So the players would be visible only rows 0..40?? not the sub at 160.
# Therefore the vertical position is set differently: DLI $14A7 (VCOUNT 184?) sets HPOS? no - $14A7 sets $3002 sound.
# Hmm: The player data is 8 scanlines; to move vertically the game might change SIZEP/VDELAY or use the GRACTL.
# Simplest: accept the capture evidence: sub = x 64..127, y 160..175, black hull shape 64x15-ish -> that is NOT 8x8 players.
print("no clean PMG model")
