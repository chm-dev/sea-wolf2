#!/usr/bin/env python3
"""pngstats.py - dependency-free PNG colour statistics (8-bit RGB/RGBA).

Usage: python tools/pngstats.py FILE [FILE...]
Prints size, distinct-colour count, top-10 colours by pixel count and the
mean colour of four quadrants. Decodes IDAT via zlib and reverses the five
PNG scanline filters.
"""
import sys, zlib, struct

def read_png(path):
    d = open(path, 'rb').read()
    assert d[:8] == b'\x89PNG\r\n\x1a\n', 'not a png'
    pos = 8
    idat = b''
    w = h = bitdepth = colortype = None
    while pos < len(d):
        ln = struct.unpack('>I', d[pos:pos+4])[0]
        typ = d[pos+4:pos+8]
        data = d[pos+8:pos+8+ln]
        if typ == b'IHDR':
            w, h, bitdepth, colortype = struct.unpack('>IIBB', data[:10])
        elif typ == b'IDAT':
            idat += data
        elif typ == b'IEND':
            break
        pos += 12 + ln
    assert bitdepth == 8, f'bitdepth {bitdepth}'
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[colortype]
    raw = zlib.decompress(idat)
    stride = w * ch
    out = bytearray(h * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]; p += 1
        line = bytearray(raw[p:p+stride]); p += stride
        if f == 1:
            for i in range(ch, stride): line[i] = (line[i] + line[i-ch]) & 255
        elif f == 2:
            for i in range(stride): line[i] = (line[i] + prev[i]) & 255
        elif f == 3:
            for i in range(stride):
                a = line[i-ch] if i >= ch else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a = line[i-ch] if i >= ch else 0
                b = prev[i]
                c = prev[i-ch] if i >= ch else 0
                pa = abs(b - c); pb = abs(a - c); pc = abs(a + b - 2*c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        out[y*stride:(y+1)*stride] = line
        prev = line
    return w, h, ch, out

def main():
    for path in sys.argv[1:]:
        w, h, ch, px = read_png(path)
        from collections import Counter
        cnt = Counter()
        quad = [[0, 0, 0, 0] for _ in range(4)]
        n = 0
        for y in range(h):
            ry = 0 if y < h // 2 else 1
            row = y * w * ch
            for x in range(w):
                rx = 0 if x < w // 2 else 1
                if ch >= 3:
                    c = (px[row+x*ch], px[row+x*ch+1], px[row+x*ch+2])
                else:
                    v = px[row+x*ch]
                    c = (v, v, v)
                cnt[c] += 1
                q = quad[ry*2+rx]
                q[0] += c[0]; q[1] += c[1]; q[2] += c[2]; q[3] += 1
                n += 1
        print(f'{path}: {w}x{h} ch={ch} distinct={len(cnt)}')
        for c, k in cnt.most_common(10):
            print(f'   #{c[0]:02X}{c[1]:02X}{c[2]:02X} x{k} ({100.0*k/n:.1f}%)')
        names = ['TL', 'TR', 'BL', 'BR']
        for i, q in enumerate(quad):
            m = [q[0]//q[3], q[1]//q[3], q[2]//q[3]]
            print(f'   quadrant {names[i]} mean #{m[0]:02X}{m[1]:02X}{m[2]:02X}')

if __name__ == '__main__':
    main()