#define BFX_EXPORTS
#include "blackfx.h"
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <mmreg.h>
#include <avrt.h>
#include <algorithm>
#include <cstring>
#include <new>

namespace {
template<class T> void release(T*& p){if(p){p->Release();p=nullptr;}}
struct Audio {
    IMMDeviceEnumerator* enumerator=nullptr;
    IMMDevice* device=nullptr;
    IAudioClient* client=nullptr;
    IAudioRenderClient* render=nullptr;
    HANDLE event=nullptr,mmcss=nullptr;
    bool com=false,started=false;
    UINT32 capacity=0,channels=0;
    HRESULT last=S_OK;
    ~Audio(){
        if(started&&client)client->Stop();
        release(render);release(client);release(device);release(enumerator);
        if(event)CloseHandle(event);
        if(mmcss)AvRevertMmThreadCharacteristics(mmcss);
        if(com)CoUninitialize();
    }
    bool ok(HRESULT hr){last=hr;return SUCCEEDED(hr);}
};
}
void* bfx_audio_open(uint32_t rate,uint32_t channels,int32_t* error){
    if(error)*error=E_INVALIDARG;
    if(rate<8000||rate>192000||(channels!=1&&channels!=2))return nullptr;
    auto* a=new(std::nothrow) Audio;
    if(!a){if(error)*error=E_OUTOFMEMORY;return nullptr;}
    auto fail=[&]()->void*{if(error)*error=a->last;delete a;return nullptr;};
    HRESULT hr=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    if(FAILED(hr)&&hr!=RPC_E_CHANGED_MODE){a->last=hr;return fail();}
    a->com=SUCCEEDED(hr);
    if(!a->ok(CoCreateInstance(__uuidof(MMDeviceEnumerator),nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(&a->enumerator))))return fail();
    if(!a->ok(a->enumerator->GetDefaultAudioEndpoint(eRender,eMultimedia,&a->device)))return fail();
    if(!a->ok(a->device->Activate(__uuidof(IAudioClient),CLSCTX_INPROC_SERVER,nullptr,reinterpret_cast<void**>(&a->client))))return fail();
    WAVEFORMATEX format{};
    format.wFormatTag=WAVE_FORMAT_IEEE_FLOAT;format.nChannels=WORD(channels);format.nSamplesPerSec=rate;
    format.wBitsPerSample=32;format.nBlockAlign=WORD(channels*4);format.nAvgBytesPerSec=rate*format.nBlockAlign;
    // Shared mode: Windows performs format conversion. No exclusive access or loopback.
    const DWORD flags=AUDCLNT_STREAMFLAGS_EVENTCALLBACK|AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM|
                  AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY|AUDCLNT_STREAMFLAGS_NOPERSIST;
    if(!a->ok(a->client->Initialize(AUDCLNT_SHAREMODE_SHARED,flags,1000000,0,&format,nullptr)))return fail();
    a->event=CreateEventW(nullptr,FALSE,FALSE,nullptr);
    if(!a->event){a->last=HRESULT_FROM_WIN32(GetLastError());return fail();}
    if(!a->ok(a->client->SetEventHandle(a->event)))return fail();
    if(!a->ok(a->client->GetBufferSize(&a->capacity)))return fail();
    if(!a->ok(a->client->GetService(IID_PPV_ARGS(&a->render))))return fail();
    a->channels=channels;
    DWORD task=0;a->mmcss=AvSetMmThreadCharacteristicsW(L"Audio",&task);
    if(error)*error=S_OK;
    return a;
}
int bfx_audio_write(void* h,const float* data,uint32_t frames,uint32_t timeout){
    auto* a=static_cast<Audio*>(h);
    if(!a||(!data&&frames)||frames>65536)return -1;
    if(!frames)return 0;
    UINT32 padding=0;
    if(!a->ok(a->client->GetCurrentPadding(&padding)))return -1;
    if(padding>=a->capacity){
        DWORD result=WaitForSingleObject(a->event,std::min(timeout,1000u));
        if(result==WAIT_TIMEOUT)return 0;
        if(result!=WAIT_OBJECT_0){a->last=HRESULT_FROM_WIN32(GetLastError());return -1;}
        if(!a->ok(a->client->GetCurrentPadding(&padding)))return -1;
        if(padding>=a->capacity)return 0;
    }
    UINT32 n=std::min(frames,a->capacity-padding);
    BYTE* buffer=nullptr;
    if(!a->ok(a->render->GetBuffer(n,&buffer)))return -1;
    std::memcpy(buffer,data,std::size_t(n)*a->channels*sizeof(float));
    if(!a->ok(a->render->ReleaseBuffer(n,0)))return -1;
    if(!a->started){
        if(!a->ok(a->client->Start()))return -1;
        a->started=true;
    }
    return int(n);
}
int bfx_audio_padding(void* h){
    auto* a=static_cast<Audio*>(h);if(!a)return -1;
    UINT32 p=0;return a->ok(a->client->GetCurrentPadding(&p))?int(p):-1;
}
int32_t bfx_audio_error(void* h){return h?static_cast<Audio*>(h)->last:E_POINTER;}
void bfx_audio_close(void* h){delete static_cast<Audio*>(h);}
#else
void* bfx_audio_open(uint32_t,uint32_t,int32_t* error){if(error)*error=-1;return nullptr;}
int bfx_audio_write(void*,const float*,uint32_t,uint32_t){return -1;}
int bfx_audio_padding(void*){return -1;}
int32_t bfx_audio_error(void*){return -1;}
void bfx_audio_close(void*){}
#endif
