#!/usr/bin/env python3
"""Anchor verification for the Seawolf II Atari RE (PORTING_PLAN Stage 1 / step 1).

Boots xex/Seawolf II.xex fresh in Altirra (NTSC), runs the attract loop and
checks the documented anchors:

  1. RAM $0400-$3BFF vs assets/atari/extracted/mem_0400_3BFF.bin (diffs listed)
  2. $04C6 (attract flag) == 1 after boot
  3. Display list at $051F: header bytes + JVB $051F self-loop tail
  4. VDSLST $0200/$0201 within the known DLI-handler set;
     VVBLKD $0224/$0225 == $0965 (deferred VBI)
  5. Timer $3087/$3088 counting during attract ($3087 < $99, BCD, $3088 <= 59)
  6. SELECT toggles $04C7; OPTION toggles $04CE
  7. Timeout pointer: poke $04CD=$7F -> re-init to $8F within a few frames
     (proves the JMP ($000A) -> $0600 restart path)
  8. START press -> $04C6 == 0 (gameplay mode)
  9. Altirra disassembler symbol probes for unresolved register names
     ($D019/$D01A/$D01E/$D407/$D40F/$022F/$026F)

Writes tests/data/atari_anchor_verify.json and prints a summary.
Exits non-zero if any check fails.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import atari_live as al  # noqa: E402

WORKSPACE = HERE.parent
OUT_JSON = WORKSPACE / "tests" / "data" / "atari_anchor_verify.json"

# DLI handlers reachable via the VDSLST table chain (see docs/atari_symbols.md)
DLI_HANDLERS = {0x13F0, 0x140C, 0x1428, 0x1453, 0x14A7, 0x14C9,
                0x14EB, 0x1505, 0x1522, 0x153F, 0x1573}

DL_HDR = bytes([0x70, 0x70, 0xF0, 0xC4, 0xF6, 0x25, 0x84, 0x84, 0x04, 0x54])
JVB_SELF = bytes([0x41, 0x1F, 0x05])  # JVB $051F


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--token", default=None)
    ap.add_argument("--out", default=None,
                    help="deliverable JSON path (default tests/data/...)")
    ap.add_argument("--no-quit", action="store_true",
                    help="leave the emulator running (debug)")
    args = ap.parse_args()

    xex = al.XEX_PATH
    img = al.MEM_IMAGE
    a = al.connect(args.token)
    checks: list[dict] = []
    probes: dict = {}

    def check(name: str, ok: bool, detail: str = "") -> bool:
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
        return ok

    # ---- boot -------------------------------------------------------------
    try:
        a.config("video", "ntsc")
    except Exception as e:  # record but continue
        probes["config_video_ntsc_error"] = str(e)
    a.fresh()
    a.boot(str(xex))
    a.frame(320)

    # ---- 1. RAM image diff ------------------------------------------------
    live = a.memdump(0x0400, 0x3800)
    static = img.read_bytes()
    assert len(live) == len(static) == 0x3800
    diffs = [{"addr": f"${0x0400 + i:04X}", "file": f"{s:02X}", "live": f"{l:02X}"}
             for i, (s, l) in enumerate(zip(static, live)) if s != l]
    diffs_compact = [f"{d['addr'].lstrip('$')}:{d['file']}>{d['live']}" for d in diffs]
    # group into ranges for the summary
    ranges = []
    for d in diffs:
        addr = int(d["addr"].lstrip("$"), 16)
        if ranges and addr == ranges[-1][1] + 1:
            ranges[-1][1] = addr
        else:
            ranges.append([addr, addr])
    rng_txt = ", ".join(
        f"${s:04X}-${e:04X}" if s != e else f"${s:04X}" for s, e in ranges)
    check("ram_image_diff_count", len(diffs) <= 120,
          f"{len(diffs)} differing bytes in ranges: {rng_txt}")

    # ---- 2. attract flag ----------------------------------------------------
    v = al.read8(a, 0x04C6)
    check("attract_flag_04C6==1", v == 1, f"$04C6=${v:02X}")

    # ---- 3. display list ----------------------------------------------------
    dl = bytes(a.memdump(0x051F, 0x50))
    hdr_ok = dl[:10] == DL_HDR
    jvb_off = dl.find(JVB_SELF)
    tpl = bytes(a.memdump(0x2512, 0x50))
    tpl_diffs = sum(1 for x, y in zip(dl, tpl) if x != y)
    check("dl_header_at_051F", hdr_ok, dl[:10].hex(" "))
    check("dl_jvb_selfloop", jvb_off >= 0,
          f"JVB $051F found at $051F+{jvb_off}" if jvb_off >= 0 else "not found in $051F..$056E")
    check("dl_template_2512", tpl[:10] == DL_HDR,
          f"live-vs-template byte diffs (scroll-patched rows): {tpl_diffs}")

    # ---- 4. vectors ----------------------------------------------------------
    vdslst = al.read16(a, 0x0200)
    vvblkd = al.read16(a, 0x0224)
    vvbki = al.read16(a, 0x0222)
    probes["vvblki_0222"] = f"${vvbki:04X}"
    check("vdslst_in_dli_set", vdslst in DLI_HANDLERS, f"VDSLST=${vdslst:04X}")
    check("vvblkd==0965", vvblkd == 0x0965, f"VVBLKD=${vvblkd:04X} (deferred VBI)")

    # ---- 5. timer frozen during attract (it only advances in gameplay) ------
    t_sec = al.read8(a, 0x3087)
    t_fr = al.read8(a, 0x3088)
    bcd_ok = all((t_sec >> s) & 0xF <= 9 for s in (0, 4))
    check("timer_frozen_in_attract", t_sec == 0x99 and t_fr == 0 and bcd_ok,
          f"$3087=${t_sec:02X} $3088=${t_fr:02X} after 320 attract frames")

    # ---- 6. console keys: SELECT / OPTION toggles ----------------------------
    before = al.read8(a, 0x04C7)
    al.press_consol(a, "select")
    after = al.read8(a, 0x04C7)
    check("select_toggles_04C7", after != before, f"$04C7 {before} -> {after}")

    before = al.read8(a, 0x04CE)
    al.press_consol(a, "option")
    after = al.read8(a, 0x04CE)
    check("option_toggles_04CE", after != before, f"$04CE {before} -> {after}")

    # ---- 7. timeout pointer -> restart via JMP ($000A) -----------------------
    # Forcing $04CD into the $01-$7F window makes the foreground take the
    # restart branch (clear $04CC/$04CD, JMP ($000A) -> $0600 attract init).
    # NB: the bridge can pause mid-frame (DLI), so sample a few frames later;
    # $3000 is transiently 0 during the restart init (STA $3000 at $062A,
    # INC $3000 at $0779).
    probes["zp_000A_target"] = f"${al.read16(a, 0x000A):04X}"
    a.poke(0x04CD, 0x7F)
    a.frame(4)
    hi = al.read8(a, 0x04CD)
    lo = al.read8(a, 0x04CC)
    mode = al.read8(a, 0x04C6)
    gate = al.read8(a, 0x3000)
    check("timeout_restart_via_000A",
          mode == 1 and gate == 1 and hi in (0x8E, 0x8F),
          f"after poke $04CD=$7F + 4 frames: $04CD=${hi:02X} $04CC=${lo:02X} "
          f"$04C6=${mode:02X} $3000=${gate:02X} (re-init values restored)")

    # ---- 8. START -> gameplay ----------------------------------------------
    a.consol(start=True)
    a.frame(3)
    a.consol()
    a.frame(8)
    mode = al.read8(a, 0x04C6)
    check("start_enters_game_04C6==0", mode == 0, f"$04C6=${mode:02X}")

    # ---- 8b. timer ticks in gameplay ----------------------------------------
    a.frame(130)
    t_sec = al.read8(a, 0x3087)
    t_fr = al.read8(a, 0x3088)
    check("timer_ticks_in_game", t_sec < 0x99 or t_fr != 0,
          f"after 130 game frames: $3087=${t_sec:02X} $3088=${t_fr:02X}")

    # ---- 9. Altirra symbol probes for unresolved operand names --------------
    probe_addrs = {
        "09C3_sta_D01E": 0x09C3,
        "13FD_sta_D01A": 0x13FD,
        "14ED_sta_D019": 0x14ED,
        "0758_sta_022F": 0x0758,
        "0765_sta_026F": 0x0765,
        "06FD_sta_D407": 0x06FD,
        "0861_sta_D40F": 0x0861,
    }
    for name, addr in probe_addrs.items():
        try:
            ins = a.disasm(addr, 1)
            probes[name] = json.dumps(ins)[:300] if ins else ""
        except Exception as e:
            probes[name] = f"error: {e}"

    # hardware state snapshot (informational)
    try:
        g = a.gtia()
        probes["gtia_snapshot"] = {k: g.get(k) for k in
                                   ("COLBK", "GRACTL") if k in g}
    except Exception as e:
        probes["gtia_snapshot"] = f"error: {e}"

    regs = a.regs()
    probes["pc_at_pause"] = regs.get("PC")

    n_ok = sum(1 for c in checks if c["ok"])
    result = {
        "meta": {
            "generated": datetime.now(timezone.utc).isoformat(),
            "xex": xex.name,
            "xex_sha256": sha256(xex),
            "image": img.name,
            "image_sha256": sha256(img),
            "frames_run": 320,
            "ram_diff_ranges": rng_txt,
        },
        "checks": checks,
        "ram_diffs": diffs_compact,
        "probes": probes,
        "summary": {"passed": n_ok, "failed": len(checks) - n_ok,
                    "ram_diff_bytes": len(diffs)},
    }
    compact = json.dumps(result, separators=(",", ":"), ensure_ascii=True)

    # Canonical copy -> %TEMP% (always writable), then deliverable -> --out.
    import os
    import tempfile
    temp_path = Path(tempfile.gettempdir()) / "atari_anchor_verify.json"
    temp_path.write_text(compact)
    out = Path(args.out) if args.out else OUT_JSON
    delivered = False
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(compact)
        delivered = True
    except OSError as e:
        print(f"NOTE: could not write deliverable {out} ({e}); "
              f"copy from {temp_path}")
    print(f"\n{n_ok}/{len(checks)} checks passed; {len(diffs)} RAM diff bytes; "
          f"temp copy: {temp_path}; deliverable: "
          + (str(out) if delivered else "FAILED (use temp copy)"))
    print("===COMPACT-JSON===")
    print(compact)
    print("===END-COMPACT-JSON===")

    if not args.no_quit:
        try:
            a.quit()
            print("Altirra quit requested (a.quit()).")
        except Exception as e:
            print(f"quit failed: {e}")
    return 0 if n_ok == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())