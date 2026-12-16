import json
from pathlib import Path
for n in ("title","play"):
    r = json.loads(Path(f"build/stage3/{n}_report.json").read_text())
    print(n, {k:r.get(k) for k in ("engine_masked","backdrop","palettes","tile_conflicts","unique_tiles","gt_base","snapped_tiles","palette_fallbacks","conflict_at")})
