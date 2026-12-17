#!/usr/bin/env python3
"""render_scene.py - independent reference render of a generated scene.

Parses the generated C tables (gd_*_map / gd_*_chr / gd_*_attr / gd_*_pal)
straight from src/nes/*.c and renders the title or play scene with true NES
PPU semantics (2bpp planes, 4-quadrant attributes, 16x16 attribute blocks,
and the universal-backdrop rule: a cell's colour index 0 ALWAYS shows palette
RAM entry 0 = $3F00, never the drawing palette's own entry 0), using the
measured Mesen default master palette (read back with mesen_get_palette
2026-12-16; same table tools/gen_nes_display.py and tests/nes_title_pixels.mjs
carry).  Independent of Mesen and of tools/ppu_composite so the two can be
cross-checked against each other and against live captures.

usage: python tools/render_scene.py title OUT.png   (or: play)
"""
import re, sys, zlib, struct

SRC = {
    'title': 'src/nes/gfx_display_title.c',
    'play': 'src/nes/gfx_display_play.c',
}

def parse_array(text, name):
    m = re.search(re.escape(name) + r'\s*\[[^\]]*\]\s*=\s*\{(.*?)\}', text, re.S)
    if not m:
        raise SystemExit(f'array {name} not found')
    body = re.sub(r'/\*.*?\*/', '', m.group(1), flags=re.S)  # comments carry digits
    return [int(v, 0) for v in re.findall(r'0x[0-9A-Fa-f]+|\d+', body)]

# Measured Mesen default master palette (2026-12-16, index = $3F-digit low 6 bits).
# Not the older "common 64-entry NES palette" this file used to carry.
NES = [
    0x666666, 0x002A88, 0x1412A7, 0x3B00A4, 0x5C007E, 0x6E0040, 0x6C0600, 0x561D00,
    0x333500, 0x0B4800, 0x005200, 0x004F08, 0x00404D, 0x000000, 0x000000, 0x000000,
    0xADADAD, 0x155FD9, 0x4240FF, 0x7527FE, 0xA01ACC, 0xB71E7B, 0xB53120, 0x994E00,
    0x6B6D00, 0x388700, 0x0C9300, 0x008F32, 0x007C8D, 0x000000, 0x000000, 0x000000,
    0xFFFEFF, 0x64B0FF, 0x9290FF, 0xC676FF, 0xF36AFF, 0xFE6ECC, 0xFE8170, 0xEA9E22,
    0xBCBE00, 0x88D800, 0x5CE430, 0x45E082, 0x48CDDE, 0x4F4F4F, 0x000000, 0x000000,
    0xFFFEFF, 0xC0DFFF, 0xD3D2FF, 0xE8C8FF, 0xFBC2FF, 0xFEC4EA, 0xFECCC5, 0xF7D8A5,
    0xE4E594, 0xCFEF96, 0xBDF4AB, 0xB3F3CC, 0xB5EBF2, 0xB8B8B8, 0x000000, 0x000000,
]

def main():
    which = sys.argv[1] if len(sys.argv) > 1 else 'title'
    out = sys.argv[2] if len(sys.argv) > 2 else f'build/diag/ref_{which}.png'
    txt = open(SRC[which], encoding='utf-8', errors='replace').read()
    map_ = parse_array(txt, f'gd_{which}_map')
    chr_ = parse_array(txt, f'gd_{which}_chr')
    pal = parse_array(txt, f'gd_{which}_pal')
    attr = parse_array(txt, f'gd_{which}_attr')
    print(f'{which}: map={len(map_)} chr={len(chr_)} pal={len(pal)} attr={len(attr)}')

    # palette RAM image: the scene uploads its 16-byte table to $3F00-$3F0F,
    # i.e. slot 0 (backdrop at $3F00) through slot 3.
    pram = pal[:16] + [0] * 16
    W, H = 256, 240
    px = bytearray(W * H * 3)
    for y in range(H):
        ty, row = y >> 3, (y >> 3) * 32
        for x in range(W):
            tile = map_[row + (x >> 3)] if row + (x >> 3) < len(map_) else 0
            # 8x8 grid of 32x32-px attribute blocks; four 2-bit fields per
            # byte for its 16x16 quadrants (nesdev "PPU attribute tables")
            abase = (y >> 5) * 8 + (x >> 5)
            q = ((y >> 4) & 1) * 2 + ((x >> 4) & 1)
            a = attr[abase] if abase < len(attr) else 0
            p = (a >> (q * 2)) & 3
            lo = chr_[tile * 16 + (y & 7)]
            hi = chr_[tile * 16 + 8 + (y & 7)]
            b = 7 - (x & 7)
            ci = ((lo >> b) & 1) | (((hi >> b) & 1) << 1)
            # True NES PPU rule: colour index 0 is the universal backdrop
            # ($3F00 = pram[0]) regardless of the drawing palette's entry 0.
            idx = 0 if ci == 0 else p * 4 + ci
            entry = pram[idx] if idx < len(pram) else 0
            c = NES[entry & 63]
            o = (y * W + x) * 3
            px[o] = (c >> 16) & 255; px[o + 1] = (c >> 8) & 255; px[o + 2] = c & 255

    def chunk(typ, data):
        c = struct.pack('>I', len(data)) + typ + data
        return c + struct.pack('>I', zlib.crc32(typ + data) & 0xFFFFFFFF)
    ihdr = struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)
    raw = b''.join(b'\x00' + bytes(px[y * W * 3:(y + 1) * W * 3]) for y in range(H))
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr)
           + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
    open(out, 'wb').write(png)
    print('wrote', out, len(png), 'bytes')

if __name__ == '__main__':
    main()
