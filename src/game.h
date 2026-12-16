/* Seawolf II NES port - shared game skeleton forwarding header.
 *
 * Stage 4: everything lives in src/game_logic.h (platform-neutral state +
 * prototypes).  This header is kept so main.c's include order stays valid;
 * it must NOT include platform.h/SDK headers (GBDK sdcpp quirk, see
 * info/GBDK_BUILD_NOTES.md).
 */
#ifndef SEAWOLF_GAME_H
#define SEAWOLF_GAME_H

#include "game_logic.h"

#endif /* SEAWOLF_GAME_H */