import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import atari_dlkit as K
from analyse_display import reconstruct, row_buffer, load_scenario
from pathlib import Path
ROOT = Path(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2")
for scen, frame, rows in (("play_idle", 1, (23,24,25,26)), ("title_attract", 1, (11,12,13,14,15,16,17,18))):
    trace = ROOT/"tests"/"data"/f"atari_trace_{scen}.json"
    d, regions = reconstruct(trace, frame)
    live = K.build_row_table(regions["disp"])
    seq = K.row_lms_sequence(live)
    print("==", scen, "f", frame)
    for r in rows:
        src = (r+1)%27
        kind, lms = live[src]["kind"], seq[src]
        buf, off = row_buffer(regions, lms) if lms is not None else (None,0)
        codes = list(buf[off:off+40]) if buf is not None else None
        txt = ""
        if codes:
            txt = "".join(chr((c & 0x7f) + 0x20) if 0x20 <= (c & 0x7f) + 0x20 < 0x7f else "." for c in codes)
            inv = "".join("^" if c & 0x80 else " " for c in codes)
        print(f" row {r:2d} <- dl {src:2d} {kind:5s} lms={('$%04X' % lms) if lms else '-'}")
        if codes:
            print("   codes:", " ".join(f"{c:02X}" for c in codes))
            print("   text :", txt)
            print("   inv  :", inv)
        else:
            print("   (no buffer)")
