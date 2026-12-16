from PIL import Image
for name in ("gate_title_32col.png","gate_play_32col.png"):
    im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation" + "\\" + name).convert("RGB")
    crop = im.crop((0, 184, 256, 240))
    crop = crop.resize((crop.width*3, crop.height*3), Image.NEAREST)
    crop.save(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_hud_" + name.replace(".png","") + ".png")
print("ok")
