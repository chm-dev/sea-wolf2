import sys
sys.path.insert(0, r'C:\dev\AI\!ATARI_PORTS\sea-wolf2\tools')
import atari_live as al
a = al.connect(r'C:\Users\chm2\AppData\Local\Temp\altirra-bridge-13816.token')
# read the title screen now: - & - and  area (GTIA COLPM shadows)
print('303B:', a.peek(0x303B, 4).hex(), '302F:', a.peek(0x302F, 4).hex())
print('1F6A:', a.peek(0x1F6A, 8).hex())
# check the PMG base and player graphics addresses: PMBASE (ANTIC DMACTL/PMBASE )
print('PMBASE:', hex(a.peek(0xD407,1)[0]))
# try the GTIA 'player vertical positions' ? not exposed; skip.
a.close()
