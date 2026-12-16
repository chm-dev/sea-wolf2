from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\screen_title.png").convert("RGB")
crop = im.crop((8, 88, 328, 152))  # rows 11..18 (8..15*8)
crop = crop.resize((crop.width*3, crop.height*3), Image.NEAREST)
crop.save(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\title_text_zoom.png")
print(crop.size)
