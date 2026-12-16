from PIL import Image
cap = Image.open(r"shots/recon/atari_title_attract.png").convert("RGB")
cap.crop((8+56,150,8+140,182)).resize((84*8,32*8), Image.NEAREST).save("lead_probe_out/sub_big.png")
