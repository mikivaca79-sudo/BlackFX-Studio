#define BFX_EXPORTS
#include "blackfx.h"
#include <algorithm>
#include <array>
#include <cmath>
#include <complex>
#include <cstddef>
#include <cstring>
#include <new>
#include <vector>

namespace {
constexpr double pi=3.1415926535897932384626433832795;
constexpr std::array<float,10> base_f={31,62,125,250,500,1000,2000,4000,8000,16000};
constexpr std::size_t sections=12;
double clamp(double v,double lo,double hi,double fallback) noexcept {
    return std::isfinite(v)?std::clamp(v,lo,hi):fallback;
}
double amp(double db) noexcept {return std::pow(10.0,db/20.0);}
double decibels(double a) noexcept {return 20.0*std::log10(std::max(a,1e-15));}
bool valid_rate(uint32_t r) noexcept {return r>=8000 && r<=192000;}
struct Coef { double b0=1,b1=0,b2=0,a1=0,a2=0; bool active=false; };
Coef filter(bool shelf,double f,double g,double q,double fs) noexcept {
    // RBJ cookbook: peaking and low-shelf, normalized a0=1.
    if(std::abs(g)<1e-7 || f>=fs*.495)return {};
    const double A=std::pow(10.0,g/40.0), w=2*pi*f/fs,c=std::cos(w),s=std::sin(w);
    double b0,b1,b2,a0,a1,a2;
    if(!shelf){
        double alpha=s/(2*q);
        b0=1+alpha*A;b1=-2*c;b2=1-alpha*A;a0=1+alpha/A;a1=-2*c;a2=1-alpha/A;
    }else{
        double alpha=s/std::sqrt(2.0),t=2*std::sqrt(A)*alpha;
        b0=A*((A+1)-(A-1)*c+t);b1=2*A*((A-1)-(A+1)*c);b2=A*((A+1)-(A-1)*c-t);
        a0=(A+1)+(A-1)*c+t;a1=-2*((A-1)+(A+1)*c);a2=(A+1)+(A-1)*c-t;
    }
    return {b0/a0,b1/a0,b2/a0,a1/a0,a2/a0,true};
}
double transfer(const std::array<Coef,sections>& cs,double f,double fs) noexcept {
    std::complex<double> z=std::polar(1.0,-2*pi*std::clamp(f,0.0,fs*.499999)/fs),z2=z*z;
    double mag=1;
    for(const auto& c:cs)if(c.active)
        mag*=std::abs((c.b0+c.b1*z+c.b2*z2)/(1.0+c.a1*z+c.a2*z2));
    return decibels(mag);
}
struct Settings {
    std::array<Coef,sections> cs{};
    double trim=0, pre=0, gain=1, width=1,left=1,right=1;
    double threshold=-18,ratio=2,attack=0,release=0,ceiling=amp(-1);
    bool compressor=false;
};
Settings prepare(const BfxParams& p,double fs,uint32_t channels) noexcept {
    Settings s;
    const bool bypass=(p.flags&BFX_BYPASS)!=0;
    s.pre=bypass?0:clamp(p.preamp,-24,6,0);
    s.width=bypass||channels==1?1:clamp(p.width,0,150,100)/100;
    double bal=bypass||channels==1?0:clamp(p.balance,-100,100,0)/100;
    s.left=1-std::max(0.0,bal);s.right=1+std::min(0.0,bal);
    if(!bypass){
        for(std::size_t i=0;i<10;i++)s.cs[i]=filter(false,clamp(p.freq[i],20,18000,base_f[i]),clamp(p.gain[i],-12,12,0),clamp(p.q[i],.2,8,1.4),fs);
        s.cs[10]=filter(true,110,clamp(p.bass,-12,12,0),.707,fs);
        s.cs[11]=filter(false,3800,clamp(p.clarity,-12,12,0),.65,fs);
        if(p.flags&BFX_HEADROOM){
            double highest=std::max({0.0,transfer(s.cs,0,fs),transfer(s.cs,fs*.499999,fs)});
            for(int i=0;i<256;i++){
                double f=20*std::pow((fs*.495)/20.0,i/255.0);
                highest=std::max(highest,transfer(s.cs,f,fs));
            }
            for(std::size_t i=0;i<10;i++)highest=std::max(highest,transfer(s.cs,clamp(p.freq[i],20,18000,base_f[i]),fs));
            s.trim=std::max(0.0,highest+s.pre+decibels(std::max(1.0,s.width)));
        }
    }
    s.gain=clamp(p.master,0,100,70)/100*amp(s.pre-s.trim);
    s.compressor=!bypass && (p.flags&BFX_COMPRESS);
    s.threshold=clamp(p.threshold,-48,0,-18);
    s.ratio=clamp(p.ratio,1,12,2);
    s.compressor=s.compressor&&s.ratio>1;
    s.attack=std::exp(-1.0/(fs*.001*clamp(p.attack_ms,1,100,10)));
    s.release=std::exp(-1.0/(fs*.001*clamp(p.release_ms,20,1000,150)));
    s.ceiling=amp(clamp(p.ceiling,-6,-.1,-1));
    return s;
}
struct FilterState {
    double z1=0,z2=0;
    double tick(double v,const Coef& c) noexcept {
        if(!c.active)return v;
        double y=c.b0*v+z1;
        z1=c.b1*v-c.a1*y+z2; z2=c.b2*v-c.a2*y;
        // Avoid denormals and collapse any invalid state after a malformed/extreme input.
        if(!std::isfinite(y)||!std::isfinite(z1)||!std::isfinite(z2)){z1=z2=0;return 0;}
        if(std::abs(z1)<1e-25)z1=0;
        if(std::abs(z2)<1e-25)z2=0;
        return y;
    }
};
struct Bank {
    Settings p{};
    std::array<std::array<FilterState,sections>,2> z{};
    double envelope=0, compression=1;
    void load(const Settings& next) noexcept {p=next;z={};envelope=0;compression=1;}
    void apply(double& l,double& r,uint32_t ch) noexcept {
        l*=p.gain;r*=p.gain;
        for(std::size_t i=0;i<sections;i++) if(p.cs[i].active) {
            l=z[0][i].tick(l,p.cs[i]);
            if(ch==2)r=z[1][i].tick(r,p.cs[i]);
        }
        if(ch==2){
            const double m=(l+r)*.5, d=(l-r)*.5*p.width;
            l=(m+d)*p.left;r=(m-d)*p.right;
        }else r=l;
        if(p.compressor){
            double peak=std::max(std::abs(l),std::abs(r));
            double coef=peak>envelope?p.attack:p.release;
            envelope=coef*envelope+(1-coef)*peak;
            const double above=std::max(0.0,decibels(envelope)-p.threshold);
            compression=amp(-above*(1.0-1.0/p.ratio));
            l*=compression;r*=compression;
        }else compression=1;
    }
};

// Stereo-linked sample-peak lookahead limiter. Fixed buffers allocated at create.
// Monotonic max queue over L+1 frames, one output frame delayed L samples.
struct Limiter {
    struct Peak {uint64_t frame; double value;};
    uint32_t delay; std::vector<std::array<double,2>> audio;
    std::vector<Peak> q;
    std::size_t front=0,count=0;
    uint64_t frame=0;double gain=1,release;
    explicit Limiter(uint32_t fs):delay(std::max(1u,uint32_t(std::ceil(fs*.003)))),audio(delay+1),q(delay+2),release(std::exp(-1.0/(fs*.08))){}
    void tick(double& l,double& r,double ceiling) noexcept {
        const uint64_t idx=frame++;
        const auto pos=std::size_t(idx%audio.size());
        audio[pos]={l,r};
        double peak=std::max(std::abs(l),std::abs(r));
        const uint64_t minidx=idx>=delay?idx-delay:0;
        while(count && q[front].frame<minidx){front=(front+1)%q.size();count--;}
        while(count && q[(front+count-1)%q.size()].value<=peak)count--;
        q[(front+count)%q.size()]={idx,peak};count++;
        double target=std::min(1.0,ceiling/std::max(q[front].value,1e-15));
        gain=target<gain?target:target+(gain-target)*release;
        if(idx<delay){l=r=0;return;}
        const auto v=audio[std::size_t((idx-delay)%audio.size())];
        // Exact sample-peak bound (not true peak / intersample protection).
        l=std::clamp(v[0]*gain,-ceiling,ceiling);
        r=std::clamp(v[1]*gain,-ceiling,ceiling);
    }
};
struct Engine {
    const uint32_t fs,ch,transition;
    Bank banks[2];int active=0;
    uint32_t remain=0;
    Settings pending{};bool pending_valid=false,processed=false;
    Limiter limiter;
    Engine(uint32_t r,uint32_t c):fs(r),ch(c),transition(std::max(1u,uint32_t(r*.025))),limiter(r) {
        BfxParams p{};bfx_defaults(&p);banks[0].load(prepare(p,r,c));banks[1]=banks[0];
    }
    void configure(Settings s,bool immediate) noexcept {
        if(immediate){
            // Only allowed at startup, before any audio has reached the limiter.
            banks[active].load(s);banks[1-active]=banks[active];remain=0;pending_valid=false;
        }else if(remain){
            pending=s;pending_valid=true;
        }else{
            banks[1-active].load(s);remain=transition;
        }
    }
    void process(float* data,uint32_t frames,BfxMeters* m) noexcept {
        if(frames)processed=true;
        double pl=0,pr=0,sl=0,sr=0,lg=1,cg=1;uint32_t invalid=0;
        for(uint32_t i=0;i<frames;i++){
            // WAV input is nominally [-1,1]. Contain malformed floats.
            double l=data[i*ch],r=ch==2?data[i*ch+1]:l;
            if(!std::isfinite(l)){l=0;invalid++;}
            if(!std::isfinite(r)){r=0;if(ch==2)invalid++;}
            l=std::clamp(l,-8.0,8.0);r=std::clamp(r,-8.0,8.0);
            double x=l,y=r;auto& a=banks[active];
            a.apply(x,y,ch);
            double ceiling=a.p.ceiling;
            cg=std::min(cg,a.compression);
            if(remain){
                double xx=l,yy=r;auto& b=banks[1-active];b.apply(xx,yy,ch);
                const double t=double(transition-remain+1)/transition;
                x+=(xx-x)*t;y+=(yy-y)*t;
                // Never exceed the stricter requested ceiling during transfer.
                ceiling=std::min(a.p.ceiling,b.p.ceiling);
                cg=std::min(cg,b.compression);
                if(--remain==0){
                    active=1-active;
                    // Start the next precomputed transition at a precise sample
                    // boundary; its timing is independent of WASAPI block size.
                    if(pending_valid){pending_valid=false;configure(pending,false);}
                }
            }
            if(!std::isfinite(x)||!std::isfinite(y)){x=y=0;invalid++;}
            limiter.tick(x,y,ceiling);
            lg=std::min(lg,limiter.gain);
            data[i*ch]=float(x);if(ch==2)data[i*ch+1]=float(y);
            pl=std::max(pl,std::abs(x));pr=std::max(pr,std::abs(y));sl+=x*x;sr+=y*y;
        }
        if(m)*m={float(pl),float(pr),float(std::sqrt(sl/std::max(1u,frames))),float(std::sqrt(sr/std::max(1u,frames))),
                  float(-decibels(lg)),float(-decibels(cg)),invalid,frames};
    }
};
} // namespace

