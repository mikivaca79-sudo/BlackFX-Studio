#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

namespace blackfx {
// Actual input signal (after transport/resampling, before DSP), independent
// of the calculated EQ curve. No allocations, I/O or logging of samples.
struct SignalMeter {
    float peak_l=0,peak_r=0,rms_l=0,rms_r=0;
    static SignalMeter stereo(const float* data,unsigned frames) noexcept {
        SignalMeter m;
        if(!data||!frames)return m;
        double sum_l=0,sum_r=0;
        for(unsigned i=0;i<frames;++i){
            const float l=std::isfinite(data[2u*i])?data[2u*i]:0.f;
            const float r=std::isfinite(data[2u*i+1])?data[2u*i+1]:0.f;
            m.peak_l=std::max(m.peak_l,std::abs(l));m.peak_r=std::max(m.peak_r,std::abs(r));
            sum_l+=double(l)*l;sum_r+=double(r)*r;
        }
        m.rms_l=float(std::sqrt(sum_l/frames));m.rms_r=float(std::sqrt(sum_r/frames));
        return m;
    }
};
}
