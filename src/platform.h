/* Seawolf II NES port - platform selection header.
 *
 * Shared source files include THIS header and never <nes/nes.h> or
 * <gb/gb.h> directly (AGENTS.md rule).  It pulls in the SDK header for the
 * target selected by the compiler and declares the small platform API that
 * src/<target>/ implements.
 */
#ifndef PLATFORM_H
#define PLATFORM_H

#if defined(__SDCC_mos6502)              /* NES: lcc -mmos6502:nes */
  #include <nes/nes.h>
#elif defined(__SDCC_sm83)               /* Game Boy / GBC: lcc -msm83:gb */
  #include <gb/gb.h>
#else
  #error "unsupported target: build with lcc -mmos6502:nes (NES) or -msm83:gb (GB/GBC)"
#endif

/* Implemented per target in src/<target>/: bring the platform up and show the
 * first screen.  Called once from main() before the frame loop. */
void platform_boot(void);

/* Per-target per-frame hook (display/OAM streaming).  Called from the shared
 * frame loop after game_frame(); a no-op on targets without one. */
void platform_frame(void);

#endif /* PLATFORM_H */