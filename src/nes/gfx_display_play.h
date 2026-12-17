#ifndef GFX_DISPLAY_PLAY_H
#define GFX_DISPLAY_PLAY_H
#define GD_PLAY_CHR_TILES 127
#define GD_PLAY_GT_BASE 53
extern const unsigned char gd_play_chr[];
extern const unsigned char gd_play_map[];
extern const unsigned char gd_play_attr[];
extern const unsigned char gd_play_pal[16];
#define GD_PLAY_SCROLL_VARIANTS 4
extern const unsigned char gd_play_scroll[128];
#define GD_PLAY_OAM_N 4
extern const unsigned char gd_play_oam[16];
#define GD_PLAY_BANNER_ROW0 19
#define GD_PLAY_BANNER_COL0 9
#define GD_PLAY_BANNER_NCOL 15
#define GD_PLAY_BANNER_N 30
extern const unsigned char gd_play_banner_map[30];
extern const unsigned char gd_play_banner_restore[30];
#endif
