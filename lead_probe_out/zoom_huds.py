from PIL import Image
for f in ("title_9116.png",):
    im = Image.open(rf"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\{f}").convert("RGB")
    crop = im.crop((0, 176, 256, 224))
    crop = crop.resize((crop.width*3, crop.height*3), Image.NEAREST)
    crop.save(rf"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_hud_{f}")
im2 = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_play_v2.png").convert("RGB")
c2 = im2.crop((0, 176, 256, 224)).resize((768, 192), Image.NEAREST)
c2.save(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_hud_playv2.png")
print("ok")
