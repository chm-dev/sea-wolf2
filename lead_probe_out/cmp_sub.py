from PIL import Image
for f in (r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\lead_probe_out\nes_title.png", r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\shots\remediation\gate_title_v2.png"):
    im = Image.open(f).convert("RGB")
    print("==", f.split("\\")[-1])
    # count dark (51,53,0) and gold (234,158,34) in rows y150-199
    from collections import Counter
    c = Counter()
    for y in range(150, 200):
        for x in range(256):
            p = im.getpixel((x,y))
            if p != (21,95,217): c[p]+=1
    print(c.most_common(5))
