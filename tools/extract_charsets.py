#!/usr/bin/env python3
"""Stage 1: extract the two Seawolf II Atari character sets (static RE).

The game switches character bases mid-frame from DLI handlers that store
immediates into ANTIC CHBASE ($D409):

    $14C9 handler: LDA #$20 -> STA $D409   (docs/atari_disasm_0400.txt $14CC)
    $14EB handler: LDA #$20 -> STA $D409   ($14F3)
    $1505 handler: LDA #$38 -> STA $D409   ($1510)
    $1522 handler: LDA #$20 -> STA $D409   ($1525)

CHBASE $20 selects the mode-2 charset at $2000, CHBASE $38 the mode-4
charset at $3800.  Both are 1 KiB = 128 glyphs x 8 bytes in the boot RAM
image (assets/atari/extracted/mem_0400_3BFF.bin, base $0400):

    mode-2 charset: $2000-$23FF  (file offset $1C00, 1024 bytes)
    mode-4 charset: $3800-$3BFF  (file offset $3400, 1024 bytes)

Both were proven static: byte-identical across the XEX-loaded image, the
boot RAM capture and the play RAM capture (this script re-checks that when
the runtime dumps are present).  No code writes either range.

Outputs into --out (default assets/atari/extracted):
    charset_mode2.bin / charset_mode4.bin   raw 1024-byte charsets
    charset_mode2.png / charset_mode4.png   16x8 glyph atlas, 4x nearest
    charset_info.json                       bases, offsets, layout, evidence

Deterministic and re-runnable: no timestamps, fixed layout constants.
The verifier (tools/verify_stage1_charsets.py) re-runs this into a temp
dir and compares.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
IMAGE = ROOT / "assets" / "atari" / "extracted" / "mem_0400_3BFF.bin"
IMAGE_BASE = 0x0400
IMAGE_SIZE = 14336  # $0400..$3BFF

BOOT_RAM = ROOT / "assets" / "atari" / "runtime" / "boot" / "ram_0000_ffff.bin"
PLAY_RAM = ROOT / "assets" / "atari" / "runtime" / "boot" / "play_ram.bin"

GLYPH_COUNT = 128
PITCH = 8  # bytes per glyph (8x8 cell, one byte per scan line)

# Fixed atlas layout - the verifier checks these exact numbers.
ATLAS_COLS = 16
ATLAS_ROWS = 8
SCALE = 4
CELL = 8 * SCALE               # 32 px per glyph cell
LABEL_H = 16                   # label strip above each glyph row
ATLAS_W = ATLAS_COLS * CELL    # 512
ATLAS_H = ATLAS_ROWS * (LABEL_H + CELL)  # 384
BG = (0x30, 0x30, 0x30)        # cell background (visible, distinct from glyph)
FG = (0xFF, 0xFF, 0xFF)        # set bit (foreground)
LABEL_BG = (0x00, 0x00, 0x00)
LABEL_FG = (0xFF, 0xFF, 0x00)

CHARSETS = [
    {
        "name": "mode2",
        "bin": "charset_mode2.bin",
        "png": "charset_mode2.png",
        "base": 0x2000,
        "length": 1024,
        "antic_mode": 2,
        "chbase_value": 0x20,
        "cell_logical_px": "8x8",
        "note": ("40-col 2-colour text rows (ANTIC mode 2). DLI handlers "
                 "$14C9/$14EB/$1525 store $20 into CHBASE $D409."),
    },
    {
        "name": "mode4",
        "bin": "charset_mode4.bin",
        "png": "charset_mode4.png",
        "base": 0x3800,
        "length": 1024,
        "antic_mode": 4,
        "chbase_value": 0x38,
        "cell_logical_px": "4x8",
        "note": ("40-col 4-colour rows (ANTIC mode 4): each byte holds 4 "
                 "logical pixels (2 bits each), cell 4 logical x 8 high. "
                 "DLI handler $1505 stores $38 into CHBASE $D409."),
    },
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def glyph_bytes(cs: bytes, glyph: int) -> bytes:
    return cs[glyph * PITCH:(glyph + 1) * PITCH]


def glyph_pixels(cs: bytes, glyph: int) -> list[list[int]]:
    """8x8 grid of 0/1; bit 7 of each byte = leftmost pixel."""
    out = []
    for row in range(8):
        b = cs[glyph * PITCH + row]
        out.append([(b >> (7 - x)) & 1 for x in range(8)])
    return out


def render_atlas(cs: bytes, name: str) -> Image.Image:
    img = Image.new("RGB", (ATLAS_W, ATLAS_H), BG)
    draw = ImageDraw.Draw(img)
    for row in range(ATLAS_ROWS):
        y0 = row * (LABEL_H + CELL)
        draw.rectangle([0, y0, ATLAS_W - 1, y0 + LABEL_H - 1], fill=LABEL_BG)
        draw.text((4, y0 + 2), f"${row * ATLAS_COLS:02X}-${(row + 1) * ATLAS_COLS - 1:02X}",
                  fill=LABEL_FG)
        for col in range(ATLAS_COLS):
            g = row * ATLAS_COLS + col
            x0 = col * CELL
            y1 = y0 + LABEL_H
            draw.rectangle([x0, y1, x0 + CELL - 1, y1 + CELL - 1], fill=BG)
            for py in range(8):
                b = cs[g * PITCH + py]
                for px in range(8):
                    if (b >> (7 - px)) & 1:
                        draw.rectangle(
                            [x0 + px * SCALE, y1 + py * SCALE,
                             x0 + px * SCALE + SCALE - 1, y1 + py * SCALE + SCALE - 1],
                            fill=FG)
    return img


def static_check(cs: bytes, base: int) -> dict:
    """Compare the charset slice against the boot/play RAM captures."""
    res = {}
    for tag, path, ram_base in (("boot", BOOT_RAM, 0x0000), ("play", PLAY_RAM, 0x0000)):
        if path.exists():
            ram = path.read_bytes()
            off = base - ram_base
            same = ram[off:off + len(cs)] == cs
            res[tag] = {"file": str(path.relative_to(ROOT)), "identical": same,
                        "sha256": sha256(ram[off:off + len(cs)])}
        else:
            res[tag] = {"file": str(path.relative_to(ROOT)), "identical": None,
                        "sha256": None}
    return res


def extract(out_dir: Path) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    image = IMAGE.read_bytes()
    if len(image) != IMAGE_SIZE:
        raise SystemExit(f"image size {len(image)} != {IMAGE_SIZE}")

    info = {
        "task": "stage1_charsets",
        "source_image": {
            "file": str(IMAGE.relative_to(ROOT)),
            "base": f"${IMAGE_BASE:04X}",
            "size_bytes": IMAGE_SIZE,
            "sha256": sha256(image),
            "note": ("RAM image $0400-$3BFF: initial contents of the XEX "
                     "load segment ($6380-$9C00 relocated to RAM). File "
                     "offset = address - $0400."),
        },
        "charsets": {},
        "inverse_bit": {
            "rule": ("screen-code bit 7 ($80) is a flag, not a glyph index: "
                     "glyph = code & $7F, and bit 7 selects the inverse "
                     "(foreground/background swapped) rendering of that "
                     "glyph"),
            "binary_evidence": [
                "Both charsets are exactly 1 KiB = 128 glyphs x 8 B, so a "
                "screen code can only address 128 glyphs; bit 7 must be a "
                "flag [verified: $2400-$24FF page all zero, $3C00-$3FFF "
                "all zero in boot RAM, charsets end at $23FF/$3BFF]",
                "Boot-screen mode-4 rows at screen $26E6/$270E contain "
                "codes $C0-$CF (= $80 | $40-$4F): bit-7 codes are actually "
                "used on screen [verified observation]",
                "Boot-screen mode-2 text rows use codes < $80 only "
                "[verified observation]",
            ],
            "rendering_status": ("the colour-swap rendering itself is "
                                 "standard ANTIC hardware behaviour, not "
                                 "proven by this binary; exact per-row "
                                 "colour sources are a Stage 2 topic "
                                 "[hypothesis]"),
        },
        "runtime_notes": {
            "runtime_generated": False,
            "detail": [
                "Both charsets are byte-identical across the XEX image, "
                "the boot RAM capture and the play RAM capture: nothing "
                "rewrites them at runtime [verified, re-checked below]",
                "No code in the disassembly writes $2000-$23FF or "
                "$3800-$3BFF [verified: 3-way identity + no charset-range "
                "writes found]",
                "The EOR loop at $041D ($1D00,Y ^ $1E00,Y -> $1A10,Y) "
                "writes 128 bytes to $1A10 - not a charset region; that "
                "$0400-$041F block looks legacy (XEX entry is $0600) and "
                "its reachability is unconfirmed [hypothesis]",
                "ANTIC $D40A also receives $20/$38 from the same DLI "
                "handlers; its role is unresolved (unused on standard "
                "ANTIC) [hypothesis]",
            ],
        },
        "atlas": {
            "files": {c["name"]: c["png"] for c in CHARSETS},
            "width": ATLAS_W,
            "height": ATLAS_H,
            "cols": ATLAS_COLS,
            "rows": ATLAS_ROWS,
            "scale": SCALE,
            "cell_px": CELL,
            "label_band_px": LABEL_H,
            "order": "glyph g at row=g//16, col=g%16; label band above each row",
            "pixel_rule": ("glyph byte bit 7 = leftmost pixel; set bit -> "
                           f"FG {FG}, clear bit -> BG {BG}; label text "
                           f"{LABEL_FG} on {LABEL_BG}"),
        },
    }

    for c in CHARSETS:
        off = c["base"] - IMAGE_BASE
        cs = image[off:off + c["length"]]
        assert len(cs) == c["length"], f"{c['name']}: short slice"
        assert off + c["length"] <= len(image), f"{c['name']}: past EOF"

        (out_dir / c["bin"]).write_bytes(cs)
        render_atlas(cs, c["name"]).save(out_dir / c["png"])

        nonzero = [g for g in range(GLYPH_COUNT) if any(glyph_bytes(cs, g))]
        info["charsets"][c["name"]] = {
            "name": c["name"],
            "antic_mode": c["antic_mode"],
            "base_address": f"${c['base']:04X}",
            "base_decimal": c["base"],
            "file_offset": f"$0x{off:04X}",
            "length_bytes": c["length"],
            "glyph_count": GLYPH_COUNT,
            "glyph_pitch_bytes": PITCH,
            "cell_physical_px": "8x8",
            "cell_logical_px": c["cell_logical_px"],
            "chbase_register_value": f"${c['chbase_value']:02X}",
            "evidence": c["note"],
            "sha256": sha256(cs),
            "nonzero_byte_count": sum(1 for b in cs if b),
            "nonzero_glyph_indices": nonzero,
            "blank_glyph_indices": [g for g in range(GLYPH_COUNT) if g not in set(nonzero)],
            "static_check": static_check(cs, c["base"]),
        }

    (out_dir / "charset_info.json").write_text(json.dumps(info, indent=2) + "\n")
    return info


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "assets" / "atari" / "extracted"),
                    help="output directory (default: assets/atari/extracted)")
    args = ap.parse_args()
    info = extract(Path(args.out))
    for name, cs in info["charsets"].items():
        chk = " ".join(f"{t}={'OK' if r['identical'] else r['identical']}"
                       for t, r in cs["static_check"].items())
        print(f"{name}: base {cs['base_address']} off {cs['file_offset']} "
              f"{cs['length_bytes']}B glyphs={cs['glyph_count']} "
              f"nonzero={len(cs['nonzero_glyph_indices'])} sha={cs['sha256'][:12]} [{chk}]")
    print(f"wrote charset_mode2.bin/.png, charset_mode4.bin/.png, charset_info.json -> {args.out}")


if __name__ == "__main__":
    main()