from PIL import Image
dec = Image.open(r"lead_probe_out/decode_title.png").convert("RGB")
dec.crop((56,150,140,182)).resize((84*8,32*8), Image.NEAREST).save("lead_probe_out/dec_big.png")
