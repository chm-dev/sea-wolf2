import re
src = open(r"C:\dev\AI\!ATARI_PORTS\sea-wolf2\src\nes\gfx_display_title.c", encoding="utf-8").read()
m = re.search(r"gd_title_pal\[16\] = \{([^}]*)\}", src); pal = [int(x) for x in m.group(1).split(",")]
print("title pal", pal)
m2 = re.search(r"gd_title_map\[960\] = \{([^}]*)\}", src); nm = [int(x) for x in m2.group(1).split(",")]
print("row 26 map:", nm[26*32:27*32])
print("row 25 map:", nm[25*32:26*32])
