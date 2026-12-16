from PIL import Image
for f in (r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\recon\atari_title_attract.png", r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\recon\atari_play_idle.png"):
    im = Image.open(f).convert("RGB")
    crop = im.crop((8+60, 150, 8+235, 205))
    crop = crop.resize((crop.width*3, crop.height*3), Image.NEAREST)
    crop.save(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_atari_boats_" + f.split("\\")[-1])
print("ok")
