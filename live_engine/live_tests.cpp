#include "live_buffer.h"
#include "live_api.h"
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
    for(int i=0;i<3;i++)b.push(in.data(),480);
    b.pull(out.data(),480);
    check(out[0]>0&&out[0]<.01f&&std::abs(out.back()-.2f)<1e-5f,"primed fade in and stereo");
    b.reset();check(b.fill()==0&&b.discontinuities()==1,"discontinuity resets buffered samples");
    b.pull(out.data(),480);check(std::all_of(out.begin(),out.end(),[](float f){return f==0;}),"after discontinuity silence");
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
    // A modest independent clock mismatch (500 ppm).
    for(double drift:{-.0005,.0005}){
        blackfx::LiveBuffer b(8192,1440);
        std::vector<float> in(500*2,.1f),out(480*2);
        b.push(in.data(),480);b.push(in.data(),480);b.push(in.data(),480);
        double accum=0;
        for(int i=0;i<6000;i++){
            accum+=480*(1+drift);unsigned n=unsigned(accum);accum-=n;
            b.push(in.data(),n);b.pull(out.data(),480);
            check(b.fill()<b.capacity(),"bounded queue under clock drift");
        }
        check(b.dropped()==0&&b.underruns()==0,"no underrun/overrun in synthetic drift test");
        check(b.ratio()>.9979&&b.ratio()<1.0021,"clock correction bounded");
        std::cout<<"Clock drift "<<drift*1e6<<" ppm; buffer "<<b.fill()<<" frames, ratio "<<b.ratio()<<"\n";
    }
}
void guard(){
    int32_t error=0;
    check(!bfx_live_open(L"same",L"SAME",&error),"same endpoint prohibited");
    check(!bfx_live_open(nullptr,L"sink",&error),"null source rejected");
    check(bfx_live_update(nullptr,nullptr)==-1&&bfx_live_pump(nullptr,10,nullptr)==-1,"invalid handle rejected");
}
}
int main(){buffer();overflow_and_invalid();drift();guard();std::cout<<"PASS 4 live transport test groups (priming, overflow, drift, route guards).\n";}
