# Try to compute what the capture would show if the PMG players (COLPM=0x2A gold, shapes as in pmgmem) were drawn.
# The sub region in the capture is black — a gold PMG player there would be gold, not black. So players aren't the sub.
# A black player would need COLPM=0. What if GTIA player colour comes from COLPM but the player is drawn ""under"" playfield (PRIOR bit)? Then the sub = playfield pixel.
# Let's check the GTIA "P0PF" conflict registers? no.
# Take another tack: use the live Altirra: read $D012 (COLPM0) at the moment of the scanline of the sub row? With bridge, a.hwstate() gives registers at the current frame position (at VBL?).
# Let's boot Altirra and sample hwstate() after boot, then compute.
print("see next")
