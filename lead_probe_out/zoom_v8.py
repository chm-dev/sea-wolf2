from PIL import Image
for f in ("gate_title_v8.png","gate_play_v8.png"):
    im = Image.open(rf"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\{f}").convert("RGB")
    crop = im.crop((0, 190, 256, 224))
    crop = crop.resize((crop.width*3, crop.height*3), Image.NEAREST)
    crop.save(rf"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_{f}")
print("ok")
