#!/usr/bin/env python3
"""Shared helpers for the Seawolf II Stage-1 step-5 asset/tooling scripts.

Everything here is deterministic and host-only:
  * ANTIC display-list walking for this game's display lists (the opcode
    shapes actually used by Seawolf II, cross-checked against the
    Altirra-decoded capture assets/atari/runtime/boot/play_dlist.json);
  * screen-RAM row decoding (mode 4 / mode 2) with HSCROL;
  * the accepted 0.8x horizontal resample mapping
    (x_atari = floor((x_nes + 0.5) * 5 / 4), docs/FEASIBILITY.md section 3);
  * golden-trace region reconstruction (frame 0 "full" + diff records).

No emulator, no network. All address constants come from the loaded image or
from the golden traces' own meta (checked at import time where cheap).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGE = ROOT / "assets" / "atari" / "extracted" / "mem_0400_3BFF.bin"
IMAGE_BASE = 0x0400
IMAGE_SIZE = 14336

SCREEN_BASE = 0x2500
SCREEN_LEN = 0xB00          # $2500-$2FFF captured as trace region "scr"

# Screen geometry (docs/atari_symbols.md / PORTING_PLAN 2.2 / movement doc 2):
ROWS = 27                   # 27 x 8-line rows
ROW_H = 8
SCR_W_PX = 320
SCR_W_CH = 40               # chars per row in both mode 2 and mode 4

# The 16 HSCROL rows (display row -> $3008 counter index), movement doc §2.
HSCROL_ROWS = {7: 0, 8: 0, 9: 1, 10: 1, 11: 2, 12: 2, 13: 3, 14: 3,
               15: 4, 16: 4, 17: 5, 18: 5, 21: 7, 22: 7, 23: 8, 24: 8}


def load_image() -> bytes:
    img = IMAGE.read_bytes()
    if len(img) != IMAGE_SIZE:
        raise SystemExit(f"image size {len(img)} != {IMAGE_SIZE}")
    return img


def img_slice(img: bytes, addr: int, length: int) -> bytes:
    off = addr - IMAGE_BASE
    if off < 0 or off + length > len(img):
        raise SystemExit(f"slice ${addr:04X}+{length} outside image")
    return img[off:off + length]


# The game's mode-4 character generator is static in the loaded image and is
# selected by CHBASE $38.  Keeping it here lets mode4_pixel() do the real
# glyph fetch instead merely reinterpreting the screen-code byte.
CHARSET_MODE4 = img_slice(load_image(), 0x3800, 0x400)


# ---------------------------------------------------------------- DL walking
# Opcode shapes present in this game's display lists (validated against
# assets/atari/runtime/boot/play_dlist.json, an Altirra-decoded capture):
#   $70/$F0  blank rows (1 byte)
#   $C4/$D4/$84/$04/$54  mode-4 rows; $C4/$D4/$54 carry a 2-byte LMS
#   $42/$C2  mode-2 rows;        $42/$C2 carry a 2-byte LMS
# Only "has LMS operand?" and "mode" matter below; DLI/NMI bits are ignored
# (the DLI schedule lives in docs/atari_models.md 4c §3).
_DL_LMS_OPS = {0x42, 0x44, 0x54, 0xC2, 0xC4, 0xD4}


def dl_entry_len(op: int) -> int:
    return 3 if op in _DL_LMS_OPS else 1


def dl_mode(op: int) -> str:
    if op in (0x70, 0xF0, 0x00):
        return "blank"
    if (op & 0x0F) == 2:
        return "mode2"
    if (op & 0x0F) == 4:
        return "mode4"
    raise ValueError(f"unknown DL opcode ${op:02X}")


def build_row_table(disp: bytes) -> list[dict]:
    """Walk the live display list copy ($0500 window, disp = $0500-$05FF) and
    return the 27 row descriptors {row, dl, kind, lms, has_lms}. The walk uses
    the opcode shapes above; it is validated by the callers against
    docs/display_model_state.json (kinds) and against the 16 HSCROL-row LMS
    pointers (values)."""
    rows = []
    addr = 0x051F
    end = 0x0500 + len(disp)
    for r in range(ROWS):
        op = disp[addr - 0x0500]
        kind = dl_mode(op)
        has_lms = op in _DL_LMS_OPS
        lms = None
        if has_lms:
            lms = disp[addr + 1 - 0x0500] | (disp[addr + 2 - 0x0500] << 8)
        rows.append({"row": r, "dl": addr, "kind": kind, "lms": lms,
                     "has_lms": has_lms})
        addr += dl_entry_len(op)
    return rows


def row_lms_sequence(rows: list[dict]) -> list[int | None]:
    """Effective LMS per row: entries with an operand set it, entries without
    inherit previous+40 (ANTIC auto-advance across a row of 40 bytes)."""
    seq = []
    prev = None
    for r in rows:
        if r["kind"] == "blank":
            seq.append(None)
        elif r["has_lms"]:
            seq.append(r["lms"])
            prev = r["lms"]
        else:
            seq.append(None if prev is None else prev + 40)
            if prev is not None:
                prev = prev + 40
    return seq


# ---------------------------------------------------------------- trace io
TRACE_DIR = ROOT / "tests" / "data"


def trace_regions(path: Path) -> list[dict]:
    """Reconstruct the full region bytes of every frame of a golden trace.
    Returns a list (per frame) of {region: bytes}."""
    d = json.loads(path.read_text())
    regions = d["meta"]["format"]["regions"]
    order = list(regions.keys())
    cur = {name: bytearray(d["frames"][0]["full"][name]) for name in order}
    out = []
    for i, fr in enumerate(d["frames"]):
        if i > 0:
            for name, diff in fr.items():
                if name == "i":
                    continue
                for off, val in diff.items():
                    cur[name][int(off)] = val
        out.append({name: bytes(cur[name]) for name in order})
    return d, out


# ---------------------------------------------------------------- resample
NES_TILE_W = 8


def src_x_for_nes(x_nes: int) -> int:
    """Accepted mapping (docs/FEASIBILITY.md §3): x_atari = floor((x+0.5)*5/4)."""
    return ((x_nes + 0) * 5 + 2) // 4   # floor((x+0.5)*5/4) in integers


def nes_columns(n: int = 32) -> list[tuple[int, int]]:
    """(x_nes_start, x_src_start) per output tile column: tile t covers
    x_nes 8t..8t+7 and samples source columns 10t..10t+9 (10 src px per 8)."""
    cols = []
    for t in range(n):
        xs = src_x_for_nes(8 * t)
        cols.append((8 * t, xs))
    return cols


# ---------------------------------------------------------------- mode rows
def decode_mode4_row(scr: bytes, lms: int, hscrol: int) -> list[list[int]]:
    """One 8-line mode-4 row -> list of 8 scanlines, each 40 bytes of screen
    codes starting at LMS. (Pixel colour resolution is done by the callers.)"""
    base = lms - SCREEN_BASE
    return [list(scr[base + r * 40: base + (r + 1) * 40]) for r in range(ROW_H)]


def decode_mode2_row(scr: bytes, lms: int) -> list[list[int]]:
    base = lms - SCREEN_BASE
    return [list(scr[base + r * 40: base + (r + 1) * 40]) for r in range(ROW_H)]


def mode4_pixel(scanline: list[int], x_px: int, hscrol: int,
                line: int) -> tuple[int, int]:
    """(color_index 0-3, inverse) for physical pixel x_px of a mode-4 row.

    ANTIC mode 4 is a glyph mode: the screen byte's low seven bits select one
    of 128 eight-byte glyphs in the active $3800 charset.  Each glyph byte
    holds four two-bit colour indices, MSB first; every logical pixel is drawn
    as two physical pixels.  This is the five-colour ANTIC character mode:
    screen-code bit 7 makes the `11` pixel pattern use the fifth playfield
    colour PF3=COLPF3 instead of PF2 (the pixel bits are not complemented).
    The caller (analyse_display.decode_frame) applies that colour rule; this
    helper only returns the raw index and the bit-7 flag.  `hscrol` is
    already the physical-pixel fetch-window offset: 0 for a row without DL bit
    4, and 32 - counter*2 for an HSCROL-enabled row (32 px prefetch plus the
    HSCROL delay; verified live 2026-12-16), so the scanline must carry the
    44 fetched glyph bytes.  `line` is the 0..7 scanline within the eight-line
    character row."""
    fx = x_px + hscrol              # fetch-space position
    k = fx >> 3
    if k < 0 or k >= len(scanline):
        return (0, 0)
    code = scanline[k]
    glyph = code & 0x7F
    bit = fx & 7
    lp = bit >> 1                   # logical pixel 0-3 within the glyph byte
    gb = CHARSET_MODE4[glyph * 8 + line]
    ci = (gb >> (6 - 2 * lp)) & 3
    return (ci, 1 if code & 0x80 else 0)


def mode2_pixel(scanline: list[int], x_px: int, hscrol: int) -> tuple[int, int]:
    fx = x_px + hscrol
    k = fx >> 3
    if k < 0 or k >= len(scanline):
        return (0, 0)
    code = scanline[k]
    bit = fx & 7
    px = 1 if code & (0x80 >> bit) else 0
    return (px, 1 if code & 0x80 else 0)