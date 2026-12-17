from PIL import Image
from collections import Counter
im = Image.open(r'shots/recon/atari_title_attract.png').convert('RGB')
crop = im.crop((190, 170, 280, 205))
print('atari right sub colours:', Counter(crop.getdata()).most_common(10))
im2 = Image.open(r'shots/gates/title_anim/nes_title_final.png').convert('RGB')
crop2 = im2.crop((140, 170, 215, 205))
print('nes right sub colours:', Counter(crop2.getdata()).most_common(10))
crop3 = im.crop((60, 170, 150, 205))
print('atari left:', Counter(crop3.getdata()).most_common(8))
crop4 = im2.crop((40, 165, 115, 200))
print('nes left:', Counter(crop4.getdata()).most_common(8))
