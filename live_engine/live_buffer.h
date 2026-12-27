#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

// Single audio-thread owner. Allocate once before starting WASAPI.
// target_ is the reserve *after* a render request, not the priming threshold.
namespace blackfx {
class LiveBuffer {
    struct Frame { float l=0,r=0; };
    std::vector<Frame> data_;
    unsigned head_=0,size_=0,target_;
    uint64_t dropped_=0,underruns_=0,discontinuities_=0;
    bool ready_=false;
    double phase_=0,ratio_=1,integral_=0;
    unsigned fade_=0;
    Frame last_{};
    Frame frame(unsigned offset) const noexcept {return data_[(head_+offset)%data_.size()];}
    void discard(unsigned n) noexcept {n=std::min(n,size_);head_=unsigned((head_+n)%data_.size());size_-=n;}
    static float finite(float x) noexcept {return std::isfinite(x)?std::clamp(x,-8.0f,8.0f):0.f;}
    void re_prime() noexcept {ready_=false;phase_=0;ratio_=1;integral_=0;fade_=0;}
public:
    explicit LiveBuffer(unsigned capacity=16384,unsigned target=1440):
       data_(std::max(8u,capacity)),target_(std::clamp(target,2u,unsigned(data_.size())/2)){}
    unsigned fill() const noexcept {return size_;}
    unsigned capacity() const noexcept {return unsigned(data_.size());}
    unsigned target() const noexcept {return target_;}
    uint64_t dropped() const noexcept {return dropped_;}
    uint64_t underruns() const noexcept {return underruns_;}
    uint64_t discontinuities() const noexcept {return discontinuities_;}
    double ratio() const noexcept {return ratio_;}
    void reset() noexcept {
        size_=head_=0;re_prime();discontinuities_++;
        // Keep the last sample only for a brief decaying transition to silence.
    }
    void push(const float* interleaved,unsigned frames) noexcept {
        if(!frames)return;
        if(frames>=capacity()){
            unsigned skip=frames-capacity();
            dropped_+=size_+skip;head_=size_=0;re_prime();
            if(interleaved)interleaved+=size_t(skip)*2;
            frames=capacity();
        }else if(size_+frames>capacity()){
            unsigned loss=size_+frames-capacity();
            discard(loss);dropped_+=loss;re_prime();
        }
        for(unsigned i=0;i<frames;i++){
            Frame f{};
            if(interleaved){f.l=finite(interleaved[2u*i]);f.r=finite(interleaved[2u*i+1]);}
            data_[(head_+size_)%data_.size()]=f;size_++;
        }
    }
    void pull(float* out,unsigned frames) noexcept {
        if(!out||!frames)return;
        // Account for the actual request (including a worst-case resampling
        // ratio and interpolation lookahead), even when packet sizes vary.
        const double demand=double(frames)*1.002+3;
        const double prime=std::min(double(capacity()),double(target_)+demand);
        if(!ready_&&double(size_)>=prime&&double(size_)>=demand){
            ready_=true;fade_=0;phase_=0;
        }
        if(ready_){
            // Time-normalized PI clock controller. Measure projected reserve,
            // not pre-pull occupancy. Bounded correction and anti-windup.
            const double dt=double(frames)/48000.;
            const double error=(double(size_)-double(frames)*ratio_-target_)/target_;
            integral_=std::clamp(integral_+error*dt*.00045,-.0018,.0018);
            const double command=std::clamp(1.0+error*.0025+integral_,.998,1.002);
            ratio_+=(1.-std::exp(-dt*4.))* (command-ratio_);
        }
        for(unsigned i=0;i<frames;i++){
            Frame f{};
            if(ready_&&size_>=3){
                auto a=frame(0),b=frame(1);
                f.l=float(a.l+(b.l-a.l)*phase_);f.r=float(a.r+(b.r-a.r)*phase_);
                phase_+=ratio_;
                const auto n=unsigned(phase_);phase_-=n;discard(n);
                if(fade_<240)++fade_;
                const float t=float(fade_)/240.f;
                // Crossfade from the decaying last output instead of jumping
                // immediately to zero when recovering from an overflow.
                f.l=f.l*t+last_.l*(1-t)*.96f;
                f.r=f.r*t+last_.r*(1-t)*.96f;
            }else{
                if(ready_){re_prime();discard(size_);underruns_++;}
                f.l=last_.l*.96f;f.r=last_.r*.96f;
                if(std::abs(f.l)<1e-6f)f.l=0;
                if(std::abs(f.r)<1e-6f)f.r=0;
            }
            out[2u*i]=f.l;out[2u*i+1]=f.r;last_=f;
        }
    }
};
}
