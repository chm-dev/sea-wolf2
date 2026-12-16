"""Lead offline NES background renderer from dumped PPU memory.

Inputs (from shots/remediation/<snap>/): nametable.bin (2 KB; $2000 view),
chr.bin (NesChrRam 8 KB full), palette.bin (32 bytes), optional oam.bin.
Renders the 256x240 background (sprites optional, 8x8) with the standard
NES palette, independent of the emulator's screenshot path.
Usage: python tools/lead_offline_render.py <snapDir> <out.png>
"""
import sys, os, zlib, struct

NES_PAL = [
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
            ci = palbase + (((lo >> bit) & 1) | (((hi >> bit) & 1) << 1))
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
