#pragma once
#include <stdint.h>
#ifdef _WIN32
# ifdef BFX_EXPORTS
#  define BFX_API __declspec(dllexport)
# else
#  define BFX_API __declspec(dllimport)
# endif
#else
# define BFX_API __attribute__((visibility("default")))
#endif

// C ABI v1. One processing owner/thread per engine; configure between blocks.
// No thread-safe calls on one handle, no allocation/blocking during process.
// Audio: interleaved IEEE float, 1 or 2 channels, 8000-192000 Hz.
#ifdef __cplusplus
extern "C" {
#endif
enum { BFX_ABI = 1, BFX_BANDS = 10, BFX_HEADROOM = 1, BFX_BYPASS = 2, BFX_COMPRESS = 4 };
typedef struct BfxParams {
    uint32_t size, flags;
    float gain[BFX_BANDS], freq[BFX_BANDS], q[BFX_BANDS];
    float bass, clarity, preamp, master, width, balance; // dB, %, %
    float threshold, ratio, attack_ms, release_ms, ceiling; // compressor; dBFS limiter
} BfxParams;
typedef struct BfxMeters {
    float peak_l, peak_r, rms_l, rms_r, limiter_db, compressor_db;
    uint32_t invalid_samples, frames;
} BfxMeters;

BFX_API uint32_t bfx_abi(void);
BFX_API void bfx_defaults(BfxParams* p);
BFX_API void* bfx_create(uint32_t rate, uint32_t channels);
BFX_API void bfx_destroy(void* h);
// immediate is accepted only before the first nonempty process call.
BFX_API int bfx_configure(void* h, const BfxParams* p, int immediate);
BFX_API int bfx_process(void* h, float* samples, uint32_t frames, BfxMeters* meters);
BFX_API uint32_t bfx_latency(void* h);
// Response is linear filters + preamp - estimated trim; excludes master/dynamics.
BFX_API int bfx_response(const BfxParams* p, uint32_t rate, const float* hz,
                         float* db, uint32_t count, float* trim_db);

// WASAPI render only: open/write/padding/close must be same thread.
// Return null on open error, write returns frames accepted (0 timeout, -1 error).
// Does not change devices, registry, capture anything, or use exclusive mode.
BFX_API void* bfx_audio_open(uint32_t rate, uint32_t channels, int32_t* error);
BFX_API int bfx_audio_write(void* h, const float* samples, uint32_t frames, uint32_t timeout_ms);
BFX_API int bfx_audio_padding(void* h);
BFX_API int32_t bfx_audio_error(void* h);
BFX_API void bfx_audio_close(void* h);
#ifdef __cplusplus
}
#endif
