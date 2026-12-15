#!/usr/bin/env python3
"""Capture deterministic title/play/bonus Atari screenshots for Stage 0 previews."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atari_profile_stage0 import (  # noqa: E402
    ROOT, SHOTS, AltirraBridge, boot, find_token, press_consol, run,
)

JSON_DIR = ROOT / "tests" / "data"


def save(a, name: str) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    (SHOTS / f"atari_{name}.png").write_bytes(a.screenshot())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--token")
    args = ap.parse_args()
    with AltirraBridge.from_token_file(args.token or find_token()) as a:
        boot(a)
        save(a, "title")
        press_consol(a, "start")
        run(a, 20)
        best = None
        for f in range(601):
            d = "left" if (f // 120) % 2 == 0 else "right"
            a.joy(0, d, fire=(f % 18) < 2)
            run(a, 1)
            m = a.memdump(0x3000, 0xB3)
            targets = sum(1 for x in m[0x45:0x48] if x)
            shots = sum(1 for x in m[0x23:0x2B] if x)
            if targets == 3 and shots >= 2:
                best = f
                save(a, "play")
                print("play screenshot frame", f, "targets", targets, "shots", shots)
                break
        if best is None:
            save(a, "play")
            print("play screenshot: no dense frame found; saved frame 600")
        # Bonus message (score/timer forced only to reach the real branch).
        a.joy(0, "centre", fire=False)
        p = a.memdump(0x04C7, 1)[0]
        a.poke(0x04C0 + p, 0)
        a.poke(0x04C2 + p, 0x99)
        a.poke(0x3087, 1)
        a.poke(0x3088, 0x3B)
        run(a, 100)
        save(a, "bonus")
        a.joy(0, "centre", fire=False)
        a.consol()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
