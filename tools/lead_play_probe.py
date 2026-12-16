#!/usr/bin/env python3
"""Lead: reproduce the play_idle reference state (START + settle) and dump the
RAM the display decoder needs, plus the raw screen.

usage: python tools/lead_play_probe.py <outdir> [--frames N]
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from atari_profile_stage0 import (  # noqa: E402
    AltirraBridge, boot, find_token, press_consol, run,
)


def main() -> int:
    outdir = Path(sys.argv[1])
    outdir.mkdir(parents=True, exist_ok=True)
    frames = 5
    if "--frames" in sys.argv:
        frames = int(sys.argv[sys.argv.index("--frames") + 1])
    with AltirraBridge.from_token_file(find_token()) as a:
        boot(a)
        (outdir / "ram_title.bin").write_bytes(a.memdump(0, 0x10000))
        (outdir / "screen_title.png").write_bytes(a.screenshot())
        press_consol(a, "start")
        run(a, frames)
        ram = a.memdump(0, 0x10000)
        (outdir / "ram_play.bin").write_bytes(ram)
        (outdir / "screen_play.png").write_bytes(a.screenshot())
        (outdir / "rawscreen_play.bin").write_bytes(bytes(a.rawscreen()))
        print("dumped title + play (START + %d frames)" % frames)
        a.consol()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
