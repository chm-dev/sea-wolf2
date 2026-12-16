import json
from pathlib import Path
for name in ["atari_raster_title.json", "atari_raster_play.json"]:
    d = json.loads(Path("tests/data/"+name).read_text())
    print(name, type(d), list(d.keys())[:10] if isinstance(d, dict) else len(d))
    if isinstance(d, dict):
        for k,v in d.items():
            if isinstance(v, list): print(" ", k, "list", len(v), "first", v[:3])
            elif isinstance(v, dict): print(" ", k, "dict", list(v.keys())[:10])
            else: print(" ", k, repr(v)[:100])
