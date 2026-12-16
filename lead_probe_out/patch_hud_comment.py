import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old = """#   NT 20 (vis 19) cols  8..31  bonus message row (bonus state only)
#   NT 25 (vis 24) cols  4..10 SCORE | 18..23 TIME | 31 P1-SCORE pad
#   NT 26 (vis 25) cols  3..10 P0 score | 12..17 P0 pips+RELOAD |
#                   19..22 timer | 25..30 P1 pips+RELOAD | 31 P1-score pad"""
new = """#   NT 20 (vis 19) cols  0..22  bonus message row (text 0-18, digits 19-22)
#   NT 25 (vis 24) cols  0..6 [SCORE] | 11..16 [TIME] | 25..31 [SCORE]
#   NT 26 (vis 25) cols  1..6 P0 score | 8..13 P0 pips+RELOAD |
#                   14..15 timer | 18..23 P1 pips+RELOAD | 25..31 P1 score
# (32-column re-layout; before this the Atari 40-col positions put the P1
#  SCORE block / last message digit off the right edge of the nametable.)"""
if old in s:
    s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
