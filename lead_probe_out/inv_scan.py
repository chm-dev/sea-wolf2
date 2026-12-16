import sys
from pathlib import Path
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct, load_scenario
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
for scen, fr in [("title_attract",1),("play_idle",0)]:
    d, regions = reconstruct(ROOT/"tests"/"data"/f"atari_trace_{scen}.json", fr)
    sc = load_scenario(scen); fs = next((f for f in sc["frames"] if f["f"]==fr), None)
    live = K.build_row_table(regions["disp"]); seq = K.row_lms_sequence(live)
    lms = list(seq)
    if fs:
        hi = [r for r in range(27) if sc["row_table"][r].get("hscrol_idx") is not None]
        for i,r in enumerate(hi): lms[r] = fs["x"][i]
    print("==", scen)
    for vr in range(27):
        src=(vr+1)%27; l=lms[src]; lr=live[src]
        if lr["kind"] != "mode4": continue
        buf = regions["disp"] if 0x500 <= l < 0x600 else regions["scr"]
        off = (l-0x500) if 0x500 <= l < 0x600 else (l-0x2500)
        codes = [b for b in buf[off:off+40]]
        inv = [i for i,b in enumerate(codes) if b & 0x80]
        if inv:
            print(f"vis {vr} src {src} lms ${l:04X} inv cols {inv} shape {codes[:20]}")
