from pathlib import Path
m = Path("assets/atari/extracted/mem_0400_3BFF.bin").read_bytes()
base = 0x0400
def dump(a,n):
    b = m[a-base:a-base+n]
    print(hex(a), " ".join(f"{x:02X}" for x in b))
for a,n in [(0x1F61,0x20),(0x15AC,0x10),(0x15B8,0x20),(0x1F42,0x40)]:
    dump(a,n)
