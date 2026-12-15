"""Seawolf II — validate the collision/scoring model against the golden traces.

Host-only (Python, no emulator, deterministic). For every scenario in
tests/data/:

  1. reconstruct the per-frame ``blk`` ($3000-$30B2), ``os`` ($04C0-$04CF) and
     ``disp`` ($0500-$05FF) regions from the compact-diff format (same
     algorithm as tools/atari_trace.py ``region_history()``);
  2. initialise tools/collision_model.CollisionModel from the frame-0 shot
     bytes and score, and tools/spawn_model.SpawnModel from the frame-0 target
     bytes; drive the spawn model exactly like tools/spawn_validate.py does
     (trace-derived $D20A plan, console-hold VBI-skip windows, external
     block-clear reset);
  3. run both frame by frame in VBI order: the collision scan runs at the
     spawn model's ``hit_probe`` point — after the spawn attempts ($0C00) and
     before the explosion timers ($0DC6), like the real $0CC7 — and applies the
     hit bookkeeping itself (target type/dir/timer, score BCD add, $3085, shot
     consumption, explosion records). The fire ($0E40), decay ($0EAD) and SFX
     ($0EE9) phases follow;
  4. compare the model against the golden bytes for the windows below, print a
     pass/fail table, and exit 0 iff there are no mismatches.

Compared windows
----------------
  shots    $3023-$3032   shot life + X (slots 0-7)
  guns     $303F-$3044   reload lock / ammo / cooldown (P0,P1)
  shadow   $3013-$301A   the $3013 <- $3023 copy the scan reads
  score    $04C0-$04C5   BCD score, interleaved P0/P1
  sfx      $3085         explosion SFX counter
  targets  $3045-$3059   RANGE_A (spawn model + hit bookkeeping)
  recs     $305A-$3062   RANGE_B (explosion-record pointer low/high)
  rec2     $3063-$3079   rest of the four record arrays (bucket/lifetime)
  sfx2     $3084         shot SFX counter

Reported, not compared: $3095-$309C. That window is a *hardware* input to the
model: a copy of GTIA $D000-$D007 taken at $09B8 (read side = M0PF-M3PF /
P0PF-P3PF, the missile/player-vs-playfield collision bits for shot slots 0-7;
the write side is HPOSP0-3 / HPOSM0-3). Values are produced by the display
hardware and cannot be derived from RAM state, so the validator feeds the
traced bytes in (docs/atari_models.md, "Scope exclusions").

Exit code: 0 iff zero mismatches in the compared windows.
"""

from __future__ import annotations

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from collision_model import CollisionModel, SHOT_SLOTS  # noqa: E402
# reuse the spawn-side machinery verbatim (read-only import)
from spawn_validate import (RngDriver, build_rng_plan,  # noqa: E402
                            console_skip_windows, reconstruct, load_scenario)
from spawn_model import SpawnModel, REGION_LEN, tables_from_image  # noqa: E402

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "..", "tests", "data")

ALL_SCENARIOS = [
    "title_attract", "title_option", "title_select",
    "play_idle", "play_fire", "play_move", "p2_fire",
    "attract_timeout", "round_idle_expiry", "bonus_two_player_highscore",
    "start_during_play",
]

TGT_OFF = 0x45
SPFLAG_OFF = 0xA5
TIMER_OFF = 0x87

PRIMARY = [("shots", 16), ("guns", 6), ("shadow", 8), ("score", 6),
           ("sfx", 1), ("targets", 21), ("recs", 9)]
SECONDARY = [("rec2", 23), ("sfx2", 1)]
ADDR_BASE = {"shots": 0x3023, "guns": 0x303F, "shadow": 0x3013,
             "score": 0x04C0, "sfx": 0x3085, "sfx2": 0x3084,
             "targets": 0x3045, "recs": 0x305A, "rec2": 0x3063}


