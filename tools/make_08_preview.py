#!/usr/bin/env python3
"""Build 0.8x horizontal previews from Atari screenshots (Stage 0, gate G1).

The captured Atari frame is 336x224 (8-pixel side borders, active 320x216).
The display list's 216 lines start 8 lines above the captured top: the missing
8 lines are the tail of the three blank border rows (verified with the live
display list and screenshot band boundaries).  Active screen:
  rows 0..215 = solid top-border colour repeated 8 rows + screenshot rows 0..207
  columns 8..327
The 0.8x mapping uses the nearest source pixel for each output pixel:
  x_atari = floor((x_nes + 0.5) * 5 / 4), y unchanged.

Outputs for every shots/stage0/atari_<name>.png:
  preview_<name>_atari_320x216.png   active crop
  preview_<name>_08x_256x216.png     nearest-neighbour 0.8x
  preview_<name>_nes_256x240.png     0.8x placed at NES y=8 (16 bottom border)
  preview_<name>_compare.png         side-by-side for the G1 judgement
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
SHOTS = ROOT / "shots" / "stage0"


def active_crop(im: Image.Image) -> Image.Image:
    assert im.size == (336, 224), im.size
    px = im.load()
    top_color = px[8, 0]
    out = Image.new("RGB", (320, 216))
    for y in range(8):
        for x in range(320):
            out.putpixel((x, y), top_color)
    out.paste(im.crop((8, 0, 328, 208)), (0, 8))
    return out


def scale_08(im: Image.Image) -> Image.Image:
    src = im.load()
    out = Image.new("RGB", (256, 216))
    for y in range(216):
        for x in range(256):
            sx = min(319, ((2 * x + 1) * 5) // 8)
            out.putpixel((x, y), src[sx, y])
    return out


def nes_canvas(im: Image.Image) -> Image.Image:
    out = Image.new("RGB", (256, 240), (0, 0, 0))
    out.paste(im, (0, 8))
    return out


def compare(atari: Image.Image, scaled: Image.Image, path: Path, name: str) -> None:
    pad = 8
    top = 20
    w = 320 + pad + 256 + pad * 2
    h = top + 216 + pad
    sheet = Image.new("RGB", (w, h), (32, 32, 32))
    sheet.paste(atari, (pad, top))
    sheet.paste(scaled, (pad + 320 + pad, top))
    d = ImageDraw.Draw(sheet)
    d.text((pad, 4), f"{name}: Atari 320x216", fill=(255, 255, 255))
    d.text((pad + 320 + pad, 4), "0.8x -> NES 256x216", fill=(255, 255, 255))
    sheet.save(path)


def main() -> int:
    for src in sorted(SHOTS.glob("atari_*.png")):
        name = src.stem[len("atari_"):]
        im = Image.open(src).convert("RGB")
        crop = active_crop(im)
        crop.save(SHOTS / f"preview_{name}_atari_320x216.png")
        scaled = scale_08(crop)
        scaled.save(SHOTS / f"preview_{name}_08x_256x216.png")
        nes_canvas(scaled).save(SHOTS / f"preview_{name}_nes_256x240.png")
        compare(crop, scaled, SHOTS / f"preview_{name}_compare.png", name)
        print("previewed", name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
