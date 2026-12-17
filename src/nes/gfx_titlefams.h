#ifndef GFX_TITLEFAMS_H
#define GFX_TITLEFAMS_H
#define GD_TF_TILES 44
#define GD_TF_DESC_STRIDE 42
#define GD_TF_FRAMES 4400
#define GD_TF_MOTION_BYTES 1100
#define GD_TF_JUMPS 19
extern const unsigned char gd_tf_chr[GD_TF_TILES * 16];
extern const unsigned char gd_tf_count[3][3];
extern const unsigned char gd_tf_artmin[3][3];
extern const unsigned char gd_tf_artmax[3][3];
extern const unsigned char gd_tf_desc[3][3][GD_TF_DESC_STRIDE];
extern const unsigned char gd_tf_motion[3][GD_TF_MOTION_BYTES];
extern const unsigned int gd_tf_jmp_frame[];
extern const unsigned char gd_tf_jmp_pf[];
extern const int gd_tf_jmp_delta[];
#endif
