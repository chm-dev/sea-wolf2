import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
if "def layout_title_rows" not in s:
    anchor = "# ------------------------------------------------------------------ palettes"
    helper = open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\layout_helper.txt", encoding="utf-8").read()
    s = s.replace(anchor, helper + anchor, 1)
old = "    nes = resample(img, text_rows)\n    nes_idx = [[gtia_to_nes(v) for v in row] for row in nes]"
new = "    nes = resample(img, text_rows)\n    if args.name == 'title':\n        nes = layout_title_rows(nes)\n    nes_idx = [[gtia_to_nes(v) for v in row] for row in nes]"
if old in s:
    s = s.replace(old, new, 1)
else:
    print("call site not found")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("done")
