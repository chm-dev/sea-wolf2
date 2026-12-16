from PIL import Image
im = Image.open(r"lead_probe_out/nes_title_new.png").convert("RGB")
im.crop((48,152,144,184)).resize((96*6,32*6), Image.NEAREST).save("lead_probe_out/nes_title_new_sub.png")
