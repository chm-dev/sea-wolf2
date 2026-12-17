"""Lead offline NES background renderer from dumped PPU memory.

Inputs (from shots/remediation/<snap>/): nametable.bin (2 KB; $2000 view),
chr.bin (NesChrRam 8 KB full), palette.bin (32 bytes), optional oam.bin.
Renders the 256x240 background (sprites optional, 8x8) with the standard
NES palette, independent of the emulator's screenshot path.
Usage: python tools/lead_offline_render.py <snapDir> <out.png>
"""
import sys, os, zlib, struct

# Measured Mesen default master palette (2026-12-16, mesen_get_palette).
NES_PAL = [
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
    snap, out = sys.argv[1], sys.argv[2]
    ntall = open(os.path.join(snap, 'nametable.bin'), 'rb').read()
    chr_ = open(os.path.join(snap, 'chr.bin'), 'rb').read()
    pal = open(os.path.join(snap, 'palette.bin'), 'rb').read()
    print('nt', len(ntall), 'chr', len(chr_), 'pal', len(pal))
    nt = ntall[0:960]
    attr = ntall[960:1024]
    W, H = 256, 240
    px = bytearray(W * H * 3)
    for y in range(H):
        ty = y >> 3
        for x in range(W):
            tx = x >> 3
            tile = nt[ty * 32 + tx]
            a = ty // 4
            ax = tx // 4
            ab = attr[a * 8 + ax]
            quad = ((ty >> 1) & 1) * 2 + ((tx >> 1) & 1)
            palbase = ((ab >> (quad * 2)) & 3) * 4
            # BG pattern table $1000 -> chr offset 0x1000
            p = 0x1000 + tile * 16
            lo = chr_[p + (y & 7)]
            hi = chr_[p + 8 + (y & 7)]
            bit = 7 - (x & 7)
            cix = (((lo >> bit) & 1) | (((hi >> bit) & 1) << 1))
            # True NES PPU rule: colour index 0 is the universal backdrop
            # ($3F00 = pal[0]), not the drawing palette's entry 0.
            ci = 0 if cix == 0 else palbase + cix
            c = NES_PAL[pal[ci] & 63]
            o = (y * W + x) * 3
            px[o], px[o + 1], px[o + 2] = (c >> 16) & 255, (c >> 8) & 255, c & 255
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    raw = b''.join(b'\x00' + bytes(px[y * W * 3:(y + 1) * W * 3]) for y in range(H))
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', W, H, 8, 2, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b'')
    open(out, 'wb').write(png)
    print('wrote', out, len(png))

if __name__ == '__main__':
    main()
