#!/usr/bin/env python3
"""Stage 1 step 5 - Seawolf II asset/data extraction (byte-exact, from the image).

Source of truth: assets/atari/extracted/mem_0400_3BFF.bin (the working game
image $0400-$3BFF, SHA-256 checked below). Every table region is written
byte-exact to assets/atari/extracted/tables/<name>.bin and listed, with its
source address, length and disassembly references, in
assets/atari/extracted/manifest.json. Nothing is redrawn or synthesised:
PNG sheets are renderings of extracted bytes only.

Also produced here:
  * tables/            byte-exact table regions (sound, colour, DLI, screen/DL,
                       strings, shot-shape, PMG sources, pointer tables)
  * screens/           screen RAM $2500-$2FFF + decoded boot/title/HUD text rows
  * pmg/               PMG glyph-source render + live PMG-memory observations
                       reconstructed from the 11 golden traces (tests/data)
  * font_glyph_sheet.png + font_ascii_map.json   mode-2 font sheet and the
                       glyph->ASCII mapping (basis per glyph: verified-by-
                       on-screen-string vs visual decode vs graphics)
  * manifest.json      every file under extracted/: source address/range or
                       derivation, size, sha256

Deterministic and re-runnable: no timestamps, fixed order, no randomness.
--verify re-checks: manifest sha256s, byte-exact round-trip of every table
against the image, XEX-segment provenance of the image, and extraction
determinism (re-extract into a temp dir and compare byte-for-byte).
Prints PASS/FAIL per check; exit code 0 iff all pass.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atari_dlkit as K  # noqa: E402

from PIL import Image, ImageDraw  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "atari" / "extracted"
SEG = ROOT / "assets" / "atari" / "segments" / "seg00_6380_9C00.bin"
IMAGE_SHA = "c844b16376705f2bf60398a4b31d9b247e17453cec18b969dea41fd560364e5d"

# --------------------------------------------------------------------------
# Table specs: (file, addr, len, refs, note).  refs = disassembly addresses
# in docs/atari_disasm_0400.txt that read/write the region (xref survey of
# 2026-12-16); [open] marks regions with no found reference or open identity.
# --------------------------------------------------------------------------
TABLES = [
    ("music_pitch_tables_08c1", 0x08C1, 128,
     ["$088E", "$0894", "$089A", "$08A0"],
     "title-music pitch tables: 4 x 32 bytes = ch1 $08C1, ch2 $08E1, ch3 $0901, "
     "ch4 $0921 (docs/atari_models.md 4e §5)"),
    ("boat_x_init_0941", 0x0941, 4,
     ["$069B"],
     "boat X init bytes 40 48 C0 C8 -> $303B-$303E"),
    ("pmg_glyph_sources_0945", 0x0945, 32,
     ["$067E", "$0684", "$068A", "$0690"],
     "4 player glyph shapes, 8 bytes each: $0945->$341C, $094D->$351C, "
     "$0955->$3620, $095D->$3720 (copied by INIT $067E-$0697)"),
    ("score_values_11d5", 0x11D5, 8,
     ["$0D49"],
     "score-per-target-value table 00 01 01 03 03 05 05 10 (BCD add on hit)"),
    ("mission_msg6_11df", 0x11DF, 6,
     ["$1249"],
     "6-char mission message source copied to $0580+ by MSG_COPY_1244"),
    ("next_bonus_str_11f1", 0x11F1, 19,
     ["$10E8"],
     "\"NEXT BONUS TIME AT \" (screen codes = byte - $20 at $10E8-$10F2)"),
    ("rank_str_1204", 0x1204, 20,
     ["$1015"],
     "\"ADMIRAL ENSIGN  !!!!\"; rank row $2EB8 = byte - $20 (half chosen by $04CE)"),
    ("exclaim_hud_1214", 0x1214, 31,
     ["$11A8"],
     "exclamation/ammo label source for the results block ($11A8 copies with "
     "-$20 to $05B2+; Y selects $1214+Y, up to $1239)"),
    ("reload_str_1233", 0x1233, 17,
     ["$11A8 (via Y up to $25)"],
     "\" RELOAD\" + padding; reached only through the $11A8 loop offset"),
    ("hud_labels_1f86", 0x1F86, 9,
     ["$06C8", "$06DE"],
     "\"TIMESCORE\"; INIT copies 4+5 bytes with SBC #$A0 to $0593/$0597 "
     "(HUD label glyphs)"),
    ("dli_pal_mix_15ac", 0x15AC, 12,
     ["$097B", "$0985", "$1492", "$14D2", "$1519", "$152B", "$1531", "$1551",
      "$1585"],
     "$15AC-$15B1 source + $15B2-$15B7 VBI-mixed copies (EOR $4F / AND $4E at "
     "$097E-$098C); DLI bands read the mixed half"),
    ("dli_chain_15b8", 0x15B8, 28,
     ["$14B9", "$14BF"],
     "DLI dispatch tables: hi byte $15B8, lo byte $15C6 (14 entries each)"),
    ("row_offsets_15d4", 0x15D4, 16,
     ["$0BA4", "$0BCE", "$0BD3", "$0C9B", "$0CFC", "$128B", "$136D"],
     "per-row DL offsets 0A 10 16 1C 22 28 32 32 38 ... (row-pair LMS patching)"),
    ("type_delay_15dd", 0x15DD, 8,
     ["$0C69"], "TYPE_DELAY table (target move cadence)"),
    ("type_dir_15e7", 0x15E7, 8,
     ["$0C7A"], "TYPE_DIR table (initial target direction)"),
    ("shot_shape_tbl_1f42", 0x1F42, 16,
     ["$0A65-$0A6B (table select)", "$0A73", "$0AC6"],
     "shot/explosion shape tables selected by shot life: $1F42 (life >= $90 or "
     "< $68) and $1F4A ($68..$8F); 8 bytes each, 2 bits/pixel after AND #$C0"),
    ("shot_shape_tbl_1f52", 0x1F52, 8,
     ["[open] no reference found"],
     "third 8-byte pattern after the two shot tables; no reader found in the "
     "reachable image (kept for completeness)"),
    ("pm_lane_masks_1f76", 0x1F76, 16,
     ["$0A9A", "$0AC8"],
     "per-slot bit-lane masks: $1F76 = 03 0C 30 C0 (x2) for the OR-in layer, "
     "$1F7E = FC F3 CF 3F for the clear layer"),
    ("ptr_tables_1e80", 0x1E80, 32,
     ["$13A6", "$13AE", "$13B5", "$13BA", "$13D8", "$13DD"],
     "pointer pair tables used by COPY16_139E (target spawn / explosion glyph "
     "refresh). [open] values as stored are not coherent RAM pointers; identity "
     "unresolved - see docs/atari_assets.md open items"),
    ("slot_lookup_1f8f", 0x1F8F, 8,
     ["$0E8A"], "identity 00..07: shot slot = $1F8F[(player<<2)+ammo]"),
    ("bucket_tbl_1f5a", 0x1F5A, 6,
     ["$0CE0"], "collision row-bucket thresholds 40 50 60 70 80 90"),
    ("color_init_1f61", 0x1F61, 9,
     ["$065C"], "9-byte GTIA shadow init -> $02C0-$02C8 (0C 0C 0E 0E 2E 0C C4 00 36)"),
    ("dli_col_sources_1f6a", 0x1F6A, 12,
     ["$13F1", "$140D", "$1429", "$143E", "$1456", "$1480", "$1489", "$1513"],
     "DLI colour sources: $1F6A-$1F6D COLPM0-3, $1F6E COLPF0, $1F6F COLPF2, "
     "$1F70 COLPF2/COLPF1 sites, $1F73-$1F75 COLBK bands"),
    ("sfx_shot_freq_1ea2", 0x1EA2, 32,
     ["$0EFE"], "shot SFX AUDF1 envelope (freq), indexed by $3084 after DEC"),
    ("sfx_shot_ctrl_1ec2", 0x1EC2, 32,
     ["$0EF8"], "shot SFX AUDC1 envelope (volume 08->00 written low->high order)"),
    ("sfx_boom_ctrl_1ee2", 0x1EE2, 32,
     ["$0F13"], "explosion SFX AUDC2 envelope (volume 00->0F written low->high)"),
    ("sfx_boom_freq_1f02", 0x1F02, 32,
     ["$0F0D"], "explosion SFX AUDF2 envelope 40..5F"),
    ("sfx_ch3_pattern_1f22", 0x1F22, 16,
     ["$0F3C"], "type-5/6 periodic noise AUDC3 pattern, $14 & $0F indexed"),
    ("sfx_ch4_pattern_1f32", 0x1F32, 16,
     ["$0F62"], "type-7 tone AUDC4 pattern, ($14>>2) & $0F indexed"),
    ("dl_template_2512", 0x2512, 80,
     ["$0CA0", "$1374", "$0707 copy loop"],
     "display-list template copied to $051F at INIT and restored by RESET_ROW_136D"),
    ("dl_boot_window_051f", 0x051F, 80,
     ["SDLSTL $0230 = $051F (set $074C-$0753)"],
     "live display-list window bytes as stored in the load image (title-state list)"),
    ("pageflip_src_2500", 0x2500, 18,
     ["$09CD"], "attract page-flip source: 18 bytes copied to $053A-$054B each VBI"),
    ("copy2_src_2d26", 0x2D26, 80,
     ["$070D"], "second 80-byte copy source at INIT ($070D loop); mostly zero"),
    ("screenram_2500", 0x2500, 0xB00,
     ["LMS targets throughout; rows decoded in screens/boot_rows.json"],
     "whole screen RAM region $2500-$2FFF as stored in the load image"),
]

# mode-2 font: glyph -> ASCII where justified. Verified = the glyph is proven
# by an on-screen string that the game renders through a known -\$20 path
# (rank row $1015, message row $10E8, results labels $11A8, BCD nibble| $10
# at $1358). Visual = decoded by reading the extracted bitmap; no on-screen
# instance observed. gfx = graphics/special, no ASCII claim.
FONT_MAP = {
    0x00: (" ", "verified", "space; on-screen text rows contain spaces"),
    0x01: ("!", "verified", "exclamation; \"!!!!\" ammo marks via $11A8 path"),
    0x08: ("(", "verified", "paren; \"(C) (P)\" title line via ASCII-0x20 path"),
    0x09: (")", "verified", "paren; \"(C) (P)\" title line"),
    0x0F: ("/", "verified", "slash; \"BALLY/MIDWAY\" title line"),
    0x10: ("0", "verified", "digit; BCD display adds $10 to nibble ($1358)"),
    0x11: ("1", "verified", "digit; BCD display"),
    0x12: ("2", "verified", "digit; BCD display"),
    0x13: ("3", "verified", "digit; BCD display"),
    0x14: ("4", "verified", "digit; BCD display"),
    0x15: ("5", "verified", "digit; BCD display"),
    0x16: ("6", "verified", "digit; BCD display"),
    0x17: ("7", "verified", "digit; BCD display"),
    0x18: ("8", "verified", "digit; BCD display"),
    0x19: ("9", "verified", "digit; BCD display"),
    0x1A: (":", "verified", "colon; \"LEVEL:\"/\"TIME\" rows; string $11xx path"),
    0x21: ("A", "verified", "rank row ADMIRAL/ENSIGN via $1015 (ASCII-0x20)"),
    0x22: ("B", "verified", "rank/message path"),
    0x23: ("C", "verified", "rank/message path"),
    0x24: ("D", "verified", "rank row ADMIRAL"),
    0x25: ("E", "verified", "rank row ENSIGN"),
    0x26: ("F", "verified", "rank/message path"),
    0x27: ("G", "verified", "rank row ENSIGN"),
    0x28: ("H", "verified", "rank/message path"),
    0x29: ("I", "verified", "rank row ADMIRAL"),
    0x2A: ("J", "visual", "alphabetical run $21-$3A = A-Z"),
    0x2B: ("K", "visual", "alphabetical run"),
    0x2C: ("L", "verified", "rank row ADMIRAL"),
    0x2D: ("M", "verified", "rank row ADMIRAL"),
    0x2E: ("N", "verified", "message NEXT BONUS"),
    0x2F: ("O", "verified", "message BONUS/TIME"),
    0x30: ("P", "verified", "rank/message path"),
    0x31: ("Q", "visual", "alphabetical run"),
    0x32: ("R", "verified", "rank row ADMIRAL"),
    0x33: ("S", "verified", "HUD SCORE"),
    0x34: ("T", "verified", "HUD TIME"),
    0x35: ("U", "visual", "alphabetical run"),
    0x36: ("V", "visual", "alphabetical run"),
    0x37: ("W", "visual", "alphabetical run"),
    0x38: ("X", "visual", "alphabetical run"),
    0x39: ("Y", "visual", "alphabetical run"),
    0x3A: ("Z", "visual", "alphabetical run"),
    0x70: ("p", "visual", "lowercase run $70-$7A = p-z (no on-screen instance)"),
    0x71: ("q", "visual", "lowercase run"),
    0x72: ("r", "visual", "lowercase run"),
    0x73: ("s", "visual", "lowercase run"),
    0x74: ("t", "visual", "lowercase run"),
    0x75: ("u", "visual", "lowercase run"),
    0x76: ("v", "visual", "lowercase run"),
    0x77: ("w", "visual", "lowercase run"),
    0x78: ("x", "visual", "lowercase run"),
    0x79: ("y", "visual", "lowercase run"),
    0x7A: ("z", "visual", "lowercase run"),
}
FONT_SPECIAL = {
    0x01: "block", 0x02: "double arrow (left head)", 0x03: "double arrow (right head)",
    0x08: "paren/curve right", 0x09: "paren/curve left", 0x0F: "slash /",
}


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# --------------------------------------------------------------------------
def extract_tables(img: bytes, out: Path) -> list[dict]:
    tdir = out / "tables"
    tdir.mkdir(parents=True, exist_ok=True)
    entries = []
    for name, addr, length, refs, note in TABLES:
        data = K.img_slice(img, addr, length)
        (tdir / f"{name}.bin").write_bytes(data)
        entries.append({
            "path": f"tables/{name}.bin",
            "source": {"kind": "image_range", "addr": f"${addr:04X}",
                       "len": length, "refs_disasm": refs},
            "note": note,
            "size": length, "sha256": sha(data),
        })
    return entries


def render_glyph(cs1: bytes, g: int, scale: int = 8) -> Image.Image:
    img = Image.new("RGB", (8 * scale, 8 * scale), (16, 16, 16))
    d = ImageDraw.Draw(img)
    for r in range(8):
        b = cs1[g * 8 + r]
        for x in range(8):
            if (b >> (7 - x)) & 1:
                d.rectangle([x * scale, r * scale, (x + 1) * scale - 1,
                             (r + 1) * scale - 1], fill=(255, 255, 255))
    return img


def render_pmg(out: Path, img: bytes) -> dict:
    pdir = out / "pmg"
    pdir.mkdir(parents=True, exist_ok=True)
    src = K.img_slice(img, 0x0945, 32)
    # 4 glyphs side by side, labelled by destination
    W, H = 4 * 8 * 8 + 3 * 8, 8 * 8 + 12
    sheet = Image.new("RGB", (W, H), (24, 24, 24))
    d = ImageDraw.Draw(sheet)
    dests = ["$341C", "$351C", "$3620", "$3720"]
    for i in range(4):
        g = src[i * 8:(i + 1) * 8]
        for r in range(8):
            b = g[r]
            for x in range(8):
                if (b >> (7 - x)) & 1:
                    d.rectangle([i * (8 * 8 + 8) + x * 8, 12 + r * 8,
                                 i * (8 * 8 + 8) + x * 8 + 7, 12 + r * 8 + 7],
                                fill=(255, 255, 255))
        d.text((i * (8 * 8 + 8) + 4, 0), dests[i], fill=(255, 255, 0))
    sheet.save(pdir / "pmg_glyph_sources.png")
    return {"path": "pmg/pmg_glyph_sources.png",
            "source": {"kind": "derived", "from": ["tables/pmg_glyph_sources_0945.bin"],
                       "note": "8x rendering of the four 8-byte player shapes"},
            "size": (pdir / "pmg_glyph_sources.png").stat().st_size,
            "sha256": sha((pdir / "pmg_glyph_sources.png").read_bytes())}


def pmg_live_observations(out: Path) -> dict:
    """Reconstruct $3300-$37FF per golden frame and summarise, per cell, when
    it is written and what ends up in it. Pure extraction from tests/data."""
    res = {"note": "PMG memory $3300-$37FF observations reconstructed from the "
                   "golden traces' pmgmem region diffs (frame0 full + diffs). "
                   "Cells: 8-byte aligned. 'writes' counts byte-level diffs.",
           "scenarios": {}}
    all_cells = {}
    for path in sorted((K.ROOT / "tests" / "data").glob("atari_trace_*.json")):
        name = path.stem.replace("atari_trace_", "")
        d = json.loads(path.read_text())
        regions = d["meta"]["format"]["regions"]
        cur = bytearray(d["frames"][0]["full"]["pmgmem"])
        cells = {}
        for i, v in enumerate(cur):
            if v:
                cells.setdefault(i // 8, {"frame0": [], "writes": 0,
                                          "first": None, "last": None})
                cells[i // 8]["frame0"].append([i % 8, v])
        for fr in d["frames"][1:]:
            diff = fr.get("pmgmem")
            if not diff:
                continue
            for k, v in diff.items():
                o = int(k)
                cur[o] = v
                c = cells.setdefault(o // 8, {"frame0": [], "writes": 0,
                                              "first": None, "last": None})
                c["writes"] += 1
                if c["first"] is None:
                    c["first"] = fr["i"]
                c["last"] = fr["i"]
        per = {}
        for c, info in sorted(cells.items()):
            addr = 0x3300 + c * 8
            per[f"${addr:04X}"] = {
                "frame0_nonzero": info["frame0"], "writes": info["writes"],
                "first_frame": info["first"], "last_frame": info["last"],
                "final": [cur[c * 8 + j] for j in range(8)],
            }
        res["scenarios"][name] = {"frames": len(d["frames"]), "cells": per}
        for c in cells:
            all_cells.setdefault(0x3300 + c * 8, set()).add(name)
    res["distinct_cells_all_scenarios"] = {
        f"${a:04X}": sorted(s) for a, s in sorted(all_cells.items())}
    pdir = out / "pmg"
    pdir.mkdir(parents=True, exist_ok=True)
    (pdir / "pmg_live_observations.json").write_text(json.dumps(res, indent=1))
    return {"path": "pmg/pmg_live_observations.json",
            "source": {"kind": "derived",
                       "from": ["tests/data/atari_trace_*.json (pmgmem region)"],
                       "note": "per-cell write timelines of $3300-$37FF"},
            "size": (pdir / "pmg_live_observations.json").stat().st_size,
            "sha256": sha((pdir / "pmg_live_observations.json").read_bytes())}


def decode_text_rows(scr: bytes, disp: bytes, lms_seq: list) -> list[dict]:
    """Decode the mode-2 text rows of one screen state into strings using the
    glyph->ASCII map (unknown codes become '\\xNN' markers)."""
    out = []
    cs = K.img_slice(K.load_image(), 0x2000, 1024)
    inv = {}
    for code, (ch, _b, _n) in FONT_MAP.items():
        inv[ch] = code
    for r, lms in enumerate(lms_seq):
        if lms is None or r not in (19, 20, 25, 26):
            continue
        base = lms - K.SCREEN_BASE if 0x2500 <= lms < 0x3000 else None
        if base is None:
            # text rows can be fetched from the $0500 window (HUD buffer)
            base = lms - 0x0500 if 0x0500 <= lms < 0x0600 else None
            blob = disp if base is not None else None
            if blob is None:
                out.append({"row": r, "lms": f"${lms:04X}", "text": None})
                continue
        else:
            blob = scr
        lines = []
        for ly in range(8):
            chars = []
            for cx in range(40):
                idx = base + ly * 40 + cx
                if idx >= len(blob):
                    # the $0500 trace window ends at $05FF; rows fetched from
                    # $0580+ run past it - mark the missing tail
                    chars.append("?")
                    continue
                code = blob[idx]
                ch = inv.get(code & 0x7F)
                chars.append(ch if ch else ("\\x%02X" % code))
            lines.append("".join(chars).rstrip())
        out.append({"row": r, "lms": f"${lms:04X}", "text": lines})
    return out


def screens_and_text(out: Path, img: bytes) -> list[dict]:
    sdir = out / "screens"
    sdir.mkdir(parents=True, exist_ok=True)
    ram = K.img_slice(img, 0x2500, 0xB00)
    (sdir / "screenram_2500_2fff.bin").write_bytes(ram)
    entries = [{"path": "screens/screenram_2500_2fff.bin",
                "source": {"kind": "image_range", "addr": "$2500", "len": 0xB00,
                           "refs_disasm": ["LMS targets; see screens/boot_rows.json"]},
                "note": "screen RAM $2500-$2FFF as stored in the load image",
                "size": 0xB00, "sha256": sha(ram)}]

    # boot/title state: walk the image DL window and decode text rows
    rows = K.build_row_table(img[0x0500 - 0x0400: 0x0600 - 0x0400])
    lms = K.row_lms_sequence(rows)
    boot = {"dl_rows": [{"row": r["row"], "dl": f"${r['dl']:04X}", "kind": r["kind"],
                         "lms": (f"${r['lms']:04X}" if r["lms"] else None)}
                        for r in rows],
            "effective_lms": [f"${v:04X}" if v else None for v in lms],
            "text_rows": decode_text_rows(ram, img[0x0500 - 0x0400: 0x0600 - 0x0400],
                                          lms)}
    (sdir / "boot_rows.json").write_text(json.dumps(boot, indent=1))
    entries.append({"path": "screens/boot_rows.json",
                    "source": {"kind": "derived",
                               "from": ["tables/dl_boot_window_051f.bin",
                                        "screens/screenram_2500_2fff.bin"],
                               "note": "DL walk of the image display list + decoded "
                                       "mode-2 rows"},
                    "size": (sdir / "boot_rows.json").stat().st_size,
                    "sha256": sha((sdir / "boot_rows.json").read_bytes())})

    # live text rows from a few goldens (title / play / bonus message)
    live = {}
    for scen in ("title_attract", "play_idle", "bonus_two_player_highscore"):
        p = K.ROOT / "tests" / "data" / f"atari_trace_{scen}.json"
        d = json.loads(p.read_text())
        f0 = d["frames"][0]["full"]
        rows0 = K.build_row_table(f0["disp"])
        lms0 = K.row_lms_sequence(rows0)
        txt0 = decode_text_rows(f0["scr"], f0["disp"], lms0)
        live[scen] = {"frame0_text_rows": txt0}
    (sdir / "live_text_rows.json").write_text(json.dumps(live, indent=1))
    entries.append({"path": "screens/live_text_rows.json",
                    "source": {"kind": "derived",
                               "from": ["tests/data/atari_trace_*.json (scr, disp)"],
                               "note": "mode-2 rows decoded at frame 0 of three "
                                       "goldens (title / play / bonus)"},
                    "size": (sdir / "live_text_rows.json").stat().st_size,
                    "sha256": sha((sdir / "live_text_rows.json").read_bytes())})
    return entries


def font_sheet_and_map(out: Path) -> list[dict]:
    fdir = out
    cs = K.img_slice(K.load_image(), 0x2000, 1024)
    # labeled sheet: 16 x 8, index above each glyph
    CELL, LBL = 8 * 6, 20
    img = Image.new("RGB", (16 * CELL, 8 * (LBL + CELL)), (24, 24, 24))
    d = ImageDraw.Draw(img)
    for g in range(128):
        r, c = divmod(g, 16)
        x0, y0 = c * CELL, r * (LBL + CELL)
        d.text((x0 + 4, y0 + 2), f"{g:02X}", fill=(255, 255, 0))
        lab = FONT_MAP.get(g, (None,))[0]
        if lab:
            d.text((x0 + CELL - 14, y0 + 2), lab, fill=(0, 255, 255))
        tile = render_glyph(cs, g, 6)
        img.paste(tile, (x0, y0 + LBL))
    img.save(fdir / "font_glyph_sheet.png")
    amap = {"note": "mode-2 charset $2000 glyph -> ASCII mapping. basis: "
                    "'verified' = proven by an on-screen string rendered through "
                    "a known ASCII-minus-0x20 screen-code path; 'visual' = decoded "
                    "by reading the extracted bitmap (no on-screen instance "
                    "observed); everything else is graphics/special (see "
                    "FONT_SPECIAL notes in tools/extract_atari_assets.py). "
                    "Screen code = ASCII - 0x20 for the verified set (rank row "
                    "$1015, message row $10E8, results labels $11A8, BCD "
                    "nibble|$10 at $1358).",
            "glyphs": {f"${g:02X}": {"ascii": FONT_MAP[g][0],
                                     "basis": FONT_MAP[g][1],
                                     "note": FONT_MAP[g][2]}
                       for g in sorted(FONT_MAP)},
            "sha256_charset_mode2": sha(cs)}
    (fdir / "font_ascii_map.json").write_text(json.dumps(amap, indent=1))
    ents = []
    for name in ("font_glyph_sheet.png", "font_ascii_map.json"):
        p = fdir / name
        ents.append({"path": name,
                     "source": {"kind": "derived",
                                "from": ["charset_mode2.bin ($2000-$23FF)"],
                                "note": "font sheet / ascii mapping"},
                     "size": p.stat().st_size, "sha256": sha(p.read_bytes())})
    return ents


def build_manifest(out: Path, entries: list[dict]) -> None:
    # add charset outputs from extract_charsets.py if present
    for name, addr, ln in (("charset_mode2.bin", 0x2000, 1024),
                           ("charset_mode4.bin", 0x3800, 1024)):
        p = out / name
        if p.exists():
            data = p.read_bytes()
            entries.append({"path": name,
                            "source": {"kind": "image_range",
                                       "addr": f"${addr:04X}", "len": ln,
                                       "refs_disasm": ["CHBASE $D409 writes "
                                                       "$14F3/$1510/$1525/$14CC"]},
                            "note": "raw charset (tools/extract_charsets.py)",
                            "size": ln, "sha256": sha(data)})
    for name in ("charset_mode2.png", "charset_mode4.png", "charset_info.json"):
        p = out / name
        if p.exists():
            entries.append({"path": name,
                            "source": {"kind": "derived",
                                       "from": ["charset_mode2.bin",
                                                "charset_mode4.bin"]},
                            "note": "glyph atlas / info (tools/extract_charsets.py)",
                            "size": p.stat().st_size,
                            "sha256": sha(p.read_bytes())})
    mem = out / "mem_0400_3BFF.bin"
    if mem.exists():
        entries.insert(0, {"path": "mem_0400_3BFF.bin",
                           "source": {"kind": "source_image",
                                      "note": "the extraction source itself"},
                           "note": "game image $0400-$3BFF",
                           "size": mem.stat().st_size,
                           "sha256": sha(mem.read_bytes())})
    sym = out / "atari_symbols.json"
    if sym.exists():
        entries.append({"path": "atari_symbols.json",
                        "source": {"kind": "derived", "from": ["step-1 survey"]},
                        "note": "symbol map (pre-existing, step 1)",
                        "size": sym.stat().st_size, "sha256": sha(sym.read_bytes())})
    entries.sort(key=lambda e: e["path"])
    man = {"generated_by": "tools/extract_atari_assets.py (deterministic; no timestamps)",
           "source_image": {"file": "assets/atari/extracted/mem_0400_3BFF.bin",
                            "sha256": IMAGE_SHA, "size": K.IMAGE_SIZE},
           "files": entries}
    (out / "manifest.json").write_text(json.dumps(man, indent=1) + "\n")


def run_extract(out: Path) -> list[dict]:
    out.mkdir(parents=True, exist_ok=True)
    img = K.load_image()
    if sha(img) != IMAGE_SHA:
        raise SystemExit("image sha256 mismatch - refusing to extract")
    entries = []
    entries += extract_tables(img, out)
    entries.append(render_pmg(out, img))
    entries.append(pmg_live_observations(out))
    entries += screens_and_text(out, img)
    entries += font_sheet_and_map(out)
    build_manifest(out, entries)
    return entries


# --------------------------------------------------------------------------
def verify(out: Path) -> int:
    fails = 0
    img = K.load_image()
    man = json.loads((out / "manifest.json").read_text())
    # 1. manifest sha/size vs files on disk
    for e in man["files"]:
        p = out / e["path"]
        if not p.exists():
            print(f"FAIL missing {e['path']}"); fails += 1; continue
        data = p.read_bytes()
        if sha(data) != e["sha256"] or len(data) != e["size"]:
            print(f"FAIL sha/size {e['path']}"); fails += 1
    print(f"manifest sha256/size: {'PASS' if fails == 0 else 'FAIL'} "
          f"({len(man['files'])} files)")
    # 2. byte-exact round-trip of every image_range entry against the image
    rt_fail = 0
    n = 0
    for e in man["files"]:
        src = e["source"]
        if src.get("kind") != "image_range":
            continue
        n += 1
        addr = int(src["addr"].lstrip("$"), 16)
        want = K.img_slice(img, addr, src["len"])
        got = (out / e["path"]).read_bytes()
        if want != got:
            print(f"FAIL roundtrip {e['path']}"); rt_fail += 1
    print(f"byte-exact round-trip vs image: {'PASS' if rt_fail == 0 else 'FAIL'} "
          f"({n} image_range files)")
    # 3. provenance: image == XEX load segment payload
    if SEG.exists():
        seg = SEG.read_bytes()
        payload = seg[0x80:0x80 + K.IMAGE_SIZE]
        ok = payload == img
        print(f"XEX segment provenance ($6400-$9BFF -> $0400-$3BFF): "
              f"{'PASS' if ok else 'FAIL'}")
        if not ok:
            fails += 1
    else:
        print("XEX segment provenance: SKIP (segment file absent)")
    # 4. determinism: re-extract into a temp dir and compare
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / "extracted"
        run_extract(tmp)
        tman = json.loads((tmp / "manifest.json").read_text())
        def gset(m):
            return {e["path"] for e in m["files"]
                    if e["path"].startswith(("tables/", "screens/", "pmg/"))
                    or e["path"].startswith("font_")}
        tpaths = gset(tman)
        mpaths = gset(man)
        diff = 0
        if tpaths != mpaths:
            print(f"FAIL determinism file set: only-in-manifest "
                  f"{sorted(mpaths - tpaths)} only-in-tmp {sorted(tpaths - mpaths)}")
            diff += 1
        for p in sorted(tpaths):
            a = (out / p).read_bytes()
            b = (tmp / p).read_bytes()
            if a != b:
                print(f"FAIL determinism {p}"); diff += 1
        def gen_only(m):
            # only the files this script produces (charset_* and the source
            # image/symbols come from other steps and are not re-extracted)
            return [e for e in m["files"]
                    if e["path"].startswith(("tables/", "screens/", "pmg/"))
                    or e["path"].startswith("font_")]
        if json.dumps(gen_only(man), sort_keys=True) != \
                json.dumps(gen_only(tman), sort_keys=True):
            print("FAIL determinism manifest (generated entries differ)")
            diff += 1
        print(f"determinism (re-extract + byte compare): "
              f"{'PASS' if diff == 0 else 'FAIL'}")
        fails += diff
    total_fails = fails + rt_fail
    print("OVERALL:", "PASS" if total_fails == 0 else "FAIL")
    return 0 if total_fails == 0 else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--verify", action="store_true",
                    help="verify manifest/round-trip/provenance/determinism")
    args = ap.parse_args()
    out = Path(args.out)
    if args.verify:
        return verify(out)
    entries = run_extract(out)
    print(f"extracted {len(entries)} files into {out}")
    print("run with --verify to check manifest, round-trip and determinism")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())