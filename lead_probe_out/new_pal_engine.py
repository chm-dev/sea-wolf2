def build_palettes_engine(nes_idx, bgs, mask_rows):
    """Pack the frame's colours into <=4 BG palettes plus the engine slots.

    Picture cells get the greedy set-cover palette.  The 16x16 attribute
    cells that contain runtime text cells (the title text rows 12-17 and the
    HUD rows 24/25, the bonus row 19 when text is off) get a dedicated slot
    [fill, fg, e1, e2]:
      colour 0 = the row fill (text background; HUD: the sea fill, title:
                 the row's dominant picture colour),
      colour 1 = the text foreground (the ink colour the engine tiles are
                 drawn in),
      e1/e2    = the colours of the *other* 8-row half of the cell (a 16x16
                 cell spans two Atari rows; one holds text, the other art).
    A cell whose two 8-row halves both carry text must share one fg; the
    title rows are laid out so that holds (rows 12/13 dark ink on $96,
    rows 16/17 light ink on $98, row 14/15 rank + HIGH SCORE dark; the
    high-score DIGITS sit on their own row 15 = light ink and are written as
    colour-0... see tools/LAYOUT_32COL.md for the ink-per-row table).
    Slots already used by picture cells are never taken; the fill/fg pair
    picks the free slot or a compatible existing one (reported in eng_fb).
    """
    title_text_rows = {r for r in ENGINE_ROWS if r < 20 and r != 19}
    title_cells = frozenset((nt // 2, col // 2)
                            for (nt, col) in TITLE_CELLS) if mask_rows \
        else frozenset()
    engine_cells = frozenset((nt // 2, col // 2)
                             for (nt, col) in HUD_CELLS) if mask_rows \
        else frozenset()
    all_engine = engine_cells | title_cells
    backdrop, pal_bytes, assign, merges, cnt = build_palettes(
        nes_idx, all_engine)
    if not mask_rows:
        return backdrop, pal_bytes, assign, merges, cnt, []

    def lum(c):
        r, g, b = NES_PAL[c]
        return r + g + b

    # ink per text row: the most common non-fill colour of that row
    # (measured in the decoded title frame: dark $90 on rows 12-15, light
    # $98 on row 17; row 16 has the EPYX line on $98 too - see the decoded
    # frame: row 15 carries the EPYX text on $96? no: $96 rows 11-15, $98
    # from row 16; the EPYX line is at visible row 15 on $96.  We read it
    # from the frame instead of hard-coding).
    row_ink = {}
    for r in title_text_rows:
        fill = bgs[r]
        allc = Counter()
        for y in range(8):
            allc.update(nes_idx[r * 8 + y])
        allc.pop(fill, None)
        row_ink[r] = allc.most_common(1)[0][0] if allc else fill

    # group the engine cells (16x16 -> NT rows of their upper half) by their
    # (fill, fg) pair; each pair takes one palette slot.
    pair_of_cell = {}
    for (nt, col) in HUD_CELLS:
        pair_of_cell[(nt // 2, col // 2)] = (bgs[nt - 1], None)
    for (nt, col) in TITLE_CELLS:
        r = nt - 1
        pair_of_cell[(nt // 2, col // 2)] = (bgs[r], row_ink.get(r))
    owner = {}                       # cell -> owned rows and columns
    for (nt, col) in HUD_CELLS + TITLE_CELLS:
        owner.setdefault((nt // 2, col // 2), []).append((nt, col))
    pair_cells = {}
    for cell, (fill, fg) in pair_of_cell.items():
        pair_cells.setdefault((fill, fg), []).append(cell)

    usage = Counter(p for k, p in assign.items() if k not in all_engine)
    pad = [q for q in range(4) if usage[q] == 0]
    eng_fb = []
    for (fill, fg), cells_ in sorted(pair_cells.items(),
                                     key=lambda kv: (kv[0][0], -1
                                                     if kv[0][1] is None
                                                     else kv[0][1])):
        if fg is None:               # HUD: inverse video filled by the fill
            fg = next((c for c in sorted(cnt, key=lum, reverse=True)
                       if c != fill), fill)
        extra = Counter()
        for (cell, cols_rows) in owner.items():
            if cell not in cells_:
                continue
            owned_rows = {nt for (nt, c) in cols_rows}
            colsx = sorted({c for (nt, c) in cols_rows})
            for o in (cell * 2, cell * 2 + 1):
                if o in owned_rows:
                    continue
                py = (o - 1) * 8
                for col in colsx:
                    for yy in range(8):
                        row = nes_idx[py + yy]
                        for xx in range(col * 8, col * 8 + 8):
                            v = row[xx]
                            if v != fill:
                                extra[v] += 1
        top2 = [c for c, _n in extra.most_common(2)]
        if pad:
            q = pad.pop(0)
            pal_bytes[q] = ([fill, fg] + top2 + [fill, fill])[:4]
        else:
            q = next((z for z in range(4)
                      if fill in pal_bytes[z] and fg in pal_bytes[z]), None)
            if q is None:
                q = next((z for z in range(4) if fill in pal_bytes[z]), None)
            if q is None:
                raise SystemExit(f"engine fill {fill}: no palette slot")
            eng_fb.append((fill, fg, q))
        for cell in cells_:
            assign[cell] = q
    return backdrop, pal_bytes, assign, merges, cnt, eng_fb