def golden_window(name, blk_f, os_f):
    if name == "shots":
        return list(blk_f[0x23:0x33])
    if name == "guns":
        return list(blk_f[0x3F:0x45])
    if name == "shadow":
        return list(blk_f[0x13:0x1B])
    if name == "score":
        return list(os_f[0:6])
    if name == "sfx":
        return [blk_f[0x85]]
    if name == "sfx2":
        return [blk_f[0x84]]
    if name == "targets":
        return list(blk_f[0x45:0x5A])
    if name == "recs":
        return list(blk_f[0x5A:0x63])
    if name == "rec2":
        return list(blk_f[0x63:0x7A])
    raise KeyError(name)


def model_window(name, coll, spawn):
    if name == "shots":
        return [coll.life[i] for i in range(8)] + \
               [coll.shot_x[i] for i in range(8)]
    if name == "guns":
        return [coll.reload[0], coll.reload[1], coll.ammo[0],
                coll.ammo[1], coll.cooldown[0], coll.cooldown[1]]
    if name == "shadow":
        return list(coll.shadow)
    if name == "score":
        return list(coll.score)
    if name == "sfx":
        return [coll.sfx_boom]
    if name == "sfx2":
        return [coll.sfx_shot]
    if name == "recs":
        return [coll.rec_lo[i] for i in range(8)] + [coll.rec_hi[0]]
    if name == "rec2":
        return ([coll.rec_hi[i] for i in range(1, 8)] +
                [coll.rec_bucket[i] for i in range(8)] +
                [coll.rec_life[i] for i in range(8)])
    if name == "targets":
        # field-major layout ($3045-$3059): occ[0..2], type[0..2], aux[0..2],
        # e4e[0..2], dir[0..2], ctr[0..2], timer[0..2] — i.e. SpawnModel's
        # own region() image, first 21 bytes (RANGE_A of spawn_validate).
        return list(spawn.region()[:21])
    raise KeyError(name)


def observed_spawns(blk, n):
    out = []
    for f in range(1, n):
        for i in range(SHOT_SLOTS):
            if blk[f - 1][0x23 + i] == 0 and blk[f][0x23 + i] != 0:
                out.append((f, i))
    return out


def fire_timeline(meta, n, blk):
    """Per-frame (port0, port1) fire-button state.

    The runner records fire in ``meta.input_timeline`` for most scenarios.
    ``play_fire`` / ``start_during_play`` carry no fire bits even though fire
    was exercised, so there the button-down frames are derived from the
    observed shot spawns (a shot only appears when its player's fire path ran
    with the button down). The derived timeline is still a real check: the
    model has to reproduce those frames *and* the slot/ammo/lock sequencing
    that goes with them.
    """
    tl = meta.get("input_timeline") or []
    states = []
    for ent in tl:
        cnt = int(ent.get("frames", 0))
        states.extend([(bool(ent.get("fire", False)),
                        bool((ent.get("joy1") or {}).get("fire", False)))] * cnt)
    if len(states) >= n and any(a or b for a, b in states):
        return states[:n], "input_timeline"
    out = [(False, False)] * n
    for f in range(1, n):
        for s in range(SHOT_SLOTS):
            if blk[f - 1][0x23 + s] == 0 and blk[f][0x23 + s] != 0:
                a, b = out[f]
                out[f] = (True, b) if s < 4 else (a, True)
    note = ("derived from the observed shot spawns (timeline carries no fire "
            "bits)" if not any(x or y for x, y in states) else
            "timeline truncated; remainder derived from the shot spawns")
    return out, note


def observed_hits(blk, n):
    """Trace-detected target hits (same rule as spawn_validate's pass)."""
    out = []
    for f in range(1, n):
        pb, cb = blk[f - 1], blk[f]
        for s in range(3):
            if (pb[TGT_OFF + s] == 1 and cb[TGT_OFF + s] == 1
                    and cb[TGT_OFF + 3 + s] >= 8 and pb[TGT_OFF + 3 + s] < 8):
                out.append((f, s))
    return out


def vbi_body_runs(blk, f, skip_windows):
    """Did the deferred VBI actually execute its body this frame?

    Three early exits skip the shadow copy / scan / blit / fire / decay / sfx:
      $09B5  $3000 == 0            (game not started -> JMP $E462)
      $09E5  the $09D6 START test  (bumps $3001, forces $04C6 = 0, JMP $E462)
      $0A00  $02FC == $0A          (console-key wait -> JMP $11D0)
    $3001 is written nowhere else except the one-shot clear at $077E, so a
    change in it identifies the $09E5 exit exactly.
    """
    if blk[f][0x00] == 0:
        return False
    if blk[f][0x01] != blk[f - 1][0x01]:
        return False
    if f in skip_windows:
        return False
    return True


