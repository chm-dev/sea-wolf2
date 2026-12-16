import json
from pathlib import Path
for n in ("title","play"):
    p = Path(f"build/stage3/{n}_report.json")
    if p.exists():
        r = json.loads(p.read_text())
        print(n, {k:r.get(k) for k in ("scenario","frame","engine_masked","backdrop","tile_conflicts","unique_tiles","gt_base","snapped_tiles","palette_fallbacks")})
print(Path("src/nes/gfx_display_title.h").read_text())
print(Path("src/nes/gfx_display_play.h").read_text())
