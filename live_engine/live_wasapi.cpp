#define BFX_EXPORTS
#include "live_api.h"
#include "live_buffer.h"
#include "signal_meter.h"
uint32_t bfx_live_abi(void){return BFX_LIVE_ABI;}
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <mmreg.h>
#include <propsys.h>
#include <cfgmgr32.h>

#include <avrt.h>
#include <cstring>
#include <string>
#include <vector>
#include <new>

namespace {
constexpr unsigned rate=48000,channels=2;
// Documented PKEY_Device_InstanceId and WAVEFORMATEX IEEE_FLOAT subtype.
constexpr PROPERTYKEY instance_key={{0x78c34fc8,0x104a,0x4aca,{0x9e,0xa4,0x52,0x4d,0x52,0x99,0x6e,0x57}},256};
constexpr GUID ieee_float={0x00000003,0x0000,0x0010,{0x80,0x00,0x00,0xaa,0x00,0x38,0x9b,0x71}};
constexpr wchar_t owned_hwid[]=L"ROOT\\BLACKFX_AUDIO";
constexpr wchar_t owned_service[]=L"BlackFXAudio";
template<typename T> void release(T*& p){if(p){p->Release();p=nullptr;}}
bool equalid(const wchar_t* a,const wchar_t* b){return a&&b&&_wcsicmp(a,b)==0;}

bool dev_property(DEVINST node,ULONG prop,wchar_t* value,ULONG bytes,ULONG type){
    ULONG found=0;std::memset(value,0,bytes);
    const ULONG capacity=bytes;
    if(CM_Get_DevNode_Registry_PropertyW(node,prop,&found,value,&bytes,0)!=CR_SUCCESS||found!=type
        ||!bytes||bytes>capacity||bytes%sizeof(wchar_t))return false;
    const ULONG chars=bytes/sizeof(wchar_t);
    // Refuse malformed or unterminated registry data.
    return value[chars-1]==0&&(type!=REG_MULTI_SZ||(chars>=2&&value[chars-2]==0));
}
bool multi_contains(const wchar_t* data,size_t size,const wchar_t* wanted){
    for(size_t i=0;i<size&&data[i];){
        size_t end=i;while(end<size&&data[end])++end;
        if(end==size)return false;
        if(end-i==wcslen(wanted)&&_wcsnicmp(data+i,wanted,end-i)==0)return true;
        i=end+1;
    }
    return false;
}
// An endpoint name alone is never accepted as proof that it is our sink/source.
// Follow PnP hardware ancestry, not a user-editable friendly name.
bool physical_prefix(const wchar_t* data,size_t size){
    const wchar_t* prefixes[]={L"HDAUDIO\\",L"INTELAUDIO\\",L"USB\\VID_",L"BTHENUM\\",L"BTHHFENUM\\",L"BTHLEDEVICE\\"};
    for(size_t i=0;i<size&&data[i];){
        size_t end=i;while(end<size&&data[end])++end;
        if(end==size)return false;
        for(const auto* prefix:prefixes)if(end-i>=wcslen(prefix)&&_wcsnicmp(data+i,prefix,wcslen(prefix))==0)return true;
        i=end+1;
    }
    return false;
}
struct Identity {bool resolved=false,owned=false,physical_candidate=false;};
Identity classify(IMMDevice* dev){
    IPropertyStore* props=nullptr;PROPVARIANT pv{};Identity result{};
    if(FAILED(dev->OpenPropertyStore(STGM_READ,&props)))return result;
    HRESULT hr=props->GetValue(instance_key,&pv);release(props);
    if(SUCCEEDED(hr)&&pv.vt==VT_LPWSTR&&pv.pwszVal){
        DEVINST node=0;
        if(CM_Locate_DevNodeW(&node,pv.pwszVal,CM_LOCATE_DEVNODE_NORMAL)==CR_SUCCESS){
            result.resolved=true;
            for(unsigned depth=0;depth<20;depth++){
                wchar_t hardware[2048]{},service[256]{};
                bool hw=dev_property(node,CM_DRP_HARDWAREID,hardware,sizeof hardware,REG_MULTI_SZ);
                bool svc=dev_property(node,CM_DRP_SERVICE,service,sizeof service,REG_SZ);
                if(hw&&physical_prefix(hardware,2048))result.physical_candidate=true;
                if(hw&&svc&&multi_contains(hardware,2048,owned_hwid)&&equalid(service,owned_service)){
                    result.owned=true;break;
                }
                DEVINST parent=0;if(CM_Get_Parent(&parent,node,0)!=CR_SUCCESS)break;node=parent;
            }
        }
    }
    PropVariantClear(&pv);return result;
}
bool is_render(IMMDevice* d){
    IMMEndpoint* ep=nullptr;EDataFlow flow=eAll;
    HRESULT hr=d->QueryInterface(IID_PPV_ARGS(&ep));
    if(SUCCEEDED(hr)){hr=ep->GetDataFlow(&flow);release(ep);}
    return SUCCEEDED(hr)&&flow==eRender;
}
bool float_stereo_48(const WAVEFORMATEX* f){
    if(!f||f->nSamplesPerSec!=rate||f->nChannels!=channels||f->wBitsPerSample!=32||f->nBlockAlign!=8||f->nAvgBytesPerSec!=rate*8)return false;
    if(f->wFormatTag==WAVE_FORMAT_IEEE_FLOAT)return true;
    if(f->wFormatTag!=WAVE_FORMAT_EXTENSIBLE||f->cbSize<22)return false;
    const auto* e=reinterpret_cast<const WAVEFORMATEXTENSIBLE*>(f);
    return IsEqualGUID(e->SubFormat,ieee_float)&&e->Samples.wValidBitsPerSample==32&&e->dwChannelMask==3;
}
struct Live {
    IMMDeviceEnumerator* en=nullptr;
    IMMDevice* source=nullptr,*sink=nullptr;
    IAudioClient* capture=nullptr,*render=nullptr;
    IAudioCaptureClient* cap=nullptr;IAudioRenderClient* out=nullptr;
    HANDLE cap_event=nullptr,out_event=nullptr,mmcss=nullptr;
    bool com=false,capturing=false,rendering=false,failed=false;
    HRESULT last=S_OK;
    UINT32 out_capacity=0,cap_capacity=0;
    ULONGLONG last_render_progress=0;
    blackfx::LiveBuffer fifo{16384,1440};
    std::vector<float> output;
    void* dsp=nullptr;
    BfxMeters meter{};
    blackfx::SignalMeter input_meter{};
    uint64_t captured_frames=0,silent_capture_frames=0,rendered_frames=0;
    void stop_streams() noexcept {
        if(rendering&&render){render->Stop();rendering=false;}
        if(capturing&&capture){capture->Stop();capturing=false;}
    }
    ~Live(){
        stop_streams();
        release(out);release(cap);release(render);release(capture);
        release(sink);release(source);release(en);
        if(cap_event)CloseHandle(cap_event);
        if(out_event)CloseHandle(out_event);
        if(dsp)bfx_destroy(dsp);
        if(mmcss)AvRevertMmThreadCharacteristics(mmcss);
        if(com)CoUninitialize();
    }
    bool ok(HRESULT hr){last=hr;return SUCCEEDED(hr);}
    int abort(BfxLiveStats* s){failed=true;stop_streams();stats(s);return -1;}
    bool pull_capture(){
        UINT32 n=0;
        if(!ok(cap->GetNextPacketSize(&n)))return false;
        // Bound per-pump work to avoid starving rendering on large burst.
        for(unsigned packet=0;n&&packet<64;packet++){
            BYTE* bytes=nullptr;UINT32 frames=0;DWORD flags=0;
            if(!ok(cap->GetBuffer(&bytes,&frames,&flags,nullptr,nullptr)))return false;
            if(last==AUDCLNT_S_BUFFER_EMPTY||!frames)break;
            if(frames>cap_capacity||(!bytes&&!(flags&AUDCLNT_BUFFERFLAGS_SILENT))){
                cap->ReleaseBuffer(frames);last=E_UNEXPECTED;return false;
            }
            if(flags&AUDCLNT_BUFFERFLAGS_DATA_DISCONTINUITY)fifo.reset();
            fifo.push(flags&AUDCLNT_BUFFERFLAGS_SILENT?nullptr:reinterpret_cast<const float*>(bytes),frames);
            if(!ok(cap->ReleaseBuffer(frames)))return false;
            captured_frames+=frames;
            if(flags&AUDCLNT_BUFFERFLAGS_SILENT)silent_capture_frames+=frames;
            if(!ok(cap->GetNextPacketSize(&n)))return false;
        }
        return true;
    }
    bool push_render(){
        UINT32 pad=0;
        if(!ok(render->GetCurrentPadding(&pad)))return false;
        if(pad>out_capacity){last=E_UNEXPECTED;return false;}
        if(pad==out_capacity){
            // Capture may legitimately be silent; a render clock that stops
            // consuming frames is a different condition. Fail closed.
            if(GetTickCount64()-last_render_progress>1500){last=HRESULT_FROM_WIN32(ERROR_TIMEOUT);return false;}
            return true;
        }
        const UINT32 n=out_capacity-pad;
        fifo.pull(output.data(),n);
        input_meter=blackfx::SignalMeter::stereo(output.data(),n);
        if(bfx_process(dsp,output.data(),n,&meter)!=0){last=E_FAIL;return false;}
        BYTE* bytes=nullptr;
        if(!ok(out->GetBuffer(n,&bytes)))return false;
        if(!bytes){out->ReleaseBuffer(n,AUDCLNT_BUFFERFLAGS_SILENT);last=E_UNEXPECTED;return false;}
        std::memcpy(bytes,output.data(),size_t(n)*channels*sizeof(float));
        if(!ok(out->ReleaseBuffer(n,0)))return false;
        last_render_progress=GetTickCount64();rendered_frames+=n;
        return true;
    }
    void stats(BfxLiveStats* s){
        if(!s)return;
        *s={sizeof(BfxLiveStats),meter,fifo.fill(),fifo.target(),fifo.dropped(),fifo.underruns(),fifo.discontinuities(),float(fifo.ratio()),last,
            captured_frames,silent_capture_frames,rendered_frames,
            input_meter.peak_l,input_meter.peak_r,input_meter.rms_l,input_meter.rms_r};
    }
};
}
void* bfx_live_open(const wchar_t* source_id,const wchar_t* sink_id,int32_t* error){
    if(error)*error=E_INVALIDARG;
    if(!source_id||!*source_id||!sink_id||!*sink_id||equalid(source_id,sink_id))return nullptr;
    Live* a=nullptr;
    try {a=new Live;} catch(...){if(error)*error=E_OUTOFMEMORY;return nullptr;}
    auto fail=[&]()->void* {if(error)*error=a->last;delete a;return nullptr;};
    HRESULT hr=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    if(FAILED(hr)&&hr!=RPC_E_CHANGED_MODE){a->last=hr;return fail();}
    a->com=SUCCEEDED(hr);
    if(!a->ok(CoCreateInstance(__uuidof(MMDeviceEnumerator),nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&a->en))))return fail();
    if(!a->ok(a->en->GetDevice(source_id,&a->source))||!a->ok(a->en->GetDevice(sink_id,&a->sink)))return fail();
    DWORD ss=0,ds=0;
    if(!a->ok(a->source->GetState(&ss))||!a->ok(a->sink->GetState(&ds)))return fail();
    if(ss!=DEVICE_STATE_ACTIVE||ds!=DEVICE_STATE_ACTIVE||!is_render(a->source)||!is_render(a->sink)){
        a->last=E_ACCESSDENIED;return fail();
    }
    LPWSTR s=nullptr,d=nullptr;
    hr=a->source->GetId(&s);if(SUCCEEDED(hr))hr=a->sink->GetId(&d);
    const bool same=equalid(s,d),valid=s&&*s&&d&&*d;CoTaskMemFree(s);CoTaskMemFree(d);
    if(FAILED(hr)||same||!valid){a->last=FAILED(hr)?hr:E_ACCESSDENIED;return fail();}
    const auto src=classify(a->source),dst=classify(a->sink);
    // This cannot replace driver signing verification by the future installer.
    // If the PnP ancestry is absent/unrecognized, stop instead of capturing.
    if(!src.resolved||!src.owned||!dst.resolved||dst.owned||!dst.physical_candidate){a->last=E_ACCESSDENIED;return fail();}
    if(!a->ok(a->source->Activate(__uuidof(IAudioClient),CLSCTX_INPROC_SERVER,nullptr,reinterpret_cast<void**>(&a->capture)))||
       !a->ok(a->sink->Activate(__uuidof(IAudioClient),CLSCTX_INPROC_SERVER,nullptr,reinterpret_cast<void**>(&a->render))))return fail();
    WAVEFORMATEX* mix=nullptr;
    if(!a->ok(a->capture->GetMixFormat(&mix)))return fail();
    // Exact initial driver contract: 48 kHz stereo float. No guessing/misreading samples.
    if(!float_stereo_48(mix)){CoTaskMemFree(mix);a->last=AUDCLNT_E_UNSUPPORTED_FORMAT;return fail();}
    hr=a->capture->Initialize(AUDCLNT_SHAREMODE_SHARED,AUDCLNT_STREAMFLAGS_EVENTCALLBACK|AUDCLNT_STREAMFLAGS_LOOPBACK,400000,0,mix,nullptr);
    CoTaskMemFree(mix);
    if(!a->ok(hr))return fail();
    WAVEFORMATEX fmt{};fmt.wFormatTag=WAVE_FORMAT_IEEE_FLOAT;fmt.nChannels=channels;fmt.nSamplesPerSec=rate;
    fmt.wBitsPerSample=32;fmt.nBlockAlign=channels*4;fmt.nAvgBytesPerSec=rate*fmt.nBlockAlign;
    DWORD flags=AUDCLNT_STREAMFLAGS_EVENTCALLBACK|AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM|AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY|AUDCLNT_STREAMFLAGS_NOPERSIST;
    if(!a->ok(a->render->Initialize(AUDCLNT_SHAREMODE_SHARED,flags,400000,0,&fmt,nullptr)))return fail();
    a->cap_event=CreateEventW(nullptr,FALSE,FALSE,nullptr);a->out_event=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    if(!a->cap_event||!a->out_event){a->last=HRESULT_FROM_WIN32(GetLastError());return fail();}
    if(!a->ok(a->capture->SetEventHandle(a->cap_event))||!a->ok(a->render->SetEventHandle(a->out_event))||
       !a->ok(a->capture->GetService(IID_PPV_ARGS(&a->cap)))||!a->ok(a->render->GetService(IID_PPV_ARGS(&a->out)))||
       !a->ok(a->render->GetBufferSize(&a->out_capacity))||!a->ok(a->capture->GetBufferSize(&a->cap_capacity)))return fail();
    // Bound memory/latency and guarantee a large request plus reserve fits.
    // A driver requiring larger buffers needs a separately validated policy.
    if(!a->out_capacity||a->out_capacity>4800||!a->cap_capacity||a->cap_capacity>8192){a->last=E_INVALIDARG;return fail();}
    try{a->output.resize(size_t(a->out_capacity)*channels);}catch(...){a->last=E_OUTOFMEMORY;return fail();}
    a->dsp=bfx_create(rate,channels);if(!a->dsp){a->last=E_OUTOFMEMORY;return fail();}
    // Start both streams on this thread; no changes to the default endpoint.
    DWORD task=0;a->mmcss=AvSetMmThreadCharacteristicsW(L"Audio",&task);
    BYTE* data=nullptr;
    if(!a->ok(a->out->GetBuffer(a->out_capacity,&data))||!a->ok(a->out->ReleaseBuffer(a->out_capacity,AUDCLNT_BUFFERFLAGS_SILENT)))return fail();
    if(!a->ok(a->capture->Start()))return fail();
    a->capturing=true;
    if(!a->ok(a->render->Start()))return fail();
    a->rendering=true;
    a->last_render_progress=GetTickCount64();
    if(error)*error=S_OK;
    return a;
}
int bfx_live_update(void* h,const BfxParams* params){
    auto* a=static_cast<Live*>(h);return a&&!a->failed?bfx_configure(a->dsp,params,0):-1;
}
int bfx_live_pump(void* h,uint32_t timeout_ms,BfxLiveStats* stats){
    auto* a=static_cast<Live*>(h);if(!a||a->failed||(stats&&stats->size!=sizeof(BfxLiveStats)))return -1;
    HANDLE events[]={a->cap_event,a->out_event};
    DWORD reason=WaitForMultipleObjects(2,events,FALSE,std::min(250u,timeout_ms));
    if(reason==WAIT_FAILED){a->last=HRESULT_FROM_WIN32(GetLastError());return a->abort(stats);}
    if(reason!=WAIT_TIMEOUT&&reason!=WAIT_OBJECT_0&&reason!=WAIT_OBJECT_0+1){
        a->last=E_FAIL;return a->abort(stats);
    }
    // Service capture first and check output padding irrespective of which event fired.
    // A timeout still checks for disconnection; no indefinite blocking.
    if(!a->pull_capture()||!a->push_render()){return a->abort(stats);}
    a->stats(stats);return reason==WAIT_TIMEOUT?0:1;
}
void bfx_live_close(void* h){delete static_cast<Live*>(h);}
#else
void* bfx_live_open(const wchar_t*,const wchar_t*,int32_t* error){if(error)*error=-1;return nullptr;}
int bfx_live_update(void*,const BfxParams*){return -1;}
int bfx_live_pump(void*,uint32_t,BfxLiveStats*){return -1;}
void bfx_live_close(void*){}
#endif
