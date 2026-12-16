from PIL import Image
from collections import Counter
for name in [r"lead_probe_out/decode_title.png", r"lead_probe_out/golden_title_attract_f1.png", r"lead_probe_out/probe_title_render.png"]:
    try:
        im = Image.open(name).convert("RGB")
    except Exception as e:
        print(name, e); continue
    print(name, im.size, Counter(im.getdata()).most_common(10))
    # sub crop: decode is 320x216; sub at visible x 56..120, y 160..176 (capture crop offset 8?)
    print("  crop 64..128 / 8..24:", Counter(im.crop((56,8,128,24)).getdata()).most_common(6))
