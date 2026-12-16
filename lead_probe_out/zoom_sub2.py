from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\baseline_check.png").convert("RGB")
crop = im.crop((55, 150, 150, 205))
crop = crop.resize((crop.width*4, crop.height*4), Image.NEAREST)
crop.save(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_sub2.png")
print("ok")
