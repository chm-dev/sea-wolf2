from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\baseline_check.png").convert("RGB")
# sub region: visually around x 70-130, y 160-180; gold: x 170-230 y 178-195
for name, box in (("sub", (60, 158, 140, 190)), ("gold", (165, 175, 235, 200))):
    crop = im.crop(box)
    crop = crop.resize((crop.width*5, crop.height*5), Image.NEAREST)
    crop.save(rf"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_{name}_nes.png")
print("ok")
