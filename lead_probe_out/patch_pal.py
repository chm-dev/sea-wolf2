import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
src = io.open(p, encoding="utf-8").read()
new = io.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\new_pal_engine.py", encoding="utf-8").read()
i = src.index("def build_palettes_engine(")
j = src.index("def build_palettes(")
src = src[:i] + new + "\n\n" + src[j:]
io.open(p, "w", encoding="utf-8", newline="\n").write(src)
print("replaced", i, j)
