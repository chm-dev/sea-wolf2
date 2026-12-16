import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
old = """    usage = Counter(p for k, p in assign.items() if k not in all_engine)
    pad = [q for q in range(4) if usage[q] == 0]
    eng_fb = []"""
new = """    # Engine cells get a dedicated slot: overwrite the lowest-used picture
    # palette (the slot no longer references that palette's cells).  Palettes
    # no picture cell uses are rewritten directly.  A first version only
    # took completely unused slots and then reused "a palette containing
    # fill and ink" - the play's picture palette 0 [17, 28, 39, 8] contains
    # 17 and 8, so the HUD cells shared palette 0, whose slot-1 colour is 28
    # (orange): the HUD labels rendered orange (shot gate 2026-12-16).
    usage = Counter(p for k, p in assign.items() if k not in all_engine)
    pad = [q for q in range(4) if usage[q] == 0]
    reuse = [q for q in range(4) if usage[q] > 0]
    eng_fb = []"""
assert old in s
s = s.replace(old, new)
old2 = """        if pad:
            q = pad.pop(0)
            pal_bytes[q] = ([fill, ink] + top2 + [fill, fill])[:4]
        else:
            q = next((z for z in range(4)
                      if fill in pal_bytes[z] and ink in pal_bytes[z]), None)
            if q is None:
                raise SystemExit(f"engine fill {fill} ink {ink}: no slot")
            eng_fb.append((fill, ink, q))"""
new2 = """        if pad:
            q = pad.pop(0)
        elif reuse:
            q = reuse.pop(0)
            eng_fb.append((fill, ink, q))
        else:
            raise SystemExit(f"engine fill {fill} ink {ink}: no slot")
        pal_bytes[q] = ([fill, ink] + top2 + [fill, fill])[:4]"""
assert old2 in s
s = s.replace(old2, new2)
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")
