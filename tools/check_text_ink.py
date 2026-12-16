#!/usr/bin/env python3
"""Assert the mode-2 text rows carry letter-like ink (long horizontal runs of
PF1 dark pixels), not sparse dots: per text row, the max run of >=3 consecutive
dark pixels within a char cell column band, and total ink within a sane range.

Rows 12-15 + 17 (title text, row 16 is the blank separator), 24-25 (HUD).
Uses the decoded frame (GTIA values).  Row shift: visible row r shows DL row
r+1, so these visible indices are one less than the display-list rows.
Exit 0 iff every checked row passes; prints per-row metrics."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
while not (ROOT / "tests").is_dir() and ROOT != ROOT.parent:
    ROOT = ROOT.parent
sys.path.insert(0, str(ROOT / "tools"))
from analyse_display import decode_frame, reconstruct, load_scenario  # noqa: E402

TRACE = ROOT / "tests/data/atari_trace_title_attract.json"


def run_lengths(values):
    """values: list of 0/1 per x for one scanline of the row."""
    runs = []
    cur = 0
    for v in values:
        if v:
            cur += 1
        else:
            if cur:
                runs.append(cur)
            cur = 0
    if cur:
        runs.append(cur)
    return runs


def main() -> int:
    d, regions = reconstruct(TRACE, 1)
    sc = load_scenario("title_attract")
    row_table = frame_state = None
    if sc is not None:
        row_table = sc["row_table"]
        frame_state = next((fr for fr in sc["frames"] if fr["f"] == 1), None)
    img, meta = decode_frame(regions, row_table, frame_state)
    ok = True
    # Row shift: visible row r shows DL row r+1, so the title's DL rows 13-18
    # land on visible rows 12-17.  Text rows are 12-15 + 17; 16 is the blank
    # separator; the HUD (DL rows 25-26) lands on visible rows 24-25.
    for r in [12, 13, 14, 15, 17, 24, 25]:
        textcol = 0x04 if r < 20 else 0x00
        dark = []
        ink = 0
        for ly in range(8):
            rowvals = [1 if img[r * 8 + ly][x] == textcol else 0 for x in range(320)]
            ink += sum(rowvals)
            runs = run_lengths(rowvals)
            dark.append(max(runs) if runs else 0)
        # letters: scanlines with 3+ px runs (horizontal strokes), sane ink
        good = max(dark) >= 3 and 150 <= ink <= 320 * 8 * 0.5
        if not good:
            ok = False
        print(f"row {r}: ink={ink} per-scanline max-run={dark} -> {'PASS' if good else 'FAIL'}")
    # row 16 must stay blank (separator between EPYX and BALLY/MIDWAY lines)
    ink16 = sum(1 for ly in range(8) for x in range(320)
                if img[16 * 8 + ly][x] == 0x04)
    if ink16:
        ok = False
    print(f"row 16 blank-ink={ink16} (want 0) -> {'PASS' if ink16 == 0 else 'FAIL'}")
    print("TEXT-INK CHECK:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())