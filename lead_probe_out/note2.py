# Let's test the simplest hypothesis against the capture: the sub black pixels = the PMG player shapes drawn with COLPM as observed?
# Not black. So maybe the player colour at the sub lines is not $2A: the DLI at $1428 (VCOUNT 40 -> line 32) writes COLPM0-3 from $1F6A=$2A.
# But there might be another DLI writing COLPM0/1 = 0 later (for the sub rows 160-175). grep for 'D0 12' etc - searched; only $142F-$143B & $1465.. writes of HPOSP.
# Hmm, what about the GTIA 'SH' special: the sub uses the 5th player ($1F71 = 0)? no.
# Let's look at the GTIA hardware state at the sub line: the hwstate read showed COLPM=2A all 4 at the sample point (vblank).
# I cannot sample per scanline with the bridge easily. Try a.hwstate() after a.scanlines(n) stepping to y=160..175 and see COLPM.
print("try scanline stepping")
