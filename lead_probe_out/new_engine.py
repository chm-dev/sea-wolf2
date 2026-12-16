def build_palettes_engine(nes_idx, bgs, mask_rows):
    """Pack the frame's colours into <=4 BG palettes plus the engine slots.

    Picture cells get the greedy set-cover palette (build_palettes).  The
    16x16 attribute cells that hold runtime text (title text rows 12-17, HUD
    rows 24/25; the bonus row 19 is NOT an engine cell - it keeps its picture
    palette and the runtime writes the text with the picture colours) get a
    dedicated slot [fill, ink, e1, e2]:
      colour 0 = fill: the text background.  HUD cells use the sea fill (the
                 mask paints the whole 16x16 cell in the sea colour, so the
                 cell is uniform fill, e1/e2 unused).  Title cells use the
                 row's own dominant picture colour (sea blue; the cell's
                 other 8-row half keeps its sky/hill art).
      colour 1 = ink: the text foreground = the dominant non-fill colour of
                 the row's text (the decoded title frame: dark $90 on rows
                 12-15, light $98 on 16/17).  A 16x16 cell spans two Atari
                 rows; both halves of the title text block fall on the same
                 side of the $96/$98 colour band (rows 12-15 dark, 16-17
                 light), so one ink per cell holds.  HUD cells are inverse
                 video: the glyph ink is the same sea colour as the fill
                 (padding blocks are the inverse-blank glyph, colour 1).
      e1/e2 = the two most common remaining picture colours of the cell.

    Slots already used by picture cells are never taken; when no free slot
    remains the (fill, ink) pair reuses the first palette that contains both
    (reported in eng_fb)."""
    title_text_rows = TITLE_ROWS_ENGINE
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

    # ink per title text row = the most common non-fill colour of that row
    # (read from the decoded frame; rows with no leftover ink - the masked
    # 16-row cells - fall back to their cell's ink partner).
    row_ink = {}
    for r in title_text_rows:
        fill = bgs[r]
        allc = Counter()
        for y in range(8):
            allc.update(nes_idx[r * 8 + y])
        allc.pop(fill, None)
        row_ink[r] = allc.most_common(1)[0][0] if allc else None

    # cells of the title block: the ink is the row's ink of the cell's
    # *other* non-masked half when the text row itself left no ink (the
    # mask painted the whole text row in fill, after the ink was read -
    # the caller passes the un-masked frame, so row_ink is always valid).
    def ink_for_row(r):
        if row_ink.get(r) is not None:
            return row_ink[r]
        return None

    # group engine cells by their (fill, ink) pair; a cell's ink = the ink
    # of any text row it owns (title) or the fill itself (HUD inverse video).
    pair_of_cell = {}
    for (nt, col) in HUD_CELLS:
        pair_of_cell[(nt // 2, col // 2)] = (bgs[nt - 1], None)
    for (nt, col) in TITLE_CELLS:
        r = nt - 1
        pair_of_cell[(nt // 2, col // 2)] = (bgs[r], ink_for_row(r))
    owner = {}
    for (nt, col) in HUD_CELLS + TITLE_CELLS:
        owner.setdefault((nt // 2, col // 2), []).append((nt, col))

    def lum(c):
        r, g, b = NES_PAL[c]
        return r + g + b

    usage = Counter(p for k, p in assign.items() if k not in all_engine)
    pad = [q for q in range(4) if usage[q] == 0]
    eng_fb = []
    done = set()
    for cell_rc in sorted(owner, key=lambda rc: (rc[0], rc[1])):
        if cell_rc in done:
            continue
        fill, ink = pair_of_cell[cell_rc]
        if ink is None:              # HUD inverse video: ink = sea fill
            ink = next((c for c in sorted(cnt, key=lum, reverse=True)
                        if c != fill), fill)
        # the cells sharing this exact (fill, ink)
        cells_ = [c for c, (f, i) in pair_of_cell.items()
                  if (f, i if i is not None else ink) == (fill, ink)
                  and c not in done]
        extra = Counter()
        for (c_rc, cols_rows) in owner.items():
            if c_rc not in cells_:
                continue
            cy, cx = c_rc
            owned_rows = {nt for (nt, c) in cols_rows}
            colsx = sorted({c for (nt, c) in cols_rows})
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
                                extra[v] += 1
        top2 = [c for c, _n in extra.most_common(2)]
        if pad:
            q = pad.pop(0)
            pal_bytes[q] = ([fill, ink] + top2 + [fill, fill])[:4]
        else:
            q = next((z for z in range(4)
                      if fill in pal_bytes[z] and ink in pal_bytes[z]), None)
            if q is None:
                raise SystemExit(f"engine fill {fill} ink {ink}: no slot")
            eng_fb.append((fill, ink, q))
        for c_ in cells_:
            assign[c_] = q
            done.add(c_)
    return backdrop, pal_bytes, assign, merges, cnt, eng_fb
