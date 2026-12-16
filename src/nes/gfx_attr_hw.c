/* Seawolf II NES port - hardware attribute table captured from Stage 4.
 *
 * Provenance (2026-12-16): read back from Mesen ($23C0-$23FF via
 * NesNametableRam) while the Stage 4 GBDK path had the title scene and the
 * play scene displayed; both scenes produced the identical 64 bytes below.
 * GBDK's set_bkg_attributes_nes16x16(0, 0, 16, 15, attr) maps the
 * generator's 16-wide x 15-tall cell grid (gd_*_attr, 240 bytes) to the
 * hardware attribute table in a way that is not a plain row/column copy
 * (its nes16x16 packing collapses part of the grid), so the Stage 5 upload
 * engine reproduces the captured hardware state byte-for-byte instead of
 * re-deriving it from the generator grid.
 *
 * Refresh procedure if the scene generator or its palette mapping changes:
 * load an old (Stage 4) build, display each scene, read $23C0-$23FF in
 * Mesen and update this table.  Verified against the Stage 4 build on
 * 2026-12-16 (title and play identical).
 */
const unsigned char gd_attr_hw[64] = {
    /* attribute rows 0-5 covering NT tile rows 0..23: palette 1 */
    0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55,
    0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55,
    0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55,
    0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55,
    0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55,
    0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55, 0x55,
    /* attribute rows 6-7 covering NT tile rows 24..31: palette 0 */
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00
};