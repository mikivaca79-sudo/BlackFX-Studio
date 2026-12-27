#include "live_buffer.h"
#include "live_api.h"
#include "signal_meter.h"
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <vector>
namespace {
void check(bool v,const char* text){if(!v){std::cerr<<"FAIL: "<<text<<"\n";std::exit(1);}}
void buffer(){
    blackfx::LiveBuffer b(8192,1440);
    std::vector<float> out(480*2),in(480*2,.2f);
    b.pull(out.data(),480);
    check(std::all_of(out.begin(),out.end(),[](float f){return f==0;}),"silence before source available");
    for(int i=0;i<5;i++)b.push(in.data(),480);
    b.pull(out.data(),480);
    check(out[0]>0&&out[0]<.01f&&std::abs(out.back()-.2f)<1e-5f,"primed fade in and stereo");
    b.reset();check(b.fill()==0&&b.discontinuities()==1,"discontinuity resets buffered samples");
    b.pull(out.data(),480);check(std::abs(out.back())<1e-5f,"after discontinuity fades to silence");
}
void overflow_and_invalid(){
    blackfx::LiveBuffer b(1024,400);
    std::vector<float> in(3000*2,.3f),out(512*2);
    in[5998]=std::numeric_limits<float>::quiet_NaN();
    in[5999]=std::numeric_limits<float>::infinity();
    b.push(in.data(),3000);
    check(b.fill()==b.capacity()&&b.dropped()==1976,"bounded overflow accounting");
    b.pull(out.data(),512);b.pull(out.data(),512);b.pull(out.data(),512);
    check(b.underruns()>=1,"starvation detected");
    check(std::all_of(out.begin(),out.end(),[](float x){return std::isfinite(x)&&std::abs(x)<=.3f+1e-5f;}),"finite bounded samples");
}
void drift(){
    // Two minutes of each drift case, with both fixed and variable requests.
    for(double drift:{-.001,-.0005,.0005,.001}){
        for(bool variable:{false,true}){
            blackfx::LiveBuffer b(16384,1440);
            std::vector<float> in(2000*2,.1f),out(1920*2);
            for(int i=0;i<4;i++)b.push(in.data(),480);
            double accum=0;unsigned long elapsed=0;
            for(unsigned i=0;elapsed<5760000;i++){
                const unsigned sizes[]={48,480,1920,240,960};
                unsigned frames=variable?sizes[i%5]:480;
                accum+=frames*(1+drift);unsigned n=unsigned(accum);accum-=n;
                b.push(in.data(),n);b.pull(out.data(),frames);elapsed+=frames;
                check(b.fill()<b.capacity(),"bounded queue under clock drift");
                check(b.ratio()>=.998&&b.ratio()<=1.002,"clock correction bounded");
                check(std::isfinite(out[2*frames-1]),"finite output");
            }
            check(b.dropped()==0&&b.underruns()==0,"no underrun/overrun in synthetic drift test");
            check(b.fill()>700&&b.fill()<2300,"reserve converges around target");
            std::cout<<"Clock drift "<<drift*1e6<<" ppm; variable="<<variable<<"; reserve "<<b.fill()<<" frames, ratio "<<b.ratio()<<"\n";
        }
    }
}
void large_request_and_recovery(){
    blackfx::LiveBuffer b(16384,1440);
    std::vector<float> in(4000*2,.25f),out(1920*2);
    b.push(in.data(),1440);
    b.pull(out.data(),1920);
    check(b.underruns()==0&&out.back()==0,"large request waits instead of premature priming");
    b.push(in.data(),2400);
    b.pull(out.data(),1920);
    check(std::abs(out.back()-.25f)<1e-5f,"large request plays after sufficient priming");
    b.pull(out.data(),1920);b.pull(out.data(),1920);
    check(b.underruns()==1&&std::abs(out.back())<1e-5f,"starvation stops and decays");
    b.push(in.data(),3840);
    b.pull(out.data(),1920);
    check(std::abs(out.back()-.25f)<1e-5f,"recovery after starvation");
}
void meters(){
    const float v[]={.5f,0.f,-.5f,1.f,0.f,-1.f,0.f,0.f};
    auto m=blackfx::SignalMeter::stereo(v,4);
    check(m.peak_l==.5f&&m.peak_r==1.f,"true stereo peaks");
    check(std::abs(m.rms_l-std::sqrt(.125f))<1e-6&&std::abs(m.rms_r-std::sqrt(.5f))<1e-6,"true stereo RMS");
    const float invalid[]={std::numeric_limits<float>::infinity(),std::numeric_limits<float>::quiet_NaN()};
    m=blackfx::SignalMeter::stereo(invalid,1);check(m.peak_l==0&&m.rms_r==0,"meter contains invalid input");
}
void guard(){
    check(bfx_live_abi()==2,"live ABI with sized stats");
    int32_t error=0;
    check(!bfx_live_open(L"same",L"SAME",&error),"same endpoint prohibited");
    check(!bfx_live_open(nullptr,L"sink",&error),"null source rejected");
    check(bfx_live_update(nullptr,nullptr)==-1&&bfx_live_pump(nullptr,10,nullptr)==-1,"invalid handle rejected");
}
}
int main(){buffer();overflow_and_invalid();drift();large_request_and_recovery();meters();guard();std::cout<<"PASS 6 live transport test groups (priming, overflow, drift, large packets and recovery, real signal meters, route guards).\n";}
