from PIL import Image
for name in [r"lead_probe_out/nes_title_new.png", r"shots/remediation/gate_title_v9.png", r"shots/remediation/gate_title_v8.png", r"shots/remediation/gate_title_v7.png"]:
    im = Image.open(name).convert("RGB")
    print("==", name)
    for y in range(0, 44, 4):
        print(" ", y, [im.getpixel((x,y)) for x in (10, 128, 240)])
