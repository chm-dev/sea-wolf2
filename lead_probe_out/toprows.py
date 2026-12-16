from PIL import Image
nes = Image.open(r"shots/remediation/gate_title_v9.png").convert("RGB")
for y in range(0, 48, 2):
    print(y, [nes.getpixel((x,y)) for x in (10, 60, 128, 200, 250)])
print("---- atari (active x; capture x+8)")
cap = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
for y in range(0, 48, 2):
    print(y, [cap.getpixel((x+8,y)) for x in (10, 60, 128, 200, 250)])
