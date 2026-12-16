from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_title_relayout4.png").convert("RGB")
crop = im.crop((0, 88, 256, 152))
crop = crop.resize((crop.width*3, crop.height*3), Image.NEAREST)
crop.save(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\zoom_relayout4.png")
print("ok")
