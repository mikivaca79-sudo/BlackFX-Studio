#include "blackfx.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <random>
#include <vector>
namespace {
constexpr double pi=3.14159265358979323846;
void check(bool ok,const char* message){if(!ok){std::cerr<<"FAIL: "<<message<<"\n";std::exit(1);}}
struct Core {
    void* h; BfxParams p{};
    Core(unsigned r=48000,unsigned ch=2):h(bfx_create(r,ch)){check(h!=nullptr,"create");bfx_defaults(&p);p.master=100;p.flags=0;}
    ~Core(){bfx_destroy(h);}
    void config(bool first=true){check(bfx_configure(h,&p,first)==0,"configure");}
    BfxMeters process(std::vector<float>& v,unsigned ch=2,unsigned block=1024){
        BfxMeters m{};
        for(unsigned i=0;i<v.size()/ch;i+=block)
            check(bfx_process(h,v.data()+i*ch,std::min<unsigned>(block,unsigned(v.size()/ch)-i),&m)==0,"process");
        return m;
    }
};
double rms(const std::vector<float>& v,size_t start,size_t stride=1){
    double s=0;size_t n=0;for(size_t i=start;i<v.size();i+=stride){s+=v[i]*double(v[i]);++n;}
    return std::sqrt(s/std::max<size_t>(1,n));
}
std::vector<float> sine(unsigned frames,unsigned ch,double f,double amp=0.1,unsigned fs=48000){
    std::vector<float> v(frames*ch);
    for(unsigned i=0;i<frames;i++)for(unsigned c=0;c<ch;c++)v[i*ch+c]=float(amp*std::sin(2*pi*f*i/fs));
    return v;
}
void identity(){
    Core c;c.config();auto d=bfx_latency(c.h);check(d==144,"3ms latency at 48k");
    auto input=sine(4096,2,1000,.3),out=input;c.process(out);
    for(size_t i=0;i<d*2;i++)check(out[i]==0,"initial latency");
    for(size_t i=d*2;i<out.size();i++)check(std::abs(out[i]-input[i-d*2])<1e-6,"flat delayed identity");
}
void response(){
    Core c;c.p.gain[5]=6;c.config();
    float f[]={1000},db[1]{},trim=0;
    check(bfx_response(&c.p,48000,f,db,1,&trim)==0,"response api");check(std::abs(db[0]-6)<.001,"6 dB peak response");
    auto v=sine(48000,2,1000);double orig=rms(v,9600);c.process(v);
    check(std::abs(20*std::log10(rms(v,9600)/orig)-6)<.03,"actual 6 dB tone");
    c.p.flags=BFX_HEADROOM;
    check(bfx_response(&c.p,48000,f,db,1,&trim)==0,"trim");check(std::abs(trim-6)<.01&&std::abs(db[0])<.01,"automatic trim");
}
void stereo(){
    Core c;c.p.width=0;c.config();
    auto v=sine(2048,2,440,.2);
    for(size_t i=1;i<v.size();i+=2)v[i]=-v[i];
    c.process(v);check(rms(v,500)<1e-7,"width zero cancels antisymmetric signal");
    Core m(44100,1);m.p.width=150;m.p.balance=100;m.config();
    auto z=sine(4096,1,440,.1,44100);m.process(z,1);check(rms(z,1000)>.06,"mono not muted by stereo controls");
}
void limiter(){
    Core c;c.p.ceiling=-1;c.config();
    auto v=sine(20000,2,997,4.0);auto meter=c.process(v);
    float limit=float(std::pow(10.,-1./20));
    for(float x:v)check(std::isfinite(x)&&std::abs(x)<=limit+1e-6,"sample peak within ceiling");
    check(meter.limiter_db>10,"real limiter attenuation");
    Core k;k.p.flags=BFX_COMPRESS;k.p.threshold=-24;k.p.ratio=4;k.config();
    auto a=sine(48000,2,997,.5);double orig=rms(a,24000);auto m=k.process(a);
    check(rms(a,24000)<orig*.5&&m.compressor_db>6,"compressor reduces loud signal");
}
void invalid(){
    check(!bfx_create(0,2)&&!bfx_create(48000,3),"reject unsupported format");
    Core c;c.p.size=1;check(bfx_configure(c.h,&c.p,1)!=0,"reject wrong ABI size");
    bfx_defaults(&c.p);c.p.master=std::numeric_limits<float>::quiet_NaN();c.p.freq[1]=std::numeric_limits<float>::infinity();c.p.gain[1]=12;c.config();
    std::vector<float> v(2048,0);v[0]=std::numeric_limits<float>::quiet_NaN();v[1]=std::numeric_limits<float>::infinity();
    BfxMeters m{};check(bfx_process(c.h,v.data(),1024,&m)==0&&m.invalid_samples==2,"invalid input count");
    for(float x:v)check(std::isfinite(x),"invalid values contained");
}
void continuity(){
    Core a,b;a.p.gain[0]=10;a.p.gain[5]=-8;a.p.bass=5;a.config();b.p=a.p;b.config();
    auto v=sine(10000,2,91,.3),w=v;
    a.process(v,2,256);b.process(w,2,4096);
    check(v==w,"block size invariance");
    // Rapid changes over a sustained signal: latest wins, no NaNs or out-of-bound peaks.
    for(unsigned fs:{8000u,44100u,48000u,96000u,192000u}){
        Core c(fs);c.config();
        std::mt19937 gen(42);std::uniform_real_distribution<float> g(-12,12),f(20,18000),q(.2f,8);
        for(int i=0;i<140;i++){
            for(int j=0;j<10;j++){c.p.gain[j]=g(gen);c.p.freq[j]=f(gen);c.p.q[j]=q(gen);}
            c.config(false);
            auto x=sine(512,2,500,.7,fs);c.process(x);
            for(float s:x)check(std::isfinite(s)&&std::abs(s)<=.891252f,"stress retune bounded");
        }
    }
}
void transition_timing(){
    Core a,b;
    a.config();b.config();
    auto start=sine(2048,2,137,.3);
    auto start2=start;a.process(start);b.process(start2);
    // Immediate retune after playback starts is invalid: filter reset while
    // the lookahead buffer still contains old audio would cause discontinuity.
    a.p.gain[3]=11;
    check(bfx_configure(a.h,&a.p,1)!=0,"reject immediate retune during playback");
    b.p=a.p;a.config(false);b.config(false);
    a.p.gain[3]=-10;b.p=a.p;a.config(false);b.config(false);
    auto v=sine(6000,2,250,.2),w=v;
    a.process(v,2,64);b.process(w,2,4096);
    check(v==w,"queued transition timing invariant to block size");
}
void measured_response(){
    for(unsigned fs:{44100u,48000u,96000u}){
        for(double f:{40.,125.,1000.,4000.,12000.}){
            Core c(fs);c.p.gain[0]=4;c.p.gain[5]=-6;c.p.gain[8]=3;
            c.p.bass=3;c.p.clarity=-2;c.config();
            float hz=float(f),pred=0;
            check(bfx_response(&c.p,fs,&hz,&pred,1,nullptr)==0,"response prediction");
            auto v=sine(fs,2,f,.03,fs);const auto orig=rms(v,fs);
            c.process(v);
            double err=20*std::log10(rms(v,fs)/orig)-pred;
            check(std::abs(err)<.10,"measured response matches prediction within 0.10 dB");
        }
    }
}
void benchmark(){
    Core c;c.p.flags=BFX_COMPRESS;c.p.master=70;c.p.bass=6;c.p.clarity=4;
    for(int i=0;i<10;i++)c.p.gain[i]=i%2?5:-5;
    c.config();
    const auto signal=sine(1024,2,997,.3);auto v=signal;
    auto start=std::chrono::steady_clock::now();
    for(int i=0;i<1000;i++){v=signal;check(bfx_process(c.h,v.data(),1024,nullptr)==0,"benchmark");
    }
    double elapsed=std::chrono::duration<double>(std::chrono::steady_clock::now()-start).count();
    std::cout<<"Benchmark: 1024000 stereo frames, "<<elapsed<<" s, "<<(1024000./48000/elapsed)<<"x realtime at 48 kHz (host only).\n";
    check(elapsed<1024000./48000,"realtime budget on runner");
}
}
int main(){check(bfx_abi()==1,"ABI");identity();response();stereo();limiter();invalid();continuity();transition_timing();measured_response();benchmark();
std::cout<<"PASS 9 native test groups (identity, EQ, stereo, dynamics, malformed input, stress, transition timing, response measurements, performance).\n";}
