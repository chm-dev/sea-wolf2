import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
s = s.replace("                        out[drow * 8 + y][dx] = nes[srow * 8 + y][sx]", "                        out[drow * 8 + y][dx] = nes[srow * 8 + y][sx] if sx < 256 else 0")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
