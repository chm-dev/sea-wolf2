from PIL import Image
im = Image.open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\title_9116.png").convert("RGB")
# look at x 240..256 for rows 200..216
for y in range(196, 224, 4):
    row = []
    for x in range(236, 256, 4):
        row.append("%02X%02X%02X" % im.getpixel((x,y)))
    print(y, " ".join(row))
