import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
# 1) engine: build reserved list BEFORE calling build_palettes, pass it in
old = """    # slots 0..len(reserved)-1 are the engine palettes; the picture cover
    # fills the remaining ones.  (build_palettes keeps the reserved ones.)
    backdrop, pal_bytes, assign, merges, cnt = build_palettes(
        nes_idx, all_engine, reserved=reserved)
"""
new = """    # slots 0..len(reserved)-1 are the engine palettes; the picture cover
    # fills the remaining ones.  (build_palettes keeps the reserved ones.)
    backdrop, pal_bytes, assign, merges, cnt = build_palettes(
        nes_idx, all_engine, reserved=reserved)
"""
assert old in s
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("engine ok")
