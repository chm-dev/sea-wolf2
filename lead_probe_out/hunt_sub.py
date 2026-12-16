from PIL import Image
im = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
# print sub area x 56..136, y 150..196 (capture coords)
for y in range(150, 196, 2):
    s = ""
    for x in range(56, 140, 2):
        p = im.getpixel((x,y))
        s += "#" if p == (0,0,0) else ("g" if p == (62,60,63) else ("b" if p == (101,61,0) else ("o" if p == (42,136,224) else "?")))
    print(f"{y:3d} {s}")
im.crop((48,144,144,200)).resize((480,280), Image.NEAREST).save("lead_probe_out/hunt_sub_atari.png")
