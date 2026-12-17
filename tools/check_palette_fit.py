#!/usr/bin/env python3
"""Stage 1 step 5 (G4 evidence): static palette / attribute fit check.

Measured pieces (nothing estimated):

1. Atari colour -> RGB is MEASURED from the golden screenshots. For the 27
   screenshot references recorded in tests/data/atari_trace_*.json, the screen
   state at that frame is reconstructed from the trace, every screen pixel is
   assigned the GTIA colour value the display model predicts (band schedule
   from docs/FEASIBILITY.md §2 + screen-RAM pixel colour indices), and the
   median RGB over all pixels of each value is the measured Atari RGB. No
   external palette table is imported for colours the game uses; values that
   never appear on screen are reported as unused. Pixels that do not match
   their prediction (PMG sprites, unmodelled overlays) are collected as
   outlier clusters and reported with their screen locations.

2. Per-row / per-band / per-attribute-cell colour sets: display rows 0-26 get
   the set of GTIA values their pixels use, unioned over the boot image and
   frame 0 + every 400th frame of the 11 goldens. NES attribute cells are
   16x16 px on the NES 16-px grid; with the screen placed at NES y=8..223
   (tests/feasibility kernel layout) cell row c covers screen lines 16c-8..
   16c+7, i.e. display row c only for c=0 and display rows 2c-1/2c for c>=1.
   Each cell's colours are mapped to the nearest NES palette entry and the
   feasibility question "can 4 BG palettes (3 colours each) + one global
   backdrop represent every cell" is answered by exhaustive search over
   backdrop choices and backtracking palette cover.

3. Sprite facts: COLPM0-3 (register evidence from trace hw_samples), the
   object inventory (4 player glyphs + 4 missiles), and the measured maximum
   number of simultaneous shot-slot bytes in $3023-$3032 (upper bound on
   concurrent shots) against the NES 8-sprites-per-line limit.

Writes assets/atari/extracted/palette_fit.json; prints the report.
Deterministic: fixed iteration order, no randomness, no timestamps.
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atari_dlkit as K  # noqa: E402
from PIL import Image  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT_JSON = ROOT / "assets" / "atari" / "extracted" / "palette_fit.json"

# Measured Mesen default master palette (read back with mesen_get_palette on
# a fresh Mesen after writing indices 0x00..0x3F into palette RAM; 2026-12-16).
# Same table as tools/gen_nes_display.py (MESEN_PAL), tools/render_scene.py,
# tools/lead_offline_render.py and tests/nes_title_pixels.mjs.  The earlier
# "common 64-entry NES palette" (nerima-lisp/cl-nes) is NOT what the emulator
# renders (e.g. 0x18 measured (107,109,0) vs (172,124,0)).
NES_PALETTE = [
    (0x66, 0x66, 0x66), (0x00, 0x2A, 0x88), (0x14, 0x12, 0xA7),
    (0x3B, 0x00, 0xA4), (0x5C, 0x00, 0x7E), (0x6E, 0x00, 0x40),
    (0x6C, 0x06, 0x00), (0x56, 0x1D, 0x00),
    (0x33, 0x35, 0x00), (0x0B, 0x48, 0x00), (0x00, 0x52, 0x00),
    (0x00, 0x4F, 0x08), (0x00, 0x40, 0x4D), (0x00, 0x00, 0x00),
    (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0xAD, 0xAD, 0xAD), (0x15, 0x5F, 0xD9), (0x42, 0x40, 0xFF),
    (0x75, 0x27, 0xFE), (0xA0, 0x1A, 0xCC), (0xB7, 0x1E, 0x7B),
    (0xB5, 0x31, 0x20), (0x99, 0x4E, 0x00), (0x6B, 0x6D, 0x00),
    (0x38, 0x87, 0x00), (0x0C, 0x93, 0x00), (0x00, 0x8F, 0x32),
    (0x00, 0x7C, 0x8D), (0x00, 0x00, 0x00), (0x00, 0x00, 0x00),
    (0x00, 0x00, 0x00),
    (0xFF, 0xFE, 0xFF), (0x64, 0xB0, 0xFF), (0x92, 0x90, 0xFF),
    (0xC6, 0x76, 0xFF), (0xF3, 0x6A, 0xFF), (0xFE, 0x6E, 0xCC),
    (0xFE, 0x81, 0x70), (0xEA, 0x9E, 0x22), (0xBC, 0xBE, 0x00),
    (0x88, 0xD8, 0x00), (0x5C, 0xE4, 0x30), (0x45, 0xE0, 0x82),
    (0x48, 0xCD, 0xDE), (0x4F, 0x4F, 0x4F), (0x00, 0x00, 0x00),
    (0x00, 0x00, 0x00),
    (0xFF, 0xFE, 0xFF), (0xC0, 0xDF, 0xFF), (0xD3, 0xD2, 0xFF),
    (0xE8, 0xC8, 0xFF), (0xFB, 0xC2, 0xFF), (0xFE, 0xC4, 0xEA),
    (0xFE, 0xCC, 0xC5), (0xF7, 0xD8, 0xA5), (0xE4, 0xE5, 0x94),
    (0xCF, 0xEF, 0x96), (0xBD, 0xF4, 0xAB), (0xB3, 0xF3, 0xCC),
    (0xB5, 0xEB, 0xF2), (0xB8, 0xB8, 0xB8), (0x00, 0x00, 0x00),
    (0x00, 0x00, 0x00),
]

# Band schedule: GTIA registers per raster line, from docs/FEASIBILITY.md §2
# (OS VBI start values at line 74-75; DLI table lines 80-92). Colours come
# from the extracted tables $1F6A-$1F75 / mixed $15B2-$15B7.
INIT = {"BK": 0x36, "PF0": 0x0E, "PF1": 0x0E, "PF2": 0x0C}
BAND_EVENTS = [
    (24, {"BK": 0x38}),
    (32, {"BK": 0x3A}),
    (40, {"BK": 0x3C}),                      # + COLPM0-3=$2A at 40
    (48, {"PF1": 0x04, "PF0": 0x24, "PF2": 0x2A, "BK": 0x94}),
    (88, {"BK": 0x96}),
    (136, {"BK": 0x98, "PF2": 0x98}),
    (168, {"PF2": 0x2A, "PF1": 0x04}),
    (200, {"PF2": 0x98, "PF1": 0x00}),
]


def regs_at(line: int) -> dict:
    cur = dict(INIT)
    for ln, upd in BAND_EVENTS:
        if line >= ln:
            cur.update(upd)
    return cur


ROW_REGS = {r: regs_at(min(r * 8, 215)) for r in range(27)}

# NES attribute-cell grid: cell row c covers NES y 16c..16c+15; screen occupies
# NES y 8..223 (screen line L at NES y L+8), so cell c covers screen lines
# 16c-8..16c+7 -> display row c only (c=0), else display rows 2c-1 and 2c.
CELL_ROWS = {0: [0]}
for _c in range(1, 14):
    CELL_ROWS[_c] = [2 * _c - 1, 2 * _c]


def nes_nearest(rgb) -> int:
    best, bi = None, 0
    for i, p in enumerate(NES_PALETTE):
        d = (rgb[0] - p[0]) ** 2 + (rgb[1] - p[1]) ** 2 + (rgb[2] - p[2]) ** 2
        if best is None or d < best:
            best, bi = d, i
    return bi


def trace_states(td, sample_step=400):
    """Yield (label, disp, scr) for frame 0 and every sample_step-th frame."""
    regions = td["meta"]["format"]["regions"]
    frs = td["frames"]
    cur = {r: bytearray(frs[0]["full"][r]) for r in regions}
    yield (0, bytes(cur["disp"]), bytes(cur["scr"]))
    nxt = sample_step
    for i in range(1, len(frs)):
        for r, diff in frs[i].items():
            if r == "i":
                continue
            for off, v in diff.items():
                cur[r][int(off)] = v
        if i >= nxt:
            yield (i, bytes(cur["disp"]), bytes(cur["scr"]))
            nxt += sample_step


def valmap_rows(disp: bytes, scr: bytes, padded_rows: list | None = None):
    if padded_rows is None:
        padded_rows = []
    """Per display row: flat list of 8*320 GTIA values (index ly*320+x)."""
    rows = K.build_row_table(disp)
    lms = K.row_lms_sequence(rows)
    out = []
    for r in range(27):
        regs = ROW_REGS[r]
        kind, l = rows[r]["kind"], lms[r]
        if kind == "blank" or l is None:
            out.append([regs["BK"]] * (8 * 320))
            continue
        strip = (K.decode_mode4_row(scr, l, 0) if kind == "mode4"
                 else K.decode_mode2_row(scr, l))
        # an LMS within 320 bytes of the end of $2500-$2FFF yields short
        # scanlines (the real ANTIC would read past $2FFF); pad with 0 and
        # count it so the approximation is visible, not silent
        for i, sl in enumerate(strip):
            if len(sl) < 40:
                padded_rows.append((r, i, l))
                strip[i] = sl + [0] * (40 - len(sl))
        line = [0] * (8 * 320)
        for ly in range(8):
            for x in range(320):
                if kind == "mode4":
                    ci, inv = K.mode4_pixel(strip[ly], x, 0, ly)
                    if inv:
                        ci = 3 - ci
                    reg = ("BK", "PF0", "PF1", "PF2")[ci]
                else:
                    ci, inv = K.mode2_pixel(strip[ly], x, 0)
                    reg = "BK" if ci == 0 else "PF1"
                    if inv:
                        reg = "PF1" if ci == 0 else "BK"
                line[ly * 320 + x] = regs[reg]
        out.append(line)
    return out


def main() -> int:
    traces = sorted((ROOT / "tests" / "data").glob("atari_trace_*.json"))
    padded = []
    tds = {p: json.loads(p.read_text()) for p in traces}

    # ---- collect screenshot references
    shots = []
    clamped = []
    for p, td in tds.items():
        n = len(td["frames"])
        for sc in td.get("screenshots", []):
            path = ROOT / sc["path"]
            if not path.exists():
                continue
            fi = sc["frame"]
            fic = max(0, min(fi, n - 1))
            if fic != fi:
                clamped.append((p.name, sc["path"], fi, fic))
            shots.append((p, td, sc, fic))
    print(f"screenshot refs: {len(shots)} ({len(set(p for p, _, _, _ in shots))} traces)")
    if clamped:
        print("frame indices clamped to available range:", clamped)

    # ---- pass A: predicted-value -> RGB groups (measured geometry:
    # screen(x,y) = image(x+8, y+6); 6-line top border tail, 2-line bottom)
    # also records, per screenshot and display row, the RGB histogram so that
    # flat rows (>=90% one colour) can anchor a GTIA value -> RGB mapping
    # without depending on the pixel-colour-index assumption.
    groups = defaultdict(list)
    row_hist = defaultdict(lambda: defaultdict(list))
    for p, td, sc, fi in shots:
        regions = td["meta"]["format"]["regions"]
        frs = td["frames"]
        cur = {r: bytearray(frs[0]["full"][r]) for r in regions}
        for i in range(1, fi + 1):
            for r, diff in frs[i].items():
                if r == "i":
                    continue
                for off, v in diff.items():
                    cur[r][int(off)] = v
        vm = valmap_rows(cur["disp"], cur["scr"], padded)
        img = Image.open(ROOT / sc["path"]).convert("RGB")
        px = img.load()
        # measured geometry: image row yi shows screen line yi+6 (screen lines
        # 0-5 are clipped off the top of the capture; yi 210-223 is the bottom
        # border); screen x = image x - 8.
        for yi in range(0, 210):
            line = yi + 6
            rrow = vm[line // 8]
            ly = (line % 8) * 320
            for x in range(320):
                v = rrow[ly + x]
                groups[v].append(px[x + 8, yi])
                row_hist[p.stem][line // 8].append(px[x + 8, yi])
    atari_rgb = {}
    for v, rgbs in sorted(groups.items()):
        rs = sorted(r[0] for r in rgbs)
        gs = sorted(r[1] for r in rgbs)
        bs = sorted(r[2] for r in rgbs)
        n = len(rgbs)
        atari_rgb[v] = {"median": (rs[n // 2], gs[n // 2], bs[n // 2]),
                        "pixels": n, "min": (rs[0], gs[0], bs[0]),
                        "max": (rs[-1], gs[-1], bs[-1])}
    # -- flat-row anchors: a display row whose pixels are >=90% one RGB gives
    # that row's backdrop register value a measured colour, independent of the
    # mode-4 colour-index assumption.
    anchors = {}          # atari value -> {rgb, rows, shots, share}
    for stem, rows in row_hist.items():
        for r, rgbs in rows.items():
            cnt = defaultdict(int)
            for rgb in rgbs:
                cnt[rgb] += 1
            rgb, n = max(cnt.items(), key=lambda kv: kv[1])
            share = n / len(rgbs)
            if share >= 0.90:
                val = ROW_REGS[r]["BK"]
                a = anchors.setdefault(val, {"rgb": rgb, "rows": set(),
                                             "shots": set(), "share": 1.0})
                a["rows"].add(r)
                a["shots"].add(stem)
                a["share"] = min(a["share"], share)
    print("== flat-row anchors (>=90% single colour per row) ==")
    for v, a in sorted(anchors.items()):
        print(f"  ${v:02X}: #{a['rgb'][0]:02X}{a['rgb'][1]:02X}"
              f"{a['rgb'][2]:02X} rows={sorted(a['rows'])} "
              f"shots={len(a['shots'])} worst_share={a['share']:.2f}")
    # -- curated final mapping. measured = flat-row anchor or mode-2 minority
    #    colour; derived = row-dominant colour with the PF possibilities
    #    excluded (rows 4-5: the only non-backdrop candidates are $0C/$0E which
    #    measurably render as the green family, so the remaining row colours are
    #    the backdrop's); unresolved = never separably visible in the sampled
    #    screenshots (marked [H], excluded from hard verdicts).
    final = {}
    basis = {}
    for v, a in anchors.items():
        final[v] = a["rgb"]
        basis[v] = "measured:flat-row-anchor"
    # $00: mode-2 rows 25-26 render PF1=$00 text over BK=$98; the minority
    # colour of those rows is the text colour.
    hud_minor = []
    for stem, rows in row_hist.items():
        for r in (25, 26):
            cnt = defaultdict(int)
            for rgb in rows.get(r, []):
                cnt[rgb] += 1
            if not cnt:
                continue
            top = max(cnt.items(), key=lambda kv: kv[1])
            for rgb, n in cnt.items():
                if rgb != top[0] and n >= 200:
                    hud_minor.append(rgb)
    if hud_minor:
        # most common minority colour across HUD rows
        mc = defaultdict(int)
        for rgb in hud_minor:
            mc[rgb] += 1
        final[0x00] = max(mc.items(), key=lambda kv: kv[1])[0]
        basis[0x00] = "measured:mode2-HUD-minority(PF1=$00 text over BK=$98)"
    # rows 4/5 backdrops $3A/$3C: dominant non-green colour of the row
    # (greens belong to the $0C/$0E PF slots; see green pair below)
    def dominant_non_green(r_list):
        cnt = defaultdict(int)
        for stem, rows in row_hist.items():
            for r in r_list:
                for rgb in rows.get(r, []):
                    if not (rgb[0] < 60 and 60 < rgb[1] < 140 and rgb[2] < 60):
                        cnt[rgb] += 1
        return max(cnt.items(), key=lambda kv: kv[1])[0] if cnt else None
    d3a, d3c = dominant_non_green([4]), dominant_non_green([5])
    if d3a:
        final[0x3A] = d3a
        basis[0x3A] = ("derived:row-4-dominant-non-green (PF slots $0C/$0E "
                       "measurably render green; hue-continuity with $38/$3C)")
    if d3c:
        final[0x3C] = d3c
        basis[0x3C] = ("derived:row-5-dominant-non-green (as $3A; hue-"
                       "continuity)")
    # $0C/$0E: the green family visible on rows 3-5 (PF1=$0E, PF2=$0C there);
    # the two are not separable from screen data alone.
    greens = []
    for stem, rows in row_hist.items():
        for r in (3, 4, 5):
            for rgb in rows.get(r, []):
                if rgb[0] < 60 and 60 < rgb[1] < 140 and rgb[2] < 60:
                    greens.append(rgb)
    if greens:
        gc = defaultdict(int)
        for rgb in greens:
            gc[rgb] += 1
        gmed = max(gc.items(), key=lambda kv: kv[1])[0]
        final[0x0C] = gmed
        final[0x0E] = gmed
        basis[0x0C] = ("measured-approx:green family on rows 3-5; $0C/$0E not "
                       "separable from screen data (both are PF there)")
        basis[0x0E] = basis[0x0C]
    UNRESOLVED = [0x04, 0x24, 0x2A]
    for v in UNRESOLVED:
        basis[v] = ("[H] unresolved: appears in screen data (rows 6-24 slots) "
                    "but not separably visible in the sampled screenshots; "
                    "needs a one-shot Altirra COLPF/COLPM probe in Stage 3")
    print("== final Atari colour map ==")
    for v in sorted(set(final) | set(UNRESOLVED)):
        rgb = final.get(v)
        s = (f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}" if rgb else "?")
        print(f"  ${v:02X}: {s:8s} {basis.get(v, '?')}")
    print("  median cross-check (all predicted pixels, may mix sources):")
    for v, d in sorted(atari_rgb.items()):
        m = d["median"]
        print(f"    ${v:02X}: #{m[0]:02X}{m[1]:02X}{m[2]:02X} n={d['pixels']}")
    scheduled = set(INIT.values())
    for _, upd in BAND_EVENTS:
        scheduled |= set(upd.values())
    unused = sorted(scheduled - set(atari_rgb))
    print("  scheduled values never on screen:",
          [f"${v:02X}" for v in unused])

    # ---- pass B: outlier clusters (PMG sprites / mispredictions)
    outliers = defaultdict(list)
    for p, td, sc, fi in shots:
        regions = td["meta"]["format"]["regions"]
        frs = td["frames"]
        cur = {r: bytearray(frs[0]["full"][r]) for r in regions}
        for i in range(1, fi + 1):
            for r, diff in frs[i].items():
                if r == "i":
                    continue
                for off, v in diff.items():
                    cur[r][int(off)] = v
        vm = valmap_rows(cur["disp"], cur["scr"], padded)
        img = Image.open(ROOT / sc["path"]).convert("RGB")
        px = img.load()
        for yi in range(0, 210):
            line = yi + 6
            rrow = vm[line // 8]
            ly = (line % 8) * 320
            for x in range(320):
                v = rrow[ly + x]
                med = atari_rgb[v]["median"]
                rgb = px[x + 8, yi]
                d2 = sum((a - b) ** 2 for a, b in zip(rgb, med))
                if d2 > 2500:
                    key = (rgb[0] // 16, rgb[1] // 16, rgb[2] // 16)
                    outliers[key].append((line, x, rgb))
    print("== outlier clusters (pixels >2500 sq-dist from predicted median) ==")
    for key, pts in sorted(outliers.items(), key=lambda kv: -len(kv[1])):
        ys = sorted(set(y // 8 for y, _, _ in pts))
        rgb = pts[0][2]
        print(f"  ~#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X} n={len(pts)} "
              f"rows={ys[:8]}{'...' if len(ys) > 8 else ''}")

    # ---- per-row / per-band / per-cell colour sets over sampled states
    row_colsets = [set() for _ in range(27)]          # values per row
    row_colsets_x = [[set() for _ in range(20)] for _ in range(27)]  # 16px cols
    img = K.load_image()
    state_list = [("boot-image", img[0x100:0x200], img[0x2100:0x2E00])]
    for p, td in tds.items():
        for i, disp, scr in trace_states(td):
            state_list.append((f"{p.stem}#{i}", disp, scr))
    for name, disp, scr in state_list:
        vm = valmap_rows(disp, scr, padded)
        for r in range(27):
            row = vm[r]
            row_colsets[r].update(row)
            for c in range(20):
                for ly in range(8):
                    row_colsets_x[r][c].update(
                        row[ly * 320 + c * 16: ly * 320 + (c + 1) * 16])
    print("== per-row GTIA value sets (union over", len(state_list), "states) ==")
    for r in range(27):
        print(f"  row {r:2d}: " + " ".join(f"${v:02X}" for v in sorted(row_colsets[r])))

    # bands = contiguous line groups with identical register sets
    bands = []
    for r in range(27):
        regs = tuple(sorted(ROW_REGS[r].items()))
        if bands and bands[-1][2] == regs:
            bands[-1][1].append(r)
        else:
            bands.append([r, [r], regs])
    band_info = []
    for lo, rows, _ in bands:
        vals = set()
        for r in rows:
            vals |= row_colsets[r]
        nes = sorted({nes_nearest(final[v]) for v in vals if v in final})
        unresolved = sorted(v for v in vals if v not in final)
        band_info.append({"lines": f"{lo*8}-{(rows[-1]+1)*8-1}",
                          "rows": rows,
                          "atari": sorted(vals), "nes": nes,
                          "unresolved_atari": unresolved})
    print("== bands (register-identical row groups) ==")
    for b in band_info:
        print(f"  lines {b['lines']:>8} rows {b['rows']}: atari "
              + " ".join(f"${v:02X}" for v in b["atari"])
              + " -> nes " + " ".join(f"#{i:02X}" for i in b["nes"])
              + (f"  [unresolved: " + " ".join(f"${v:02X}"
                                               for v in b["unresolved_atari"])
                 + "]" if b["unresolved_atari"] else ""))

    # ---- attribute-cell feasibility
    cells = []
    for c, rows in CELL_ROWS.items():
        for cc in range(20):
            vals = set()
            for r in rows:
                vals |= row_colsets_x[r][cc]
            nes = sorted({nes_nearest(final[v]) for v in vals if v in final})
            unresolved = sorted(v for v in vals if v not in final)
            cells.append({"row": c, "col": cc, "atari": sorted(vals),
                          "nes": nes, "unresolved_atari": unresolved,
                          "conditional": bool(unresolved)})
    all_nes = sorted({i for cell in cells for i in cell["nes"]})
    print(f"distinct NES colours over the whole screen: {len(all_nes)} "
          f"(NES limit: 4 palettes x 3 + backdrop = 13)")

    def cover_search(cells, backdrop):
        need = {i: set(cell["nes"]) - ({backdrop} if backdrop is not None else set())
                for i, cell in enumerate(cells)}
        if any(len(s) > 3 for s in need.values()):
            return None
        used_cols = sorted({c for s in need.values() for c in s})
        # candidate palettes: every 3-subset of the colours actually needed
        cands = []
        for i, s in need.items():
            ok = []
            for a in range(len(used_cols)):
                for b in range(a + 1, len(used_cols)):
                    for d in range(b + 1, len(used_cols)):
                        trip = (used_cols[a], used_cols[b], used_cols[d])
                        if s <= set(trip):
                            ok.append(trip)
            cands.append(sorted(set(ok)))
            if not cands[-1]:
                return None
        order = sorted(range(len(cells)), key=lambda i: len(cands[i]))
        assign = {}

        def bt(k, used):
            if k == len(order):
                return True
            i = order[k]
            for p in cands[i]:
                u = used | {p}
                if len(u) > 4:
                    continue
                assign[i] = p
                if bt(k + 1, u):
                    return True
                del assign[i]
            return False
        if bt(0, frozenset()):
            return {"backdrop": backdrop,
                    "assignment": {str(i): [f"#{c:02X}" for c in p]
                                   for i, p in assign.items()}}
        return None

    result = None
    for bd in [None] + all_nes:
        r = cover_search(cells, bd)
        if r:
            result = r
            break
    failing = []
    if result is None:
        # find the minimal-violation explanation: cells whose NES set minus the
        # best single colour exceeds 3, or cells with >4 colours total
        best = max(all_nes, key=lambda b: sum(
            1 for cell in cells if len(set(cell["nes"]) - {b}) <= 3))
        for cell in cells:
            if len(set(cell["nes"]) - {best}) > 3:
                failing.append(cell)
        result = {"backdrop": None, "best_single_colour": f"#{best:02X}"}
    print("== 4-palette + backdrop feasibility ==")
    n_cond = sum(1 for cell in cells if cell["conditional"])
    if result and "assignment" in result:
        bd = result["backdrop"]
        print("  FEASIBLE on the measured-colour subset with backdrop "
              + ("(none)" if bd is None else f"#{bd:02X}")
              + f"  ({n_cond} of {len(cells)} cells also contain an "
                "unresolved value and are conditional)")
    else:
        print(f"  NOT feasible with 4 palettes + one backdrop; "
              f"{len(failing)} cell(s) exceed 3 non-backdrop colours")
        for cell in failing[:12]:
            print(f"    cell(row {cell['row']}, col {cell['col']}): atari "
                  + " ".join(f"${v:02X}" for v in cell["atari"])
                  + " -> nes " + " ".join(f"#{i:02X}" for i in cell["nes"]))

    # ---- sprite facts
    colpm = set()
    for p, td in tds.items():
        for hs in td.get("hw_samples", []):
            colpm.update(hs.get("pmg", {}).get("colpm", []))
    shot_active_max = {}
    for name in ("play_fire", "p2_fire", "bonus_two_player_highscore",
                 "round_idle_expiry"):
        p = ROOT / "tests" / "data" / f"atari_trace_{name}.json"
        if not p.exists():
            continue
        td = json.loads(p.read_text())
        regions = td["meta"]["format"]["regions"]
        cur = {r: bytearray(td["frames"][0]["full"][r]) for r in regions}
        mx = 0
        offset = defaultdict(int)
        for i in range(0, len(td["frames"])):
            if i > 0:
                for r, diff in td["frames"][i].items():
                    if r == "i":
                        continue
                    for off, v in diff.items():
                        cur[r][int(off)] = v
            blk = cur["blk"]
            act = sum(1 for o in range(0x23, 0x33) if blk[o])
            mx = max(mx, act)
            for o in range(0x23, 0x33):
                if blk[o]:
                    offset[o - 0x23] += 1
        shot_active_max[name] = {"max_nonzero_slot_bytes": mx,
                                 "byte_offsets_0x23..0x32_hit_counts":
                                     dict(sorted(offset.items()))}
    print("== shot-slot activity ($3023-$3032, [!] slot semantics unverified) ==")
    for k, v in shot_active_max.items():
        print(f"  {k}: max concurrent nonzero = {v['max_nonzero_slot_bytes']}")

    if padded:
        print("note:", len(padded), "short scanlines padded with 0 "
              "(LMS within 320 bytes of end of screen RAM):", padded[:6])
    report = {
        "method": "measured: Atari RGB from golden-screenshot pixels; colour "
                  "sets from rebuilt screen states (boot image + frame 0 + "
                  "every 400th frame of 11 traces); cells on the NES 16px "
                  "grid with screen at NES y=8..223",
        "nes_palette_source": "measured Mesen default master palette "
                              "(mesen_get_palette, 2026-12-16; 64 entries read "
                              "back after writing 0x00..0x3F into palette RAM)",
        "atari_rgb_measured_median_crosscheck": {
            f"${v:02X}": d for v, d in atari_rgb.items()},
        "atari_colour_map": {f"${v:02X}": {
            "rgb": (f"#{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
                    if (rgb := final.get(v)) else None),
            "basis": basis.get(v)} for v in sorted(set(final) | set(UNRESOLVED))},
        "flat_row_anchors": {f"${v:02X}": {
            "rgb": f"#{a['rgb'][0]:02X}{a['rgb'][1]:02X}{a['rgb'][2]:02X}",
            "rows": sorted(a["rows"]), "shots": len(a["shots"]),
            "worst_share": a["share"]} for v, a in sorted(anchors.items())},
        "unresolved_values": [f"${v:02X}" for v in UNRESOLVED],
        "atari_values_unused_on_screen": [f"${v:02X}" for v in unused],
        "outlier_clusters": [{"rgb_approx": f"#{k[0]*16:02X}{k[1]*16:02X}{k[2]*16:02X}",
                              "count": len(pts),
                              "screen_rows": sorted(set(y // 8 for y, _, _ in pts))}
                             for k, pts in sorted(outliers.items(),
                                                  key=lambda kv: -len(kv[1]))],
        "row_colour_sets": {r: [f"${v:02X}" for v in sorted(s)]
                            for r, s in enumerate(row_colsets)},
        "bands": band_info,
        "cells": cells,
        "distinct_nes_colours": len(all_nes),
        "feasibility": result,
        "screenshot_frame_clamps": [
            {"trace": t, "screenshot": s, "frame_field": f, "used_idx": u}
            for t, s, f, u in clamped],
        "sprites": {
            "colpm_observed": sorted(colpm),
            "colpm_note": "DLI line 40 sets COLPM0-3=$2A; hw_samples confirm "
                          "all four $2A on every sampled boundary",
            "object_inventory": "4 player glyphs ($341C/$351C/$3620/$3720) + "
                                "4 missiles = 8 PMG objects max; NES limit is "
                                "8 sprites/line -> fits exactly, no margin for "
                                "extra PMG-style objects (explosions must be "
                                "BG tiles or shape swaps)",
            "shot_slot_activity": shot_active_max,
        },
    }
    OUT_JSON.write_text(json.dumps(report, indent=1) + "\n")
    print("wrote", OUT_JSON)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())