uint32_t bfx_abi(void){return BFX_ABI;}
void bfx_defaults(BfxParams* p){
    if(!p)return;
    *p={};p->size=sizeof(BfxParams);p->flags=BFX_HEADROOM;
    for(std::size_t i=0;i<10;i++){p->freq[i]=base_f[i];p->q[i]=1.4f;}
    p->master=70;p->width=100;p->threshold=-18;p->ratio=2;p->attack_ms=10;p->release_ms=150;p->ceiling=-1;
}
void* bfx_create(uint32_t r,uint32_t c){
    if(!valid_rate(r)||(c!=1&&c!=2))return nullptr;
    try{return new Engine(r,c);}catch(...){return nullptr;}
}
void bfx_destroy(void* h){delete static_cast<Engine*>(h);}
int bfx_configure(void* h,const BfxParams* p,int immediate){
    if(!h||!p||p->size!=sizeof(BfxParams))return -1;
    auto* e=static_cast<Engine*>(h);
    if(immediate&&e->processed)return -1;
    e->configure(prepare(*p,e->fs,e->ch),immediate!=0);return 0;
}
int bfx_process(void* h,float* data,uint32_t frames,BfxMeters* m){
    if(!h||(!data&&frames)||frames>65536)return -1;
    static_cast<Engine*>(h)->process(data,frames,m);return 0;
}
uint32_t bfx_latency(void* h){return h?static_cast<Engine*>(h)->limiter.delay:0;}
int bfx_response(const BfxParams* p,uint32_t rate,const float* hz,float* db,uint32_t count,float* trim){
    if(!p||p->size!=sizeof(BfxParams)||!valid_rate(rate)||(!hz&&count)||(!db&&count)||count>65536)return -1;
    auto c=prepare(*p,rate,2);if(trim)*trim=float(c.trim);
    for(uint32_t i=0;i<count;i++)db[i]=float(transfer(c.cs,clamp(hz[i],0,rate*.499999,1000),rate)+c.pre-c.trim);
    return 0;
}
