from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\recon\atari_title_attract.png").convert("RGB")
crop = im.crop((8, 152, 328, 216))
crop = crop.resize((crop.width*3, crop.height*3), Image.NEAREST)
crop.save(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\title_hud_zoom.png")
print(crop.size)
