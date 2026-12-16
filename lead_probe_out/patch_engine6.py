import io
p = r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools\gen_nes_display.py"
s = io.open(p, encoding="utf-8").read()
i = s.index("def build_palettes_engine(")
j = s.index("def build_palettes(")
new = '''def build_palettes_engine(nes_idx, bgs, mask_rows, pre_mask=None):
    """Slot the runtime-text (engine) palettes first, then cover the picture.

    Runtime text (title rows 12-17, HUD rows 24/25) is drawn by the text
    engine with colour-1 glyph tiles: the 16x16 attribute cell holding text
    must have a palette [fill, ink, e1, e2] with colour 0 = the text
    background and colour 1 = the text ink, or the glyphs come out in the
    wrong colour.  Engine cells therefore get dedicated palette slots, chosen
    BEFORE the picture set-cover, so the cover only uses the remaining
    slots.  (An earlier version assigned engine cells after the cover and
    reused "a palette containing fill and ink": the HUD then shared a sea
    picture palette whose slot-1 colour was orange, 2026-12-16.)

    fill:  HUD cells - the row fill ($96 sea colour; the whole 16x16 cell is
           painted that colour by the mask); title cells - the 16x16 cell's
           dominant picture colour.
    ink:   title cells - the dominant non-fill colour of the text row
           (decoded title frame: dark $90 on rows 12-15, light $98 on 16/17;
           read from pre_mask, the frame before the mask painted the text);
           HUD cells - inverse video: the glyph ink is the sea fill itself.
    e1/e2: the two most common non-fill colours of the cell's un-owned
           8-row half (the other Atari row of the 16x16 cell), else fill.

    Returns (backdrop, pal_bytes, assign, merges, cnt, eng_fb) where
    eng_fb lists engine pairs that did not get a reserved slot (only when
    more distinct pairs exist than palette slots: then a picture palette
    containing fill and ink is reused, which is lossy for the other cells -
    the report flags it)."""
    title_text_rows = TITLE_ROWS_ENGINE
    title_cells = frozenset((nt // 2, col // 2)
                            for (nt, col) in TITLE_CELLS) if mask_rows \\
        else frozenset()
    engine_cells = frozenset((nt // 2, col // 2)
                             for (nt, col) in HUD_CELLS) if mask_rows \\
        else frozenset()
    all_engine = engine_cells | title_cells

    ink_src = pre_mask if pre_mask is not None else nes_idx
    row_ink = {}
    for r in title_text_rows:
        fill = bgs[r]
        allc = Counter()
        for y in range(8):
            allc.update(ink_src[r * 8 + y])
        allc.pop(fill, None)
        row_ink[r] = allc.most_common(1)[0][0] if allc else None

    # (fill, ink) per engine cell; the HUD inverse video has ink == fill.
    pair_of_cell = {}
    for (nt, col) in HUD_CELLS:
        pair_of_cell[(nt // 2, col // 2)] = (bgs[nt - 1], bgs[nt - 1])
    for (nt, col) in TITLE_CELLS:
        r = nt - 1
        ink = row_ink.get(r)
        if ink is None:              # masked row with no ink left: fill
            ink = bgs[r]
        pair_of_cell[(nt // 2, col // 2)] = (bgs[r], ink)
    owner = {}
    for (nt, col) in HUD_CELLS + TITLE_CELLS:
        owner.setdefault((nt // 2, col // 2), []).append((nt, col))

    # distinct (fill, ink) pairs, most popular first; each takes one slot
    pair_counts = Counter(pair_of_cell.values())
    order = [fi for fi, _n in pair_counts.most_common()]
    if len(order) > 4:
        order = order[:4]
    reserved = []
    extra = Counter()
    for (fill, ink) in order:
        cells_ = [c for c, fi in pair_of_cell.items() if fi == (fill, ink)]
        ex = Counter()
        for c_rc in cells_:
            cy, cx = c_rc
            owned_rows = {nt for (nt, c) in owner[c_rc]}
            colsx = sorted({c for (nt, c) in owner[c_rc]})
            for o in (cy * 2, cy * 2 + 1):
                if o in owned_rows:
                    continue
                py = (o - 1) * 8
                for col in colsx:
                    for yy in range(8):
                        row = nes_idx[py + yy]
                        for xx in range(col * 8, col * 8 + 8):
                            v = row[xx]
                            if v != fill:
                                ex[v] += 1
        top2 = [c for c, _n in ex.most_common(2)]
        reserved.append((fill, ink, top2))
        extra.update(ex)

    # slots 0..len(reserved)-1 are the engine palettes; the picture cover
    # fills the remaining ones.  (build_palettes keeps the reserved ones.)
    backdrop, pal_bytes, assign, merges, cnt = build_palettes(
        nes_idx, all_engine, reserved=reserved)
    if not mask_rows:
        return backdrop, pal_bytes, assign, merges, cnt, []
    slots = {}
    for p_i, (fill, ink, _t) in enumerate(reserved):
        slots.setdefault((fill, ink), p_i)
    eng_fb = []
    for cell_rc, fi in pair_of_cell.items():
        if fi in slots:
            assign[cell_rc] = slots[fi]
        else:
            q = next((z for z in range(4)
                      if fi[0] in pal_bytes[z] and fi[1] in pal_bytes[z]),
                     None)
            if q is None:
                raise SystemExit(f"engine fill {fi[0]} ink {fi[1]}: no slot")
            assign[cell_rc] = q
            eng_fb.append((fi[0], fi[1], q))
    return backdrop, pal_bytes, assign, merges, cnt, eng_fb


'''
s = s[:i] + new + s[j:]
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("engine replaced")
