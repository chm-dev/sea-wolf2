from PIL import Image
for name, src in [("title", r"shots/remediation/gate_title_v9.png"), ("play", r"shots/remediation/gate_play_v9.png")]:
    im = Image.open(src).convert("RGB")
    im.crop((40,150,144,192)).resize((104*6,42*6), Image.NEAREST).save(f"lead_probe_out/zoom_gate_{name}_v9.png")
