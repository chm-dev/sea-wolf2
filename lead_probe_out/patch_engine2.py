import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
new = io.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\new_engine.py", encoding="utf-8").read()
i = s.index("def build_palettes_engine(")
j = s.index("def build_palettes(")
s = s[:i] + new + "\n\n" + s[j:]
# add TITLE_ROWS_ENGINE constant after ENGINE_ROWS line
marker = "ENGINE_ROWS = (12, 13, 14, 15, 16, 17, 19, 24, 25)\n"
assert marker in s
s = s.replace(marker, marker + "TITLE_ROWS_ENGINE = (12, 13, 14, 15, 16, 17)   # title-page text rows (streamed)\n")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
