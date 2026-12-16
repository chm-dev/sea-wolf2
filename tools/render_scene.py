#!/usr/bin/env python3
"""render_scene.py - independent reference render of a generated scene.

Parses the generated C tables (gd_*_map / gd_*_chr / gd_attr_hw / gd_*_pal)
straight from src/nes/*.c and renders the title or play scene with canonical
NES semantics (2bpp planes, 4-quadrant attributes, 16x16 attribute blocks),
using a standard NES palette.  Independent of Mesen and of tools/ppu_composite
so the two can be cross-checked against each other and against live captures.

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

NES = [
    0x7C7C7C, 0x0000FC, 0x0000BC, 0x4428BC, 0x940084, 0xA80020, 0xA81000, 0x881400,
    0x503000, 0x007800, 0x006800, 0x005800, 0x004058, 0x000000, 0x000000, 0x000000,
    0xBCBCBC, 0x0078F8, 0x0058F8, 0x6844FC, 0xD800CC, 0xE40058, 0xF83800, 0xE45C10,
    0xAC7C00, 0x00B800, 0x00A800, 0x00A844, 0x008888, 0x000000, 0x000000, 0x000000,
    0xF8F8F8, 0x3CBCFC, 0x6888FC, 0x9878F8, 0xF878F8, 0xF85898, 0xF87858, 0xFCA044,
    0xF8B800, 0xB8F818, 0x58D854, 0x58F898, 0x00E8D8, 0x787878, 0x000000, 0x000000,
    0xF8F8F8, 0xA4E4FC, 0xB8B8F8, 0xD8B8F8, 0xF8B8F8, 0xF8A4C0, 0xF0D0B0, 0xFCE0A8,
    0xF8D878, 0xD8F878, 0xB8F8B8, 0xB8F8D8, 0x00FCFC, 0xF8D8F8, 0x000000, 0x000000,
]

def main():
    which = sys.argv[1] if len(sys.argv) > 1 else 'title'
    out = sys.argv[2] if len(sys.argv) > 2 else f'build/diag/ref_{which}.png'
    txt = open(SRC[which], encoding='utf-8', errors='replace').read()
    map_ = parse_array(txt, f'gd_{which}_map')
    chr_ = parse_array(txt, f'gd_{which}_chr')
    pal = parse_array(txt, f'gd_{which}_pal')
    attr_txt = open('src/nes/gfx_attr_hw.c', encoding='utf-8', errors='replace').read()
    attr = parse_array(attr_txt, 'gd_attr_hw')
    print(f'{which}: map={len(map_)} chr={len(chr_)} pal={len(pal)} attr={len(attr)}')

    # palette RAM image: $3F00 = backdrop(assume 0x0F black? title files often ship
    # $3F00 separately; use 0x02 black-ish like the captured boot value), $3F01-03
    # pal0, $3F04.. palettes 1-4 from the 16-byte table.
    pram = [0x02, 0x00, 0x00, 0x00] + pal[:16] + [0x02] * 8 + pal[0:4] + [0x00] * 8 + [0x02, 0x00, 0x00, 0x00]
    # pram index: 0..3 = $3F00-03; 4..19 = $3F04-13 (palettes 1-4); 20..27 = $3F14-1B
    # (sprite pal0 + mirror); rest mirrors.
    W, H = 256, 240
    px = bytearray(W * H * 3)
    for y in range(H):
        ty, row = y >> 3, (y >> 3) * 32
        for x in range(W):
            tile = map_[row + (x >> 3)] if row + (x >> 3) < len(map_) else 0
            abase = (y >> 5) * 8 + (x >> 5)   # 16x16 px blocks: 8 cols per attr row
            q = ((y >> 3) & 1) * 2 + ((x >> 3) & 1)
            a = attr[abase] if abase < len(attr) else 0
            p = (a >> (q * 2)) & 3
            lo = chr_[tile * 16 + (y & 7)]
            hi = chr_[tile * 16 + 8 + (y & 7)]
            b = 7 - (x & 7)
            ci = ((lo >> b) & 1) | (((hi >> b) & 1) << 1)
            entry = pram[p * 4 + ci] if p * 4 + ci < len(pram) else 0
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