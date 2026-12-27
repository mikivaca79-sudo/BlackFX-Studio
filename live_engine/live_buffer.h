#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

// Single-owner audio-thread FIFO for 48 kHz stereo. No heap growth in push/pull.
// The source and physical device have different clocks. Small interpolation
// changes maintain a bounded target fill; no blocking or unbounded latency.
namespace blackfx {
class LiveBuffer {
    struct Frame { float l=0,r=0; };
    std::vector<Frame> data_;
    unsigned head_=0,size_=0,target_;
    uint64_t dropped_=0,underruns_=0,discontinuities_=0;
    bool ready_=false;
    double phase_=0,ratio_=1;
    unsigned fade_=0;
    Frame last_{};
    Frame frame(unsigned offset) const noexcept {return data_[(head_+offset)%data_.size()];}
    void discard(unsigned n) noexcept {n=std::min(n,size_);head_=unsigned((head_+n)%data_.size());size_-=n;}
    static float finite(float x) noexcept {return std::isfinite(x)?std::clamp(x,-8.0f,8.0f):0.f;}
public:
    explicit LiveBuffer(unsigned capacity=8192,unsigned target=1440):
       data_(std::max(8u,capacity)),target_(std::clamp(target,2u,unsigned(data_.size())-2)){}
    unsigned fill() const noexcept {return size_;}
    unsigned capacity() const noexcept {return unsigned(data_.size());}
    unsigned target() const noexcept {return target_;}
    uint64_t dropped() const noexcept {return dropped_;}
    uint64_t underruns() const noexcept {return underruns_;}
    uint64_t discontinuities() const noexcept {return discontinuities_;}
    double ratio() const noexcept {return ratio_;}
    void reset() noexcept {
        size_=head_=0;phase_=0;ratio_=1;ready_=false;fade_=0;last_={};discontinuities_++;
    }
    void push(const float* interleaved,unsigned frames) noexcept {
        // If over capacity, discard oldest and retain newest samples. This
        // keeps latency bounded during a stall; report all discarded frames.
        if(frames>=capacity()){
            unsigned skip=frames-capacity();
            dropped_+=size_+skip;head_=size_=0;phase_=0;ready_=false;fade_=0;
            if(interleaved)interleaved+=size_t(skip)*2;
            frames=capacity();
        }else if(size_+frames>capacity()){
            unsigned loss=size_+frames-capacity();
            discard(loss);dropped_+=loss;phase_=0;ready_=false;fade_=0;
        }
        for(unsigned i=0;i<frames;i++){
            Frame f{};
            if(interleaved){f.l=finite(interleaved[i*2]);f.r=finite(interleaved[i*2+1]);}
            data_[(head_+size_)%data_.size()]=f;size_++;
        }
    }
    void pull(float* out,unsigned frames) noexcept {
        // Correct modest clock drift gradually, at most 2000 ppm. The resampler
        // is linear for this engineering prototype, not a calibrated SRC.
        const double error=(double(size_)-target_)/target_;
        const double command=std::clamp(1.0+error*.001,0.998,1.002);
        ratio_+=.06*(command-ratio_);
        if(!ready_&&size_>=target_){ready_=true;fade_=0;phase_=0;}
        for(unsigned i=0;i<frames;i++){
            Frame f{};
            if(ready_&&size_>=3){
                auto a=frame(0),b=frame(1);
                f.l=float(a.l+(b.l-a.l)*phase_);f.r=float(a.r+(b.r-a.r)*phase_);
                phase_+=ratio_;
                const auto n=unsigned(phase_);phase_-=n;discard(n);
                // Short fade-in on a new/primed stream.
                if(fade_<240)++fade_;
                const float t=float(fade_)/240.f;f.l*=t;f.r*=t;
            }else{
                if(ready_){ready_=false;phase_=0;fade_=0;discard(size_);underruns_++;}
                // Bounded fade of last output on starvation.
                f.l=last_.l*.96f;f.r=last_.r*.96f;
                if(std::abs(f.l)<1e-6f)f.l=0;
                if(std::abs(f.r)<1e-6f)f.r=0;
            }
            out[2*i]=f.l;out[2*i+1]=f.r;last_=f;
        }
    }
};
}
