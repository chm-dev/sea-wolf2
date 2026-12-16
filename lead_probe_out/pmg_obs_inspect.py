import json
from pathlib import Path
d = json.loads(Path("assets/atari/extracted/pmg/pmg_live_observations.json").read_text())
print(type(d), list(d.keys()) if isinstance(d, dict) else len(d))
def walk(o, depth=0, maxd=3):
    if isinstance(o, dict):
        for k,v in list(o.items())[:12]:
            if isinstance(v,(dict,list)) and depth<maxd:
                print("  "*depth, k, type(v).__name__, len(v))
                walk(v, depth+1, maxd)
            else:
                s = repr(v)
                print("  "*depth, k, s[:120])
    elif isinstance(o, list):
        for i,v in enumerate(o[:5]):
            if isinstance(v,(dict,list)) and depth<maxd:
                print("  "*depth, i, type(v).__name__, len(v)); walk(v, depth+1, maxd)
            else:
                print("  "*depth, i, repr(v)[:120])
walk(d)
