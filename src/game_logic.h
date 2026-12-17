/* Seawolf II NES port - shared game-state layout and logic prototypes.
 *
 * Stage 4.  D3 (PORTING_PLAN): the Atari state layout and timing stay the
 * language of the logic - the whole $3000-$30B2 block and the $04C0-$04CF
 * OS bytes are mirrored byte-for-byte in flat arrays (sw_st / sw_os) and the
 * ported routines read/write those offsets exactly like the 6502 original
 * (docs/atari_models.md 4a-4e are the reference models).  This header is
 * platform-neutral: no SDK includes, so the same files compile for the NES
 * (gbdk) and for the host parity harness (zig cc).
 *
 * No <stdint.h> here (GBDK sdcpp quirk, info/GBDK_BUILD_NOTES.md): plain
 * `unsigned char` / `unsigned int` only.  32-bit RNG state uses
 * `unsigned long` masked to 32 bits (see src/rng.c).
 */
#ifndef SEAWOLF_GAME_LOGIC_H
#define SEAWOLF_GAME_LOGIC_H

/* ---- mirrored Atari state block: sw_st[i] == Atari $3000+i ---- */
#define ST_LEN            0xB3          /* $3000-$30B2 */
#define ST_INITFLAG       0x00          /* $3000 */
#define ST_STARTSCR       0x01          /* $3001 (START scratch) */
#define ST_HSCROL0        0x08          /* $3008..$3010 row fine counters */
#define ST_SHADOW         0x13          /* $3013..$301A shot-life shadow  */
#define ST_LIFE           0x23          /* $3023..$302A shot life         */
#define ST_SHOTX          0x2B          /* $302B..$3032 shot X            */
#define ST_BOATX          0x3B          /* $303B..$303E surface boat X    */
#define ST_RELOAD         0x3F          /* $303F/$3040 reload lock        */
#define ST_AMMO           0x41          /* $3041/$3042 magazine ammo      */
#define ST_COOLDOWN       0x43          /* $3043/$3044 fire cooldown      */
#define ST_T_OCC          0x45          /* $3045..$3047 target occupied   */
#define ST_T_TYPE         0x48          /* $3048..$304A target type       */
#define ST_T_AUX          0x4B          /* $304B..$304D move-phase aux    */
#define ST_T_E4E          0x4E          /* $304E..$3050 move period       */
#define ST_T_DIR          0x51          /* $3051..$3053 direction byte    */
#define ST_T_CTR          0x54          /* $3054..$3056 move counter      */
#define ST_T_TIM          0x57          /* $3057..$3059 explosion timer   */
#define ST_REC_PTRLO      0x5A          /* $305A..$3061 record ptr low    */
#define ST_REC_PTRHI      0x62          /* $3062..$3069 record ptr high   */
#define ST_REC_BKT        0x6A          /* $306A..$3071 explosion bucket  */
#define ST_REC_LIFE       0x72          /* $3072..$3079 explosion life    */
#define ST_PRES_TOGGLE    0x7A          /* $307A presentation toggle      */
#define ST_PRES_PHASE     0x7B          /* $307B demo-scroll phase        */
#define ST_SFX_SHOT       0x84          /* $3084 shot SFX counter         */
#define ST_SFX_BOOM       0x85          /* $3085 explosion SFX counter    */
#define ST_TIMER          0x87          /* $3087 BCD seconds left         */
#define ST_TIMER_DIV      0x88          /* $3088 0-59 frame divider       */
#define ST_ELAPSED        0x89          /* $3089 play-seconds counter     */
#define ST_PX0            0x8D          /* $308D player 0 X               */
#define ST_PX1            0x8E          /* $308E player 1 X               */
#define ST_LATCH          0x95          /* $3095..$309C collision latch   */
#define ST_BANNER         0xA5          /* $30A5 type-7 banner timer      */
#define ST_ROUNDS         0xA6          /* $30A6 rounds-expired counter   */
#define ST_QUAL0          0xA8          /* $30A8/$30A9 qualified flags    */
#define ST_THR_LO         0xAE          /* $30AE/$30AF bonus threshold    */

/* ---- mirrored OS bytes: sw_os[i] == Atari $04C0+i ---- */
#define OS_LEN            0x10
#define OS_SCORE          0x00          /* $04C0..$04C5 interleaved BCD   */
#define OS_MODE           0x06          /* $04C6  1=attract 0=play        */
#define OS_PLAYER         0x07          /* $04C7  last-player index       */
#define OS_BEST           0x08          /* $04C8..$04CA best (lo/mid/hi)  */
#define OS_TOUT_LO        0x0C          /* $04CC/$04CD attract timeout    */
#define OS_LEVEL          0x0E          /* $04CE  0=ADMIRAL 1=ENSIGN      */

/* ---- game constants (validator-checked tables) ---- */
extern const unsigned char sw_score_table[8];   /* $11D5 hit values      */
extern const unsigned char sw_type_delay[8];    /* $15DD TYPE_DELAY      */
extern const unsigned char sw_type_dir[8];      /* $15E7 TYPE_DIR        */
extern const unsigned char sw_bucket[6];        /* $1F5A row bands       */

