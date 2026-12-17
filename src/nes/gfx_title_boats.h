#ifndef GFX_TITLE_BOATS_H
#define GFX_TITLE_BOATS_H
#define GD_TBOAT_N 3
#define GD_TBOAT_SPRITES 38
#define GD_TBOAT_BOAT_TILES 19
#define GD_TBOAT_TILES 33
#define GD_TBOAT_PAL 2       /* raw OAM palette bits (sprite palette 2) */
#define GD_TBOAT_PROPS 0x02  /* front priority, palette 2 */
extern const unsigned char gd_tboat_chr[528];
extern const unsigned char gd_tboat_pal[4];
extern const unsigned char gd_tboat_desc[114];
extern const unsigned char gd_tboat_first[3];
extern const unsigned char gd_tboat_count[3];
extern const unsigned char gd_tboat_x0[3];
extern const unsigned char gd_tboat_y0[3];
extern const unsigned char gd_tboat_artmin[3];
extern const unsigned char gd_tboat_artmax[3];
#define GD_TSUB_SPRITES 14
#define GD_TSUB_TILES 14
extern const unsigned char gd_tsub_desc[42];
extern const unsigned char gd_tsub_x0[1];
extern const unsigned char gd_tsub_y0[1];
#endif
