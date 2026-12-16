import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
CS4 = K.CHARSET_MODE4
CI = ".XoO"  # 0..3
def art(code, cs):
    inv = code & 0x80; g = code & 0x7F
    out=[]
    for ly in range(8):
        gb = cs[g*8+ly]
        row=""
        for lp in range(4):
            ci = (gb >> (6-2*lp)) & 3
            if inv: ci = 3-ci
            row += CI[ci]
        out.append(row)
    return out
for code in (0xB8,0xB9,0xBA,0xBB,0xBC,0xBD,0xBE,0xBF,0xC0):
    print(f"code {code:02X}")
    for l in art(code, CS4): print("  ", l)