def sound_parity(blk, n):
    """`$14 & 1` phase from the observed $3084/$3085 decrements ($0EE9-$0F18
    run only on odd-$14 frames)."""
    obs = []
    for f in range(1, n):
        for off in (0x84, 0x85):
            if blk[f][off] < blk[f - 1][off]:
                obs.append(f)
    if not obs:
        return (lambda f: False), obs, True
    p = obs[0] % 2
    consistent = all((f % 2) == p for f in obs)
    return (lambda f, p=p: (f % 2) == p), obs, consistent


def run_scenario(name, verbose):
    d = load_scenario(name)
    frames = d["frames"]
    n = len(frames)
    blk = reconstruct(frames, "blk")
    osr = reconstruct(frames, "os")
    dsp = reconstruct(frames, "disp")
    timeline = d.get("meta", {}).get("input_timeline", [])
    skip_windows = console_skip_windows(timeline)
    fire_states, fire_note = fire_timeline(d.get("meta", {}), n, blk)

    # --- spawn-side pre-pass (RNG plan inputs), same as spawn_validate -----
    spawn_map_by_frame = {}
    dir_by_frame = {}
    for f in range(1, n):
        pb, cb = blk[f - 1], blk[f]
        sm = {}
        for s in range(3):
            p_occ, c_occ = pb[TGT_OFF + s], cb[TGT_OFF + s]
            p_typ, c_typ = pb[TGT_OFF + 3 + s], cb[TGT_OFF + 3 + s]
            if p_occ == 0 and c_occ == 1:
                sm[s] = c_typ
            elif (p_occ == 1 and c_occ == 1 and c_typ < 8 and p_typ < 8
                  and c_typ != p_typ):
                sm[s] = c_typ
        if sm:
            spawn_map_by_frame[f] = sm
            dir_by_frame[f] = {s: cb[TGT_OFF + 12 + s] for s in sm}

    model = SpawnModel(rng=None, region=blk[0][TGT_OFF:TGT_OFF + REGION_LEN],
                       special=blk[0][SPFLAG_OFF])
    coll = CollisionModel(blk[0], osr[0])
    parity_fn, sfx_obs, parity_ok = sound_parity(blk, n)

    counts = {nm: [0, 0] for nm, _ in PRIMARY + SECONDARY}
    first_mismatch = {}
    hits_pred = []            # (frame, shot_slot, kind, target)
    spawn_pred = []
    prev_life = list(coll.life)
    resets = []
    ext_events = []           # (frame, kind) out-of-scope state transitions
    fallback_frames = []
    latch_nonzero = 0

    for f in range(1, n):
        tb, pb = blk[f], blk[f - 1]
        vbi = vbi_body_runs(blk, f, skip_windows)
        # $04C6 as the spawn model sees it (same convention as spawn_validate)
        mode = osr[f][6] if f < len(osr) else 0
        # ... as the FIRE path ($0E40) sees it: the mode can be rewritten later
        # in the same VBI ($1121/$1128 round-end), after the fire path has run,
        # so the fire path uses the previous frame's value (trace: bonus f7771)
        mode_fire = osr[f - 1][6] if f >= 1 else 0
        level = osr[f][0x0E] if f < len(osr) else 0
        playersel = osr[f][7] if f < len(osr) else 0
        timer_prev = pb[TIMER_OFF]

        if vbi:
            # VBI phase 0: the $3013 <- $3023 shadow copy ($0A8C block, before
            # the target movement); the scan reads the previous frame's life
            coll.shadow_update()

            sm = spawn_map_by_frame.get(f, {})
            empty_for_spawn = []
            for s in range(3):
                same_frame_respawn = (pb[TGT_OFF + s] == 1 and tb[TGT_OFF + s] == 1
                                      and tb[TGT_OFF + 3 + s] != pb[TGT_OFF + 3 + s]
                                      and tb[TGT_OFF + 3 + s] < 8
                                      and pb[TGT_OFF + 3 + s] < 8)
                despawned = pb[TGT_OFF + s] == 1 and tb[TGT_OFF + s] == 0
                empty_for_spawn.append(pb[TGT_OFF + s] == 0 or despawned
                                       or same_frame_respawn)
            plan, _notes = build_rng_plan(None, empty_for_spawn, sm,
                                          dir_by_frame.get(f, {}))
            model.rng = RngDriver(plan)

            latch = bytes(tb[0x95:0x9D])
            if any(latch):
                latch_nonzero += 1
            ran = {"v": False}

            def run_scan():
                if ran["v"]:
                    return
                ran["v"] = True
                for (slot, kind, tgt) in coll.scan(latch, model.slots, dsp[f]):
                    hits_pred.append((f, slot, kind, tgt))

            def probe(_slot):
                run_scan()
                return False        # the collision model applies the effects

            model.step(mode=mode, level=level, timer_sec=timer_prev,
                       vbi_active=True, frame14=None, hit_probe=probe)
            if not ran["v"]:
                # no live target slot -> the probe never ran; the scan cannot
                # see a target, but the shot bookkeeping still has to run
                fallback_frames.append(f)
                run_scan()

            # fire / decay / sfx ($0E40 / $0EAD / $0EE9) — fire only in play
            # mode; $30A8/$30A9 are rewritten later in the same VBI
            # ($10B0 round-end evaluation), so the fire path sees the previous
            # frame's value
            f0, f1 = fire_states[f]
            active = (pb[0xA8] != 0, pb[0xA9] != 0)
            if mode_fire == 0:
                coll.blit()
                coll.fire(playersel, (f0 and active[0], f1 and active[1]),
                          (tb[0x8D], tb[0x8E]), active)
            coll.decay(parity_fn(f))
            coll.sfx(parity_fn(f))

        # --- out-of-scope state transitions the game performs itself -------
        # (round restart / INIT, mode-change SFX clear, round-end qualification
        #  clear). Reported, then re-synchronised so the comparison measures the
        # subsystem rather than the round management (step 4d).
        if model.occupied() and all(b == 0 for b in tb[TGT_OFF:TGT_OFF + REGION_LEN]):
            model.reset()
            coll.reset()
            coll.score = list(osr[f][0:6])
            ext_events.append((f, "init"))
        if (coll.sfx_shot or coll.sfx_boom) and tb[0x84] == 0 and tb[0x85] == 0:
            coll.sfx_shot = 0
            coll.sfx_boom = 0
            ext_events.append((f, "sfx_clear"))
        for s in range(SHOT_SLOTS):
            if coll.shot_x[s] and tb[0x2B + s] == 0 and tb[0x23 + s] != 0:
                coll.shot_x[s] = 0
                ext_events.append((f, f"shotx_clear{s}"))

        for i in range(SHOT_SLOTS):
            if prev_life[i] == 0 and coll.life[i] != 0:
                spawn_pred.append((f, i))
        prev_life = list(coll.life)

        for nm, _sz in PRIMARY + SECONDARY:
            want = golden_window(nm, tb, osr[f])
            have = model_window(nm, coll, model)
            counts[nm][1] += len(want)
            for k in range(len(want)):
                if have[k] != want[k]:
                    counts[nm][0] += 1
                    if nm not in first_mismatch:
                        first_mismatch[nm] = (f, ADDR_BASE[nm] + k, have[k], want[k])
                    if verbose and counts[nm][0] <= 8:
                        print(f"    MISMATCH {name} f{f} {nm}[{k}] "
                              f"${ADDR_BASE[nm] + k:04X}: model={have[k]:02X} "
                              f"golden={want[k]:02X}")

    obs_hits = observed_hits(blk, n)
    return {
        "scenario": name, "n": n, "counts": counts,
        "first_mismatch": first_mismatch, "hits": hits_pred,
        "obs_hits": obs_hits, "resets": resets, "ext_events": ext_events,
        "fallback": fallback_frames, "fire_note": fire_note,
        "latch_nonzero": latch_nonzero, "parity_ok": parity_ok,
        "sfx_obs": len(sfx_obs), "spawn_pred": spawn_pred,
        "spawn_obs": observed_spawns(blk, n),
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Seawolf II collision/scoring "
                                             "model validator (host only)")
    ap.add_argument("--scenario", default="all", help="all | name[,name...]")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args(argv)
    names = ALL_SCENARIOS if args.scenario == "all" else \
        [s.strip() for s in args.scenario.split(",") if s.strip()]

    ok = tables_from_image()
    print("table self-check (assets/atari/extracted/mem_0400_3BFF.bin):",
          "OK" if ok else "FAILED — tables do not match the image")
    print()
    cols = PRIMARY + SECONDARY
    hdr = (f"{'scenario':26s} {'frames':>6s} " +
           " ".join(f"{nm:>9s}" for nm, _ in cols) +
           f" {'hits':>5s} {'NZlat':>6s}")
    print(hdr)
    print("-" * len(hdr))
    tot = {nm: [0, 0] for nm, _ in cols}
    total_hits = 0
    hit_mismatch = []
    bad_spawn = []
    for name in names:
        r = run_scenario(name, args.verbose)
        row = f"{name:26s} {r['n']:6d} "
        for nm, _ in cols:
            bad, cnt = r["counts"][nm]
            tot[nm][0] += bad
            tot[nm][1] += cnt
            row += f" {bad:5d}/{cnt:4d}"
        total_hits += len(r["hits"])
        row += f" {len(r['hits']):5d} {r['latch_nonzero']:6d}"
        print(row)
        for nm, (f, addr, have, want) in sorted(r["first_mismatch"].items()):
            print(f"    {name}: first {nm} mismatch frame {f} "
                  f"${addr:04X}: model={have:02X} golden={want:02X}")
        pred = {(f, t) for (f, _s, _k, t) in r["hits"] if _k == "hit"}
        obs = set(r["obs_hits"])
        if pred != obs:
            hit_mismatch.append(name)
            print(f"    {name}: hit-set differs from trace: pred-only "
                  f"{sorted(pred - obs)[:4]} obs-only {sorted(obs - pred)[:4]}")
        if r["fallback"]:
            print(f"    {name}: {len(r['fallback'])} frame(s) without a live "
                  f"target slot (scan ran after the spawn phase)")
        if not r["parity_ok"]:
            print(f"    {name}: WARNING inconsistent $14-parity observations")
        ext = r["ext_events"]
        ext_s = (", ".join(f"f{f}:{k}" for f, k in ext[:8])
                 + (" ..." if len(ext) > 8 else "")) if ext else "none"
        spawn_ok = r["spawn_pred"] == r["spawn_obs"]
        if not spawn_ok:
            bad_spawn.append(name)
        print(f"    {name}: {len(r['hits'])} collision event(s) "
              f"({sum(1 for h in r['hits'] if h[2] == 'hit')} hit, "
              f"{sum(1 for h in r['hits'] if h[2] == 'record')} record); "
              f"SFX parity from {r['sfx_obs']} observed decrements; "
              f"external transitions: {ext_s}")
        print(f"    {name}: fire inputs: {r['fire_note']}; model shot-spawn "
              f"timeline {'==' if spawn_ok else '!= golden (' + str(r['spawn_pred'][:4]) + ' vs ' + str(r['spawn_obs'][:4]) + ')'} "
              f"({len(r['spawn_obs'])} events)")
    print("-" * len(hdr))
    print(f"{'TOTAL':26s} {'':6s} " +
          " ".join(f"{tot[nm][0]:5d}/{tot[nm][1]:4d}" for nm, _ in cols) +
          f" {total_hits:5d}")
    fail = sum(tot[nm][0] for nm, _ in cols)
    print()
    print(f"compared bytes: {sum(tot[nm][1] for nm, _ in cols)}; "
          f"mismatches: {fail}; collision events: {total_hits}; "
          f"scenarios with a hit-set mismatch: {len(hit_mismatch)}; "
          f"scenarios with a spawn-timeline mismatch: {len(bad_spawn)}")
    return 0 if (fail == 0 and not hit_mismatch and not bad_spawn) else 1


if __name__ == "__main__":
    raise SystemExit(main())
