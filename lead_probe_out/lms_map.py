import sys, json
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
from analyse_display import load_scenario, reconstruct
import atari_dlkit as K
sc = load_scenario("title_attract")
print("row_table hscrol_idx rows:", [(r["row"], r.get("hscrol_idx")) for r in sc["row_table"] if r.get("hscrol_idx") is not None])
print("frame0 keys", {k: (v if not isinstance(v, list) else v) for k,v in sc["frames"][0].items()})
print("frame1 keys", {k: (v if not isinstance(v, list) else v) for k,v in sc["frames"][1].items()})
