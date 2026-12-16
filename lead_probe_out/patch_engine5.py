import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old_start = s.index("    # Engine cells get a dedicated slot: overwrite the lowest-used picture")
old_end = s.index("    return backdrop, pal_bytes, assign, merges, cnt, eng_fb\n")
block = '''    # Engine cells get dedicated slots, chosen BEFORE the picture cover
    # (see the caller: build_palettes(nes_idx, ..., reserved=engine_palettes)).
    # The caller's reserved list holds [fill, ink] palettes already slotted
    # at palette indexes 0..n-1; the picture cover then only uses the
    # remaining palette indexes.  This function therefore never rewrites a
    # palette slot after the cover: an earlier version replaced the
    # lowest-used picture palette, which left its cells with a palette whose
    # colours were not their pixel colours (tile_conflicts 147 on the title,
    # 2026-12-16).
    eng_fb = []
    if reserved is None:
        raise SystemExit("build_palettes_engine needs reserved engine palettes")
    # effective (fill, ink) per engine cell; HUD inverse video uses the fill
    # as its ink, so the HUD and the title cells sharing a fill share a slot
    # only when the inners match.
    pair_of_cell = {c: (f, f if i is None else i)
                    for c, (f, i) in pair_of_cell.items()}
    slots = {}
    for p_i, (fill, ink) in enumerate(reserved):
        slots.setdefault((fill, ink), p_i)
    for cell_rc in sorted(pair_of_cell):
        fi = pair_of_cell[cell_rc]
        if fi in slots:
            assign[cell_rc] = slots[fi]
        else:
            # not reserved: fall back to a picture palette containing both
            # (reported); the caller reserves every pair it can find.
            q = next((z for z in range(4)
                      if fill in pal_bytes[z] and ink in pal_bytes[z]), None)
            if q is None:
                raise SystemExit(f"engine fill {fi[0]} ink {fi[1]}: no slot")
            assign[cell_rc] = q
            eng_fb.append((fi[0], fi[1], q))
'''
s = s[:old_start] + block + s[old_end:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
