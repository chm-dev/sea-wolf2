#!/usr/bin/env python3
"""atari_xref.py — Seawolf II static analysis: recursive-descent code discovery,
region classification and operand cross-references over the relocated image
$0400-$3BFF (assets/atari/extracted/mem_0400_3BFF.bin).

Entry seeds: the post-relocation entry $0600, the deferred VBI $0965 (installed
via VVBLKD $0224), and the DLI handler addresses observed in the Stage-0 trace
(docs/FEASIBILITY.md section 2). Hardware entries are Seeds because DLI/VBI
dispatch is indirect (VDSLST/vectors), not a static JSR.

Usage:
  python -I tools/atari_xref.py report        # coverage + gaps + summary
  python -I tools/atari_xref.py listing       # full annotated listing to stdout
  python -I tools/atari_xref.py xref          # operand usage tables (ZP/OS/state)
"""
import sys
from pathlib import Path

BASE = 0x0400
IMG = Path('assets/atari/extracted/mem_0400_3BFF.bin')
END = 0x3C00

sys.path.insert(0, str(Path(__file__).parent))
from dis6502 import OPS, SIZE, fmt  # noqa: E402

# Hardware-driven entry points (VBI / DLI dispatch), see module docstring.
SEEDS = {
    0x0600: 'entry after relocator (XEX $6380 relocations JMP $0600)',
    0x0965: 'deferred VBI (VVBLKD $0224 <- set at $0773)',
    0x13F0: 'DLI band 1 (VDSLST set at $0967)',
    0x140C: 'DLI band 2',
    0x1428: 'DLI band 3',
    0x1453: 'DLI band 4',
    0x14A7: 'DLI band 5 (VDSLST at boot per recon)',
    0x14C9: 'DLI band (attract variant)',
    0x14EB: 'DLI band 10',
    0x1505: 'DLI band 11',
    0x1522: 'DLI band 13',
    0x153F: 'DLI band 6',
    0x1573: 'DLI band 9',
}


def load():
    d = IMG.read_bytes()
    assert len(d) == END - BASE, len(d)
    return d


def trace(d):
    """Recursive descent. Returns code={pc:(size,mn,mode,val)}, callers={tgt:[pcs]},
    targets=set, unresolved=[(pc,kind,val)]."""
    code = {}
    callers = {}
    targets = set()
    unresolved = []
    work = list(SEEDS)
    seen_work = set()
    while work:
        pc = work.pop()
        while BASE <= pc < END and pc not in code:
            o = pc - BASE
            op = d[o]
            if op not in OPS:
                unresolved.append((pc, 'illegal-opcode', op))
                break
            mn, mode = OPS[op]
            n = SIZE[mode]
            if o + n > len(d):
                unresolved.append((pc, 'truncated', op))
                break
            raw = d[o:o + n]
            v = raw[1] if n == 2 else (raw[1] | raw[2] << 8 if n == 3 else 0)
            code[pc] = (n, mn, mode, v)
            if mode == 'rel':
                t = (pc + 2 + (v - 256 if v > 127 else v)) & 0xFFFF
                targets.add(t)
                if t not in seen_work:
                    seen_work.add(t)
                    work.append(t)
            elif mn == 'JSR':
                callers.setdefault(v, []).append(pc)
                targets.add(v)
                if v not in seen_work:
                    seen_work.add(v)
                    work.append(v)
            elif mn == 'JMP' and mode == 'abs':
                targets.add(v)
                if v not in seen_work:
                    seen_work.add(v)
                    work.append(v)
                break  # tail jump: do not fall through
            elif mn == 'JMP':
                unresolved.append((pc, 'jmp-indirect', v))
                break
            elif mn in ('RTS', 'RTI', 'BRK'):
                break
            pc += n
    return code, callers, targets, unresolved


def gaps(code):
    """Maximal runs of non-code bytes."""
    out = []
    pc = BASE
    while pc < END:
        if pc not in code:
            s = pc
            while pc < END and pc not in code:
                pc += 1
            out.append((s, pc - 1))
        else:
            pc += 1
    return out


