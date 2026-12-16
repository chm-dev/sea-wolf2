from PIL import Image
cap = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
sym = {(0,0,0):"K", (42,136,224):".", (210,163,58):"G", (101,61,0):"B", (62,60,63):"g", (0,14,77):"#", (0,0,0):"K"}
def dump(x0,y0,label):
    print("==", label)
    for y in range(y0, y0+20):
        s = "".join(sym.get(cap.getpixel((x+8,y)), "?") for x in range(x0, x0+64))
        print(f"{y:3d} {s}")
dump(56, 158, "sub (active x 56..119)")
dump(184, 174, "gold boat (active x 184..247)")
