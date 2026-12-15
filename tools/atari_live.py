#!/usr/bin/env python3
"""Reusable AltirraBridge helpers for Seawolf II Atari verification.

Requires a running AltirraBridgeServer (see info/ALTIRRA_BRIDGE_NOTES.md):

    $bridge = 'F:\\Emu\\Atari800\\Altirra\\AlitrraBridge\\AltirraBridgeServer.exe'
    Start-Process $bridge -ArgumentList '--bridge=tcp:127.0.0.1:6502' ...

Typical use:

    import atari_live as al
    a = al.connect()
    al.boot(a)                 # ntsc + fresh + boot XEX + 320 frames
    al.press_consol(a, 'start')
    ...
    a.quit()
"""
from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

SDK_DIR = r"F:\Emu\Atari800\Altirra\AlitrraBridge\sdk\python"
WORKSPACE = Path(__file__).resolve().parent.parent
XEX_PATH = WORKSPACE / "xex" / "Seawolf II.xex"
MEM_IMAGE = WORKSPACE / "assets" / "atari" / "extracted" / "mem_0400_3BFF.bin"


def _import_bridge():
    if SDK_DIR not in sys.path:
        sys.path.insert(0, SDK_DIR)
    from altirra_bridge import AltirraBridge  # noqa: PLC0415
    return AltirraBridge


def find_token(explicit: str | None = None) -> str:
    """Return the newest altirra-bridge-*.token path in %TEMP% (or *explicit*)."""
    if explicit:
        return explicit
    temp = os.environ.get("TEMP", ".")
    cands = glob.glob(os.path.join(temp, "altirra-bridge-*.token"))
    cands += glob.glob(os.path.join(temp, "*", "altirra-bridge-*.token"))
    if not cands:
        raise FileNotFoundError(
            "no altirra-bridge-*.token in %TEMP%; start AltirraBridgeServer first")
    return max(cands, key=os.path.getmtime)


def connect(token: str | None = None):
    """Connect to the running AltirraBridge server."""
    AltirraBridge = _import_bridge()
    return AltirraBridge.from_token_file(find_token(token))


def boot(a, frames: int = 320, xex: str | os.PathLike | None = None):
    """NTSC config, factory reset, boot the XEX, run *frames* frames."""
    xex = str(xex or XEX_PATH)
    try:
        a.config("video", "ntsc")
    except Exception:
        pass  # config key layout may differ; not fatal
    a.fresh()
    a.boot(xex)
    a.frame(frames)
    return a


def run(a, n: int):
    """Run exactly *n* frames."""
    a.frame(n)
    return a


def press_consol(a, name: str, hold_frames: int = 2, after_frames: int = 2):
    """Press and release a console key: 'start' | 'select' | 'option'."""
    assert name in ("start", "select", "option"), name
    a.consol(**{name: True})
    a.frame(hold_frames)
    a.consol()  # release all
    a.frame(after_frames)
    return a


def read8(a, addr: int) -> int:
    return a.peek(addr, 1)[0]


def read16(a, addr: int) -> int:
    b = a.peek(addr, 2)
    return b[0] | (b[1] << 8)