import sys
from pathlib import Path
sys.path.insert(0, 'tools')
from analyse_display import reconstruct
import atari_dlkit as K

d, regions = reconstruct(Path('tests/data/atari_trace_play_idle.json'), 1)
live = K.build_row_table(regions['disp'])
seq = K.row_lms_sequence(live)
scr = regions['scr']
for vis in (20, 21, 22, 23):
    src = (vis + 1) % 27
    lms = seq[src]
    off = lms - 0x2500
    print(f'=== vis row {vis} (dl {src}) LMS ${lms:04X} ===')
    for ly in range(8):
        b0 = off + ly * 40
        line = scr[b0:b0 + 40]
        nz = sum(1 for v in line if v)
        # show as hex, mark nonzero
        s = ' '.join(f'{v:02X}' for v in line)
        print(f'  scanline {ly}: nonzero={nz:2}  {s}')