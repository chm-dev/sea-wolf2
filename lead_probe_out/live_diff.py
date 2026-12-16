from PIL import Image, ImageChops
from collections import Counter
a = Image.open(r"lead_probe_out/live_pmg_on.png").convert("RGB")
b = Image.open(r"lead_probe_out/live_pmg_off.png").convert("RGB")
diff = ImageChops.difference(a,b)
print("diff bbox", diff.getbbox())
c = Counter(diff.crop((0,0,336,224)).getdata())
print(c.most_common(6))
# sub area compare
for y in (160,165,170,174,181,185):
    print(y, "on", [a.getpixel((x,y)) for x in (80,90,100,110)], "off", [b.getpixel((x,y)) for x in (80,90,100,110)])