#define LIFE_INIT         0xAC          /* $0E94 shot life at fire        */
#define COOLDOWN_INIT     0x20          /* $0E6B                          */
#define RELOAD_LOCK       0x98          /* $0E7D                          */
#define SFX_SHOT_INIT     0x1F          /* $0E99                          */
#define SFX_BOOM_INIT     0x20          /* $0D73                          */
#define DESPAWN_CTR       0xC0          /* $0B04 natural despawn counter  */
#define TYPE_HIT          0x08          /* $0D60 hit animation start      */
#define TYPE_BANG         0x0B          /* $0DE8 explosion despawn        */
#define SCAN_GUARD        0x9E          /* $0CD7 shot-too-young guard     */
#define TIMER_INIT        0x99          /* $076A round timer              */
#define TIMER_DIV         0x3C          /* $102D divider wrap             */
#define BONUS_STEP        0x45          /* $10A0 threshold step           */
#define THRESH_BASE       0x05          /* $1092 threshold base           */
#define TIMEOUT_INIT      0x8F00        /* $0607 attract timeout          */
#define INIT_PX0          0x60          /* $06BC player 0 X init          */
#define INIT_PX1          0xA0          /* $06C3 player 1 X init          */
#define XCLAMP_LO         0x37          /* $0E12 left clamp               */
#define XCLAMP_HI         0xC8          /* $0E22 right clamp              */

/* state arrays (defined in src/game_state.c) */
extern unsigned char sw_st[ST_LEN];
extern unsigned char sw_os[OS_LEN];
extern unsigned char gs_msg;         /* bonus-message row latch (Stage 5)  */

/* shared input snapshot (filled by the platform each frame) */
typedef struct {
    unsigned char left, right, fire;    /* pad axes/buttons               */
} game_stick_t;
extern game_stick_t game_stick[2];      /* [0]=player 0 pad, [1]=player 1 */
extern unsigned char game_start_edge;   /* pad0 START pressed this frame  */
extern unsigned char game_select_edge;  /* pad0 SELECT pressed this frame */
extern unsigned char game_option_edge;  /* pad0 B (OPTION) this frame     */

/* per-platform hooks (NES: src/nes/, host parity harness: tools/) */
void game_input_sample(void);           /* refresh game_stick/edges     */
void game_render(void);                 /* draw current state           */
void game_latch_compute(void);          /* round 3: fill sw_st[$3095-$309C]
                                         * from the previous displayed frame
                                         * (NES: bank-1 po_collide_latch) */

/* src/rng.c - G3 equivalent generator (call-site odds preserved) */
void rng_seed(unsigned long seed);
unsigned char rng_byte(void);           /* one uniform byte (S1..S4)     */

/* src/game_state.c - INIT chain + round-end + timer (flow model 4d) */
void gs_init_attract(void);
void gs_init_game(void);
void gs_timer_tick(void);               /* $1022 block, mode 0 only      */
void gs_round_end_check(void);          /* $1044 block at expiry         */
void gs_results_phase(void);            /* $112C shot-X clear phase      */

/* src/objects.c - spawn/move/collision/shots (models 4a/4b/4c) */
void ob_init_clear(void);               /* INIT_SHARED block clear       */
void ob_banner_tick(void);              /* $30A5 countdown               */
void ob_move(void);                     /* $0AD7 move/despawn, slots 2-0 */
void ob_presentation(unsigned char frame14, unsigned char mode,
                     unsigned char level);   /* $0B19 gate + block       */
void ob_spawn(unsigned char mode, unsigned char timer_sec);  /* $0C00    */
/* round 3: true GTIA P/M-vs-playfield collision (docs/PLAY_COLLISION_SPEC.md) */
void ob_track_reset(void);              /* INIT: xb/wave-k/dead masks    */
extern const unsigned int sw_wave_templ[3];   /* wave-row top LMS templates */
void ob_collision_scan(void);           /* $0CC7 scan (true latch)       */
void ob_records_blit(void);             /* $0D7E/$12E3 x2 per frame      */
extern int gs_ship_xb[3];               /* target art box x (Atari px)   */
extern signed char gs_wave_k[3];        /* wave row LMS - template       */
extern unsigned char gs_wave_dead[3];   /* bit n: mine copy n destroyed  */
extern unsigned char gs_rec_active;     /* bit x: record slot x live      */
extern unsigned char gs_ship_dirty;     /* display: target art dirty      */
void ob_explosion_timers(void);         /* $0DC6                         */
void ob_players_move(void);             /* $0E06 stick, clamps $37/$C8   */
void ob_fire(void);                     /* $0E40                         */
void ob_decay(unsigned char level, unsigned char parity_odd);  /* $0EAD */
void ob_sfx_tick(unsigned char parity_odd);  /* $0EE9                    */
void ob_boat_drift(unsigned char frame14);   /* $11BE every 256 frames   */
void ob_sound_presence(void);           /* 4e ch3/ch4 state flags        */
extern unsigned char gs_sound_ch3;      /* type 5/6 present (ch3 noise)  */
extern unsigned char gs_sound_ch4;      /* slot-1 type 7 present (ch4)   */

/* src/game.c - frame orchestration */
extern volatile unsigned int game_frames;
void game_init(void);
void game_frame(void);

#endif /* SEAWOLF_GAME_LOGIC_H */