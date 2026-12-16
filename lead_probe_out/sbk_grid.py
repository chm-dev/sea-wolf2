import sys
from pathlib import Path
from PIL import Image
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
ref = Image.open(ROOT/"shots"/"recon"/"atari_title_attract.png").convert("RGB").crop((8,0,328,216))

def code(rgb):
    if rgb==(0,0,0): return '.'    # black
    if rgb==(62,60,63): return 'g' # grey #3E3C3F
    if rgb==(101,61,0): return 'r' # brown #653D00
    if rgb==(42,136,224): return '-' # sea
    if rgb==(210,163,58): return 'D' # gold
    if rgb==(255,234,143): return 'y'
    return '?'

print("CAPTURE rows 19-23 (y152-191), x 56-168")
print("    " + ''.join(str((56+i)//10%10) for i in range(112)))
print("    " + ''.join(str((56+i)%10) for i in range(112)))
for y in range(152, 192):
    row = ''.join(code(ref.getpixel((x,y))) for x in range(56,168))
    print(f"{y:3d} {row}")