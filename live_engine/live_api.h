#pragma once
#include <stdint.h>
#include <wchar.h>
#include "blackfx.h"

// Development transport for the future signed ROOT\BLACKFX_AUDIO driver.
// Not connected to the public app. Never changes Windows endpoint defaults.
// One owning thread for every call. Requires two different render endpoints,
// and the source PnP parent chain must advertise the exact BlackFX HWID/service.
#ifdef __cplusplus
extern "C" {
#endif
enum { BFX_LIVE_ABI = 2 };
typedef struct BfxLiveStats {
    // Initialize to sizeof(BfxLiveStats); older layouts are rejected.
    uint32_t size;
    BfxMeters dsp;
    uint32_t queued_frames;
    uint32_t target_frames;
    uint64_t discarded_frames;
    uint64_t underruns;
    uint64_t discontinuities;
    float clock_ratio;
    int32_t last_hresult;
    // Cumulative stream counts, not proof of audible sound at the speaker.
    uint64_t captured_frames, silent_capture_frames, rendered_frames;
    float input_peak_l, input_peak_r, input_rms_l, input_rms_r;
} BfxLiveStats;
BFX_API uint32_t bfx_live_abi(void);
BFX_API void* bfx_live_open(const wchar_t* source_endpoint,const wchar_t* sink_endpoint,int32_t* error);
BFX_API int bfx_live_update(void* live,const BfxParams* params);
BFX_API int bfx_live_pump(void* live,uint32_t timeout_ms,BfxLiveStats* stats);
BFX_API void bfx_live_close(void* live);
#ifdef __cplusplus
}
#endif
