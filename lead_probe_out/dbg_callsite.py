import sys
sys.path.insert(0, r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools")
import gen_nes_display as G
from analyse_display import reconstruct, load_scenario
trace = G.ROOT/"tests"/"data"/"atari_trace_title_attract.json"
d, regions = reconstruct(trace, 1)
sc = load_scenario("title_attract")
img = G.decode_atari(regions, sc["row_table"], next((f for f in sc["frames"] if f["f"]==1), None))
live = G.K.build_row_table(regions["disp"])
text_rows = {r for r in range(27) if live[(r+1)%27]["kind"]=="mode2"}
nes = G.resample(img, text_rows)
nes2 = G.layout_title_rows(nes, img)
# check what the generator writes: does it use nes2? emulate main call
import inspect
src = inspect.getsource(G.main)
print("layout call present:", "layout_title_rows" in src)
print("name cond:", [l.strip() for l in src.splitlines() if "layout_title_rows" in l])
