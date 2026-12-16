from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_title_v6.png").convert("RGB")
crop = im.crop((0, 190, 256, 224))
crop = crop.resize((crop.width*3, crop.height*3), Image.NEAREST)
crop.save(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_gate_title_v6.png")
print("ok")
