#!/usr/bin/env python3
"""Stage 4 host parity check: ported C logic vs the validated Python models.

Compiles the shared game sources (src/game.c, src/game_state.c,
src/objects.c, src/rng.c - the exact files the NES build ships) with
`zig cc` against tools/host_parity.c, runs a scripted input timeline, and
compares every frame's mirrored Atari state byte-for-byte against a
reference driver built from the Stage 1 validated models:

  tools/rng_model.py      UniformSource (the G3 equivalent generator)
  tools/spawn_model.py    SpawnModel        (4a spawn/progression)
  tools/collision_model.py CollisionModel   (4b shots/collision/score)
  tools/flow_model.py     FlowModel         (4d mode/timer/round end)

The reference driver reproduces the C frame order (4b §9 / 4c §4 / 4d §2):
shadow copy -> banner/move/presentation/spawn -> collision scan (software
latch, same rule as src/objects.c) -> record blit x2 -> explosion timers
-> player move -> fire -> decay x(level+1) -> sfx -> boat drift -> music
step (attract) -> timer -> round end -> results phase.

Exit 0 = every compared byte of every frame matches.
"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

from rng_model import UniformSource                      # noqa: E402
from spawn_model import SpawnModel                      # noqa: E402
from collision_model import CollisionModel              # noqa: E402
from flow_model import FlowModel                        # noqa: E402

BUILD = ROOT / "build" / "parity"

# ---------------------------------------------------------------- round 3
# True GTIA P/M-vs-playfield latch reference (docs/PLAY_COLLISION_SPEC.md):
# the C port computes sw_st[$3095-$309C] from the state of the previous
# displayed frame in src/nes/gfx_display_collide.c; this independent Python
# implementation uses the extracted Atari art and the reference's own
# trackers, so the host parity run checks the C collision code too.
_AIMG = (ROOT / "assets" / "atari" / "extracted" / "mem_0400_3BFF.bin").read_bytes()
_CH4 = (ROOT / "assets" / "atari" / "extracted" / "charset_mode4.bin").read_bytes()


def _aimg(addr, n):
    return _AIMG[addr - 0x0400:addr - 0x0400 + n]


_SHIP_ART_SRC = (0x2556, 0x2566, 0x2576, 0x2586, 0x2596, 0x25A6, 0x25B6,
                 0x25C6, 0x25E6, 0x25D6)
_SHIP_CODES = [_aimg(s, 16) for s in _SHIP_ART_SRC]      # 10 arts x 16 codes
_TYPE_ART = (0xFF, 0, 0, 1, 1, 2, 3, 4, 7, 8, 9)          # gfx_type_art
_WAVE_TEMPL = (0x287A, 0x2A32, 0x2AFA)                   # wave row 13/15/17 LMS
_MINE_CODE = (0xB5, 0xB6, 0xB7)


def _col_glyph(code, line):
    g = code & 0x7F
    return 0 if g == 0 else _CH4[g * 8 + line]


def _col_pix(gb, code, pat):
    v = (gb >> (6 - 2 * pat)) & 3
    if v == 0:
        return 0
    if (code & 0x80) and v == 3:
        return 0x08
    return 1 << (v - 1)


def _col_rowbits(codes, rowofst, line, d, w):
    bits = 0
    dd = d
    while True:
        code = codes[rowofst + (dd >> 2)]
        bits |= _col_pix(_col_glyph(code, line), code, dd & 3)
        if w == 2 and d < 31 and dd == d:
            dd = d + 1
            continue
        return bits

# ---------------------------------------------------------------- scenario
# 9 fields per frame: p0l p0r p0f p1l p1r p1f start select option
def build_timeline():
    tl = []
    def frame(p0l=0, p0r=0, p0f=0, p1l=0, p1r=0, p1f=0,
              st=0, se=0, op=0):
        tl.append([p0l, p0r, p0f, p1l, p1r, p1f, st, se, op])
    frame()                                            # f0 attract
    frame()
    frame(st=1)                                       # f2 START press
    for f in range(3, 10):
        frame()
    for f in range(10, 50):                          # hold fire p0
        frame(p0f=1)
    for f in range(50, 60):                          # move right p0
        frame(p0r=1, p0f=1)
    for f in range(60, 66):                          # move left p0
        frame(p0l=1, p0f=1)
    for f in range(66, 70):
        frame()
    frame(se=1)                                      # f70 SELECT press
    frame()
    frame(op=1)                                      # f72 OPTION press
    for f in range(73, 80):
        frame()
    for f in range(80, 140):                         # two players fire
        frame(p0f=1, p1f=1, p1r=1)
    for f in range(140, 150):                        # p1 only, moving
        frame(p1f=1, p1l=1)
    for f in range(150, 170):
        frame()
    # long sustained-fire stretch: forces target-band hits (score path)
    for f in range(170, 320):
        frame(p0f=1, p1f=(f // 7) % 2)
    for f in range(320, 340):
        frame()
    return tl


# ---------------------------------------------------------------- reference
class Reference:
    def __init__(self):
        self.rng = UniformSource(seed=0x5EED)
        self.sm = SpawnModel(self.rng)
        self.cm = CollisionModel()
        seed = dict(mode=1, player=0, level=0, scores=[0] * 6,
                    best=[0, 0, 0], tout=0x8F00, cb=0x0F, cf=0,
                    t3087=0x99, t3088=0, t3089=0, t30a6=0, qual=[1, 1],
                    thr=[0, 0], px=[0x60, 0xA0], msg=bytearray(26),
                    rank=bytearray(8), title=bytearray(8), ptrs=[0] * 4)
        self.flow = FlowModel(seed)
        self.b2 = 0
        self.latch = [0] * 8
        self.reset_collision_trackers()

    # ---------------------------------------------------- round 3 collision
    def reset_collision_trackers(self):
        self.trk_ctr = [0, 0, 0]
        self.ship_xb = [0, 0, 0]
        self.wc = [0, 0, 0]
        self.wave_k = [0, 0, 0]
        self.mine_dead = [0, 0, 0]
        self.trk_toggle = self.sm.t307a
        self.trk_phase = self.sm.t307b

    def update_trackers(self):
        """Mirror of ob_track_update() at the scan point (after move/spawn):
        target art box x from the slot's dir/ctr, wave k + counters from the
        presentation toggle/phase change."""
        sm = self.sm
        for i in range(3):
            sl = sm.slots[i]
            if sl.occ:
                if sl.ctr == 0 and sl.dir != 0:
                    self.ship_xb[i] = -64 if sl.dir == 1 else 320
                elif sl.ctr != self.trk_ctr[i] and sl.dir != 0:
                    self.ship_xb[i] += 2 if sl.dir == 1 else -2
            self.trk_ctr[i] = sl.ctr
        if sm.t307a != self.trk_toggle or sm.t307b != self.trk_phase:
            for i, step in ((0, -1), (1, 1), (2, -1)):
                prev = self.wc[i]
                if i == 1:
                    if prev == 3:
                        self.wave_k[i] -= 1
                else:
                    if prev == 0:
                        self.wave_k[i] += 1
                self.wc[i] = (prev + step) & 3
            if sm.t307b > self.trk_phase:
                self.wave_k[0] -= 40
                self.wave_k[1] += 40
                self.wave_k[2] -= 40
            self.trk_toggle = sm.t307a
            self.trk_phase = sm.t307b

    def true_latch(self):
        """Latch bytes of the previous displayed frame (same rules as
        src/nes/gfx_display_collide.c)."""
        cm, sm = self.cm, self.sm
        out = [0] * 8
        for s in range(8):
            sh = cm.shadow[s]
            if sh < 0x10 or sh >= 0x9A:
                continue
            nr = 5 if sh >= 0x68 else 4
            w = 2 if sh >= 0x90 else 1
            x0 = (cm.shot_x[s] - 48) & 0xFF
            acc = 0
            for r in range(nr):
                y = sh - 16 + r
                if y < 48:
                    continue
                if y < 96:
                    sl = (y - 48) >> 4
                    row = (y - 48) & 15
                    t = sm.slots[sl]
                    if not t.occ or t.type == 0 or t.type > 10:
                        continue
                    if t.type == 7:
                        art = 4 if t.ctr < 0x40 else 5 if t.ctr < 0x80 else 6
                    else:
                        art = _TYPE_ART[t.type]
                        if art == 0xFF:
                            continue
                        if t.type in (9, 10) and t.timer == 8:
                            art -= 1
                    xb = self.ship_xb[sl]
                    d = (x0 - ((xb >> 1) & 0xFF)) & 0xFF
                    if d >= 32:
                        continue
                    acc |= _col_rowbits(_SHIP_CODES[art], 8 if row >= 8 else 0,
                                        row & 7, d, w)
                else:
                    pair = (y - 96) >> 4
                    lrow = (y - 96) & 15
                    if lrow >= 12:
                        continue
                    off = -73 if pair == 1 else 47
                    u0 = 4 * (off - self.wave_k[pair]) - 16 + self.wc[pair]
                    rel = x0 - u0
                    if rel < 0 or rel >= 320:
                        continue
                    n = 0
                    while rel >= 40:
                        rel -= 40
                        n += 1
                    # the shot's 2 units at shadow >= $90 (FF shape); the
                    # second unit may fall in the next copy's cell 0
                    for j in range(w):
                        u = rel + j
                        nn = n
                        if u >= 40:
                            u -= 40
                            nn += 1
                        if nn >= 8:
                            continue
                        cell = u >> 2
                        if lrow < 8:
                            if cell > 1:
                                continue
                            kind = cell
                        elif cell == 1:
                            kind = 2
                        else:
                            continue
                        if self.mine_dead[pair] & (1 << nn):
                            continue
                        code = _MINE_CODE[kind]
                        acc |= _col_pix(_col_glyph(code & 0x7F, lrow & 7), 0x80,
                                        u & 3)
            out[s] = acc
        return out

    def resync_rng(self):
        self.rng._s = 0x5EED

    def do_start(self):
        # C: init_game + rng reseed, no simulation this frame
        self.flow.init_game()
        self.sm.reset()
        self.cm.reset()
        self.resync_rng()
        self.reset_collision_trackers()

    def scan_once(self, ran):
        if ran[0]:
            return
        ran[0] = True
        # round 3: trackers update at the scan point (ob_track_update after
        # ob_spawn) and the scan consumes the latch precomputed at frame start
        self.update_trackers()
        for i, off in enumerate((0x1C, 0x22, 0x28)):
            base = _WAVE_TEMPL[i] + self.wave_k[i]
            self.disp[0x1F + off] = base & 0xFF
            self.disp[0x20 + off] = (base >> 8) & 0xFF
        pre_shotx = list(self.cm.shot_x)
        self.cm.scan(self.latch, self.sm.slots, self.disp)
        # a new playfield record destroys the mine copies its cell windows
        # cover (gs_wave_dead); mirror of the record path in ob_collision_scan
        for x in range(8):
            y = self.cm.rec_bucket[x]
            if self.cm.rec_life[x] == 0x10 and 3 <= y <= 5:
                pair = y - 3
                delta = ((pre_shotx[x] - 0x20) & 0xFF) >> 2
                w1 = self.wave_k[pair] + delta - 2
                w2 = w1 + (40 if y == 4 else -40)
                off = -73 if pair == 1 else 47
                for n in range(8):
                    c5 = off + 10 * n
                    if (w1 - 1 <= c5 <= w1 + 4) or (w2 - 1 <= c5 <= w2 + 4):
                        self.mine_dead[pair] |= 1 << n

    def step(self, tl):
        flow, cm, sm = self.flow, self.cm, self.sm
        fr = self.frame_no + 1
        ran = [False]
        # immediate console toggles (C applies them this frame)
        if tl[6]:
            self.do_start()
            flow.step(vbi_full=False, start_seen=False)
            self.frame_no += 1
            return
        if tl[7]:
            flow.player_sel ^= 1
        if tl[8]:
            flow.level ^= 1

        # round 3: the C computes the latch at the top of game_frame from the
        # previous displayed frame (play mode only; attract zeroes it)
        if flow.mode == 0:
            self.latch = self.true_latch()
        else:
            self.latch = [0] * 8
        cm.shadow_update()
        sm.step(mode=flow.mode, level=flow.level, timer_sec=flow.t3087,
                vbi_active=True, frame14=fr,
                hit_probe=lambda s: (self.scan_once(ran), False)[1])
        cm.blit()          # one CollisionModel.blit() == one full frame pass
                           # (the original's two $12E3 calls per record live
                           # inside it); the C port mirrors it with two
                           # rec_draw_once() passes per frame
        # player move (4c §7)
        for x in range(flow.player_sel + 1):
            px = flow.px[x]
            stick = (tl[0], tl[1]) if x == 0 else (tl[3], tl[4])
            s = 0x0C
            if stick[0]:
                s = 0x08
            if stick[1]:
                s = 0x04
            if (s & 0x04) == 0 and px > 0x37:
                px -= 1
            if (s & 0x08) == 0 and px < 0xC8:
                px += 1
            flow.px[x] = px
        # fire (4b §3)
        cm.fire(flow.player_sel,
                (bool(tl[2]), bool(tl[5])),
                (flow.px[0], flow.px[1]),
                (bool(flow.qual[0]), bool(flow.qual[1])))
        # decay (4b §4) + sfx (4b §8)
        for _ in range(flow.level + 1):
            cm.decay(fr & 1)
        cm.sfx(fr & 1)
        # boat drift (4c §7)
        if (fr & 0xFF) == 0:
            self.boat[0] = (self.boat[0] + 1) & 0xFF
            self.boat[1] = (self.boat[1] + 1) & 0xFF
            self.boat[2] = (self.boat[2] - 1) & 0xFF
            self.boat[3] = (self.boat[3] - 1) & 0xFF
        # results phase clear (4d §5.7) - shot X bytes
        if flow.t30a6:
            if not flow.qual[0]:
                for i in range(4):
                    cm.shot_x[i] = 0
            if not flow.qual[1]:
                for i in range(4, 8):
                    cm.shot_x[i] = 0
        # timer / round end / music step (4d §5.5-5.7, 4e §7)
        if flow.mode == 0:
            flow.step(vbi_full=True, start_seen=False)
        else:
            cm.sfx_shot = 0
            cm.sfx_boom = 0
            if (fr % 3) == 0:
                self.b2 = (self.b2 + 1) & 0xFF
            flow.step(vbi_full=True, start_seen=False)
        self.frame_no += 1

    # ------------------------------------------------------------- compare
    def snapshot(self):
        flow, cm, sm = self.flow, self.cm, self.sm
        buf = bytearray()
        # sw_st dump order (must match tools/host_parity.c dump_st)
        order = ([0x00, 0x01]
                 + list(range(0x13, 0x1B)) + list(range(0x23, 0x2B))
                 + list(range(0x2B, 0x33)) + list(range(0x3B, 0x3F))
                 + list(range(0x3F, 0x45))
                 + list(range(0x45, 0x5A)) + list(range(0x6A, 0x72))
                 + list(range(0x72, 0x7A)) + [0x7A, 0x7B, 0x84, 0x85]
                 + [0x87, 0x88, 0x89] + [0x8D, 0x8E]
                 + list(range(0x95, 0x9D)) + [0xA5, 0xA6, 0xA8, 0xA9,
                                              0xAE, 0xAF, 0xB0, 0xB1,
                                              0xB2])
        vals = {
            0x00: 1 if self.inited else 0, 0x01: 0,
            0x7A: sm.t307a, 0x7B: sm.t307b,
            0x84: cm.sfx_shot, 0x85: cm.sfx_boom,
            0x87: flow.t3087, 0x88: flow.t3088, 0x89: flow.t3089,
            0x8D: flow.px[0], 0x8E: flow.px[1],
            0xA5: sm.special, 0xA6: flow.t30a6,
            0xA8: flow.qual[0], 0xA9: flow.qual[1],
            0xAE: flow.thr[0], 0xAF: flow.thr[1],
            0xB0: sm.t30b0, 0xB1: sm.t30b1, 0xB2: self.b2,
        }
        for s in range(3):
            sl = sm.slots[s]
            vals[0x45 + s] = sl.occ
            vals[0x48 + s] = sl.type
            vals[0x4B + s] = sl.aux
            vals[0x4E + s] = sl.e4e
            vals[0x51 + s] = sl.dir
            vals[0x54 + s] = sl.ctr
            vals[0x57 + s] = sl.timer
        for s in range(8):
            vals[0x13 + s] = cm.shadow[s]
            vals[0x23 + s] = cm.life[s]
            vals[0x2B + s] = cm.shot_x[s]
            vals[0x6A + s] = cm.rec_bucket[s]
            vals[0x72 + s] = cm.rec_life[s]
        vals[0x3B] = self.boat[0]
        vals[0x3C] = self.boat[1]
        vals[0x3D] = self.boat[2]
        vals[0x3E] = self.boat[3]
        vals[0x3F] = cm.reload[0]
        vals[0x40] = cm.reload[1]
        vals[0x41] = cm.ammo[0]
        vals[0x42] = cm.ammo[1]
        vals[0x43] = cm.cooldown[0]
        vals[0x44] = cm.cooldown[1]
        for s in range(8):
            vals[0x95 + s] = self.latch[s]
        for off in order:
            buf.append(vals.get(off, 0) & 0xFF)
        # sw_os dump order
        os_vals = list(cm.score) + [flow.mode, flow.player_sel,
                                    flow.best[0], flow.best[1], flow.best[2],
                                    flow.cb,
                                    flow.tout & 0xFF, (flow.tout >> 8) & 0xFF,
                                    flow.level, flow.cf]
        for b in os_vals:
            buf.append(b & 0xFF)
        return bytes(buf)


def main():
    tl = build_timeline()
    BUILD.mkdir(parents=True, exist_ok=True)
    tl_path = BUILD / "scenario.txt"
    with open(tl_path, "w") as f:
        f.write(f"{len(tl)}\n")
        for row in tl:
            f.write(" ".join(str(v) for v in row) + "\n")

    exe = BUILD / "host_parity.exe"
    cmd = ["zig", "cc", "-O1", "-I", str(ROOT / "src"),
           str(ROOT / "tools" / "host_parity.c"),
           str(ROOT / "src" / "game.c"),
           str(ROOT / "src" / "game_state.c"),
           str(ROOT / "src" / "objects.c"),
           str(ROOT / "src" / "rng.c"),
           str(ROOT / "src" / "nes" / "gfx_display_collide.c"),
           "-o", str(exe)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout)
        print(r.stderr)
        print("FAIL: zig cc build")
        return 1

    r = subprocess.run([str(exe), str(tl_path), "dump"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr)
        print("FAIL: host_parity run")
        return 1
    lines = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]

    # reference run
    ref = Reference()
    ref.inited = 0
    ref.boat = [0x40, 0x48, 0xC0, 0xC8]
    ref.disp = bytearray(256)
    ref.disp[0x1F] = 0x00
    ref.disp[0x20] = 0x60
    ref.frame_no = 0
    ref.inited = 1                      # boot runs INIT_ATTRACT -> $3000=1
    refB = []
    for i in range(len(tl)):
        ref.step(tl[i])
        refB.append(ref.snapshot().hex().upper())

    fails = 0
    for i, (got, want) in enumerate(zip(lines, refB)):
        if got != want:
            fails += 1
            if fails <= 5:
                d = [j for j in range(min(len(got), len(want)))
                     if got[j] != want[j]]
                print(f"frame {i}: {len(d)} byte(s) differ; first offsets "
                      + ", ".join(f"{j:02X}" for j in d[:12]))
                for j in d[:12]:
                    print(f"   off {j:02X}: got {got[j*2:j*2+2]} want "
                          f"{want[j*2:j*2+2]}")
    print(f"parity: {len(tl)} frames, {fails} mismatching frame(s)")
    if fails:
        print("HOST PARITY FAIL")
        return 1
    print("HOST PARITY PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())