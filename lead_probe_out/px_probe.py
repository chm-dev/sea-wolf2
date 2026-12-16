from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_play_v2.png").convert("RGB")
print("play bucket (teal) sample:", im.getpixel((60, 200)), im.getpixel((150, 205)))
print("play sea sample:", im.getpixel((10, 200)), im.getpixel((250, 210)))
im2 = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\title_9116.png").convert("RGB")
print("title hud dark:", im2.getpixel((30, 205)), im2.getpixel((60, 214)))
