import sys
from pathlib import Path
sys.path.insert(0, 'tools')
from analyse_display import reconstruct
import atari_dlkit as K

d, regions = reconstruct(Path('tests/data/atari_trace_play_idle.json'), 1)
live = K.build_row_table(regions['disp'])
seq = K.row_lms_sequence(live)
scr = regions['scr']
print('vis dl kind   LMS   nonzero(320B)')
for vis in range(27):
    src = (vis + 1) % 27
    kind = live[src]['kind']
    lms = seq[src]
    nz = '-'
    if lms is not None and 0x2500 <= lms < 0x3000:
        off = lms - 0x2500
        row = scr[off:off + 320]
        nz = sum(1 for v in row if v)
    lms_s = ('$%04X' % lms) if lms is not None else '----'
    print(f'{vis:2} {src:2} {kind:6} {lms_s:>6}  {nz}')