def collect_operands(code, d):
    """Yield (pc, mn, mode, operand_addr, is_write) for memory operands."""
    WRITES = {'STA', 'STX', 'STY', 'INC', 'DEC', 'ASL', 'LSR', 'ROL', 'ROR'}
    for pc, (n, mn, mode, v) in sorted(code.items()):
        if mode in ('zp', 'zpx', 'zpy', 'abs', 'abx', 'aby', 'inx', 'iny'):
            if mode == 'zpx':
                a = v  # X-displaced; recorded as base for now
            elif mode == 'zpy':
                a = v
            elif mode in ('inx', 'iny'):
                a = None
            else:
                a = v
            Yielded = (pc, mn, mode, a, mn in WRITES)
            yield Yielded


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else 'report'
    d = load()
    code, callers, targets, unresolved = trace(d)
    covered = sum(n for n, *_ in code.values())
    if what == 'report':
        print(f'instructions: {len(code)}  code bytes: {covered}/{END-BASE} '
              f'({100*covered/(END-BASE):.1f}%)  JSR targets: {len(callers)}')
        print(f'unresolved control transfers: {len(unresolved)}')
        for pc, kind, v in unresolved[:40]:
            print(f'  ${pc:04X}: {kind} {v:#04x}')
        g = gaps(code)
        print(f'\ngaps (non-code runs): {len(g)}')
        big = [x for x in g if x[1] - x[0] >= 16]
        print(f'  runs >= 16 bytes: {len(big)}')
        for a, b in big:
            print(f'  ${a:04X}-${b:04X} ({b-a+1})')
        # seeds reached?
        for s in SEEDS:
            if s not in code:
                print(f'  WARNING: seed ${s:04X} not decoded as code!')
    elif what == 'listing':
        pc = BASE
        while pc < END:
            if pc in code:
                n, mn, mode, v = code[pc]
                raw = d[pc-BASE:pc-BASE+n]
                tag = ''
                if pc in SEEDS:
                    tag = ' ; SEED ' + SEEDS[pc]
                elif pc in callers:
                    tag = f' ; JSR from {",".join(f"${c:04X}" for c in callers[pc])}'
                print(f'{pc:04X}  {" ".join(f"{b:02X}" for b in raw):<9} {mn} {fmt(mode, v, pc)}{tag}')
                pc += n
            else:
                j = pc
                while j < END and j not in code and j - pc < 32:
                    j += 1
                print(f'{pc:04X}  .byte ' + ','.join(f'${x:02X}' for x in d[pc-BASE:j-BASE]))
                pc = j
    elif what == 'xref':
        # usage of zero page, OS area, and $3000-$30B2
        zp, osarea, state = {}, {}, {}
        for pc, mn, mode, a, wr in collect_operands(code, d):
            if a is None:
                continue
            def add(tbl, key):
                tbl.setdefault(key, {'r': [], 'w': []})['w' if wr else 'r'].append(pc)
            if a < 0x100:
                add(zp, a)
            elif a < 0x400:
                add(osarea, a)
            elif 0x3000 <= a <= 0x30FF:
                add(state, a)
        def dump(tbl, name, lo, hi):
            print(f'== {name} ==')
            for a in sorted(tbl):
                e = tbl[a]
                rs = ' '.join(f'{p:04X}' for p in e['r'][:8])
                ws = ' '.join(f'{p:04X}' for p in e['w'][:8])
                print(f'${a:04X} R:[{rs}] W:[{ws}]')
        dump(zp, 'ZERO PAGE $00-$FF', 0, 0xFF)
        dump(osarea, 'OS AREA $200-$3FF', 0x200, 0x3FF)
        dump(state, 'STATE $3000-$30FF', 0x3000, 0x30FF)
    else:
        print(__doc__)


if __name__ == '__main__':
    main()