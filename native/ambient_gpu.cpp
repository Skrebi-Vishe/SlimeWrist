// SlimeWrist: small GPU colour reducer. Public API references in native/README.md.
#define NOMINMAX
#include <windows.h>
#include <roapi.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <d3dcompiler.h>
#include <windows.graphics.capture.interop.h>
#include <windows.graphics.directx.direct3d11.interop.h>
#include <winrt/Windows.Foundation.Metadata.h>
#include <winrt/Windows.Graphics.Capture.h>
#include <winrt/Windows.Graphics.DirectX.Direct3D11.h>
#include <array>
#include <atomic>
#include <memory>
#include <mutex>
#include <string>
#include <chrono>
#include <algorithm>
#include <vector>
#include <cmath>
#include <emmintrin.h>
using winrt::com_ptr;
using namespace winrt::Windows::Graphics::Capture;
using namespace winrt::Windows::Graphics::DirectX;
using namespace winrt::Windows::Graphics::DirectX::Direct3D11;
using Access=::Windows::Graphics::DirectX::Direct3D11::IDirect3DDxgiInterfaceAccess;
using winrt::Windows::Foundation::Metadata::ApiInformation;
static thread_local std::string error_text;
static thread_local const char* wgc_stage="";
static void failed(){try{throw;}catch(winrt::hresult_error const& e){error_text=winrt::to_string(e.message());}
 catch(std::exception const& e){error_text=e.what();}catch(...){error_text="Native ambient error";}}
static const char* shader=R"HLSL(
Texture2D<float4> Source:register(t0); SamplerState Linear:register(s0);
RWStructuredBuffer<float4> Result:register(u0);
cbuffer Params:register(b0){float4 Crop;float4 Exclude;uint Decode;uint W;uint H;uint Rotate;float4 Tint;};
groupshared float4 Acc[32];
float3 gamma(float3 c){return lerp(c*12.92,1.055*pow(max(c,0),1.0/2.4)-.055,step(.0031308,c));}
[numthreads(32,1,1)] void Reduce(uint tid:SV_GroupIndex,uint3 zone:SV_GroupID){
 float2 local=(float2(tid%8,tid/8)+.5)/float2(8,4);
 float2 uv=lerp(Crop.xy,Crop.zw,(float2(zone.xy)+local)/float2(6,4));
 bool masked=all(uv>=Exclude.xy)&&all(uv<=Exclude.zw);
 float2 sourceUV=Rotate==2?float2(uv.y,1-uv.x):Rotate==3?1-uv:Rotate==4?float2(1-uv.y,uv.x):uv;
 float3 c=Source.SampleLevel(Linear,sourceUV,0).rgb;if(Decode!=0)c=gamma(c);
 Acc[tid]=masked?float4(0,0,0,0):float4(c,1);GroupMemoryBarrierWithGroupSync();
 for(uint step=16;step>0;step>>=1){if(tid<step)Acc[tid]+=Acc[tid+step];GroupMemoryBarrierWithGroupSync();}
 if(tid==0){float4 v=Acc[0];Result[zone.y*6+zone.x]=v.w>0?float4(v.rgb/v.w,1):float4(0,0,0,0);}
}
Texture2D<float4> Lighting:register(t1);
RWTexture2D<float4> Background:register(u1);
float4 cubic(float t){float t2=t*t,t3=t2*t;return float4(-.5*t+t2-.5*t3,1-2.5*t2+1.5*t3,.5*t+2*t2-1.5*t3,-.5*t2+.5*t3);}
float3 light_at(float2 uv){float2 p=uv*float2(5,3);int2 cell=int2(floor(p));float4 wx=cubic(frac(p.x)),wy=cubic(frac(p.y));float3 color=0;
 [unroll]for(int j=0;j<4;j++){[unroll]for(int i=0;i<4;i++)color+=Lighting.Load(int3(clamp(cell+int2(i-1,j-1),int2(0,0),int2(5,3)),0)).rgb*wx[i]*wy[j];}return saturate(color);}

[numthreads(8,8,1)] void Draw(uint3 id:SV_DispatchThreadID){
 if(id.x>=W||id.y>=H)return;
 float y=saturate(id.y/900.0);float3 a=float3(17,23,34),b=float3(24,29,42),c=float3(20,27,39);
 float3 base=y<.55?lerp(a,b,y/.55):lerp(b,c,(y-.55)/.45);
 float2 uv=float2(id.xy)/max(float2(W,H)-1,1);
 float2 lightUV=lerp(.5/float2(6,4),1-.5/float2(6,4),uv);
 float3 light=light_at(uv);
 float3 chroma=max(0,light-min(light.r,min(light.g,light.b)));
 float alpha=max(chroma.r,max(chroma.g,chroma.b))*.14;
 float3 color=(base/255)*(1-alpha)+chroma*.14;
 uint n=(id.x*0x9e3779b9)^(id.y*0x85ebca6b);n=(n^(n>>16))*0x45d9f3b;
 float noise=((n^(n>>16))%1024)/1023.0-.5;
 color+=noise*.56/255.0;
 float2 q=abs(float2(id.xy)+.5-float2(W,H)*.5)-(float2(W,H)*.5-4);
 float dist=length(max(q,0))+min(max(q.x,q.y),0)-4;
 Background[id.xy]=float4(saturate(color),saturate(.5-dist));
}
)HLSL";
struct Params{float crop[4],exclude[4];unsigned decode,w,h,rotate;float tint[4];};
struct Engine;
struct Reduction {
 struct Slot{com_ptr<ID3D11Buffer> gpu,cpu;com_ptr<ID3D11UnorderedAccessView> view;com_ptr<ID3D11Query> query;bool pending=false;float crop[4]{};};
 std::array<Slot,3> slots;unsigned write=0,read=0;
 void init(ID3D11Device* d){for(auto& s:slots){D3D11_BUFFER_DESC b{};b.ByteWidth=384;b.Usage=D3D11_USAGE_DEFAULT;
  b.BindFlags=D3D11_BIND_UNORDERED_ACCESS;b.MiscFlags=D3D11_RESOURCE_MISC_BUFFER_STRUCTURED;b.StructureByteStride=16;
  winrt::check_hresult(d->CreateBuffer(&b,nullptr,s.gpu.put()));
  D3D11_UNORDERED_ACCESS_VIEW_DESC u{};u.ViewDimension=D3D11_UAV_DIMENSION_BUFFER;u.Buffer.NumElements=24;
  winrt::check_hresult(d->CreateUnorderedAccessView(s.gpu.get(),&u,s.view.put()));
  b.Usage=D3D11_USAGE_STAGING;b.BindFlags=0;b.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
  winrt::check_hresult(d->CreateBuffer(&b,nullptr,s.cpu.put()));
  D3D11_QUERY_DESC q{D3D11_QUERY_EVENT,0};winrt::check_hresult(d->CreateQuery(&q,s.query.put()));}}
 bool run(Engine&,ID3D11ShaderResourceView*,const float*,const float*,float*,unsigned=0,float* result_crop=nullptr);
};
struct Engine {
 com_ptr<ID3D11Device> device;com_ptr<ID3D11DeviceContext> context;
 com_ptr<ID3D11ComputeShader> reduce,draw;com_ptr<ID3D11Buffer> constants;com_ptr<ID3D11SamplerState> sampler;
 com_ptr<ID3D11Texture2D> background,fixture,lighting;com_ptr<ID3D11UnorderedAccessView> background_view;
 com_ptr<ID3D11ShaderResourceView> fixture_view,lighting_view;unsigned bw=0,bh=0;
 std::mutex mutex;Reduction reduction;
 Engine(int adapter){com_ptr<IDXGIAdapter1> gpu;com_ptr<IDXGIFactory1> factory;
  if(adapter>=0){winrt::check_hresult(CreateDXGIFactory1(__uuidof(IDXGIFactory1),factory.put_void()));winrt::check_hresult(factory->EnumAdapters1(adapter,gpu.put()));}
  D3D_FEATURE_LEVEL level;winrt::check_hresult(D3D11CreateDevice(gpu.get(),gpu?D3D_DRIVER_TYPE_UNKNOWN:D3D_DRIVER_TYPE_HARDWARE,nullptr,
   D3D11_CREATE_DEVICE_BGRA_SUPPORT,nullptr,0,D3D11_SDK_VERSION,device.put(),&level,context.put()));
  for(auto name:{"Reduce","Draw"}){com_ptr<ID3DBlob> code,errors;
   HRESULT hr=D3DCompile(shader,strlen(shader),nullptr,nullptr,nullptr,name,"cs_5_0",D3DCOMPILE_OPTIMIZATION_LEVEL3,0,code.put(),errors.put());
   if(FAILED(hr)){if(errors)throw std::runtime_error(std::string((char*)errors->GetBufferPointer(),errors->GetBufferSize()));winrt::check_hresult(hr);}
   winrt::check_hresult(device->CreateComputeShader(code->GetBufferPointer(),code->GetBufferSize(),nullptr,strcmp(name,"Reduce")==0?reduce.put():draw.put()));}
  D3D11_BUFFER_DESC b{};b.ByteWidth=sizeof(Params);b.Usage=D3D11_USAGE_DEFAULT;b.BindFlags=D3D11_BIND_CONSTANT_BUFFER;
  winrt::check_hresult(device->CreateBuffer(&b,nullptr,constants.put()));
  D3D11_SAMPLER_DESC s{};s.Filter=D3D11_FILTER_MIN_MAG_MIP_LINEAR;s.AddressU=s.AddressV=s.AddressW=D3D11_TEXTURE_ADDRESS_CLAMP;s.MaxLOD=D3D11_FLOAT32_MAX;
  winrt::check_hresult(device->CreateSamplerState(&s,sampler.put()));reduction.init(device.get());
  D3D11_TEXTURE2D_DESC lights{};lights.Width=6;lights.Height=4;lights.MipLevels=lights.ArraySize=lights.SampleDesc.Count=1;
  lights.Format=DXGI_FORMAT_R32G32B32A32_FLOAT;lights.BindFlags=D3D11_BIND_SHADER_RESOURCE;
  winrt::check_hresult(device->CreateTexture2D(&lights,nullptr,lighting.put()));
  winrt::check_hresult(device->CreateShaderResourceView(lighting.get(),nullptr,lighting_view.put()));
 }
 void draw_background(unsigned w,unsigned h,const float* rgb,bool spatial=false){
  if(!w||!h||w>2048||h>4096)throw std::runtime_error("Invalid background size");
  if(w!=bw||h!=bh){background_view=nullptr;background=nullptr;D3D11_TEXTURE2D_DESC t{};t.Width=w;t.Height=h;t.MipLevels=t.ArraySize=1;
   t.Format=DXGI_FORMAT_R8G8B8A8_UNORM;t.SampleDesc.Count=1;t.BindFlags=D3D11_BIND_UNORDERED_ACCESS|D3D11_BIND_SHADER_RESOURCE;
   t.MiscFlags=D3D11_RESOURCE_MISC_SHARED;winrt::check_hresult(device->CreateTexture2D(&t,nullptr,background.put()));
   winrt::check_hresult(device->CreateUnorderedAccessView(background.get(),nullptr,background_view.put()));bw=w;bh=h;}
  float colors[96]{};for(unsigned i=0;i<24;i++){
   memcpy(colors+i*4,rgb+(spatial?i*4:0),12);colors[i*4+3]=1;}
  context->UpdateSubresource(lighting.get(),0,nullptr,colors,6*16,0);
  auto light=lighting_view.get();auto linear=sampler.get();
  context->CSSetShaderResources(1,1,&light);context->CSSetSamplers(0,1,&linear);
  Params p{};p.w=w;p.h=h;context->UpdateSubresource(constants.get(),0,nullptr,&p,0,0);
  auto cb=constants.get();auto u=background_view.get();context->CSSetConstantBuffers(0,1,&cb);context->CSSetUnorderedAccessViews(1,1,&u,nullptr);
  context->CSSetShader(draw.get(),nullptr,0);context->Dispatch((w+7)/8,(h+7)/8,1);
  u=nullptr;light=nullptr;context->CSSetShaderResources(1,1,&light);context->CSSetUnorderedAccessViews(1,1,&u,nullptr);context->CSSetShader(nullptr,nullptr,0);context->Flush();
 }
};
bool Reduction::run(Engine& e,ID3D11ShaderResourceView* source,const float* crop,const float* exclude,float* output,unsigned rotate,float* result_crop){
 auto c=e.context.get();bool ready=false;auto& old=slots[read];
 if(old.pending&&c->GetData(old.query.get(),nullptr,0,D3D11_ASYNC_GETDATA_DONOTFLUSH)==S_OK){D3D11_MAPPED_SUBRESOURCE m{};
  HRESULT hr=c->Map(old.cpu.get(),0,D3D11_MAP_READ,D3D11_MAP_FLAG_DO_NOT_WAIT,&m);
  if(SUCCEEDED(hr)){memcpy(output,m.pData,384);if(result_crop)memcpy(result_crop,old.crop,16);c->Unmap(old.cpu.get(),0);old.pending=false;read=(read+1)%3;ready=true;}
  else if(hr!=DXGI_ERROR_WAS_STILL_DRAWING)winrt::check_hresult(hr);}
 auto& next=slots[write];if(!next.pending){memcpy(next.crop,crop,16);Params p{};p.rotate=rotate;memcpy(p.crop,crop,16);memcpy(p.exclude,exclude,16);
  D3D11_SHADER_RESOURCE_VIEW_DESC desc;source->GetDesc(&desc);
  p.decode=desc.Format==DXGI_FORMAT_R8G8B8A8_UNORM_SRGB||desc.Format==DXGI_FORMAT_B8G8R8A8_UNORM_SRGB;
  c->UpdateSubresource(e.constants.get(),0,nullptr,&p,0,0);auto cb=e.constants.get();auto s=e.sampler.get();auto u=next.view.get();
  c->CSSetShader(e.reduce.get(),nullptr,0);c->CSSetConstantBuffers(0,1,&cb);c->CSSetSamplers(0,1,&s);
  c->CSSetShaderResources(0,1,&source);c->CSSetUnorderedAccessViews(0,1,&u,nullptr);c->Dispatch(6,4,1);
  u=nullptr;source=nullptr;c->CSSetUnorderedAccessViews(0,1,&u,nullptr);c->CSSetShaderResources(0,1,&source);c->CSSetShader(nullptr,nullptr,0);
  c->CopyResource(next.cpu.get(),next.gpu.get());c->End(next.query.get());c->Flush();next.pending=true;write=(write+1)%3;}
 return ready;
}
using EH=std::shared_ptr<Engine>;
struct Capture:std::enable_shared_from_this<Capture>{
 EH engine;GraphicsCaptureItem item{nullptr};Direct3D11CaptureFramePool pool{nullptr};GraphicsCaptureSession session{nullptr};
 winrt::event_token token{};com_ptr<ID3D11Texture2D> cached;com_ptr<ID3D11ShaderResourceView> view;
 std::atomic<bool> closed{false};Reduction reduction;winrt::Windows::Graphics::SizeInt32 size{};
 std::chrono::steady_clock::time_point last_copy{};
 Capture(EH e):engine(e){reduction.init(e->device.get());}
 void start(HWND hwnd){
  wgc_stage="ActivationFactory";
  auto factory=winrt::get_activation_factory<GraphicsCaptureItem,IGraphicsCaptureItemInterop>();
  wgc_stage="CreateForWindow";
  winrt::check_hresult(factory->CreateForWindow(hwnd,winrt::guid_of<GraphicsCaptureItem>(),winrt::put_abi(item)));
  wgc_stage="WinRT device";
  auto dx=engine->device.as<IDXGIDevice>();com_ptr<IInspectable> inspectable;
  winrt::check_hresult(CreateDirect3D11DeviceFromDXGIDevice(dx.get(),inspectable.put()));auto wd=inspectable.as<IDirect3DDevice>();
  size=item.Size();
  if(size.Width<=0||size.Height<=0||size.Width>8192||size.Height>8192)throw std::runtime_error("Invalid capture dimensions: "+std::to_string(size.Width)+" x "+std::to_string(size.Height));
  wgc_stage="FramePool";
  pool=Direct3D11CaptureFramePool::CreateFreeThreaded(wd,DirectXPixelFormat::B8G8R8A8UIntNormalized,2,size);
  wgc_stage="CaptureSession";
  session=pool.CreateCaptureSession(item);
  if(ApiInformation::IsPropertyPresent(L"Windows.Graphics.Capture.GraphicsCaptureSession",L"IsCursorCaptureEnabled"))session.IsCursorCaptureEnabled(false);
  if(ApiInformation::IsPropertyPresent(L"Windows.Graphics.Capture.GraphicsCaptureSession",L"MinUpdateInterval"))session.MinUpdateInterval(std::chrono::milliseconds(33));
  auto weak=weak_from_this();token=pool.FrameArrived([weak,wd](auto const& sender,auto const&){if(auto self=weak.lock()){
   if(self->closed)return;try{auto frame=sender.TryGetNextFrame();if(!frame)return;auto dimensions=frame.ContentSize();
    com_ptr<ID3D11Texture2D> texture;auto access=frame.Surface().template as<Access>();
    winrt::check_hresult(access->GetInterface(__uuidof(ID3D11Texture2D),texture.put_void()));
    {std::lock_guard<std::mutex> guard(self->engine->mutex);
     auto now=std::chrono::steady_clock::now();
     if(dimensions.Width==self->size.Width&&dimensions.Height==self->size.Height&&now-self->last_copy<std::chrono::milliseconds(33)){frame.Close();return;}
     self->last_copy=now;D3D11_TEXTURE2D_DESC desc{};texture->GetDesc(&desc);
     D3D11_TEXTURE2D_DESC previous{};if(self->cached)self->cached->GetDesc(&previous);
     if(!self->cached||desc.Width!=previous.Width||desc.Height!=previous.Height){self->view=nullptr;self->cached=nullptr;
      desc.BindFlags=D3D11_BIND_SHADER_RESOURCE;desc.MiscFlags=desc.CPUAccessFlags=0;desc.Usage=D3D11_USAGE_DEFAULT;
      winrt::check_hresult(self->engine->device->CreateTexture2D(&desc,nullptr,self->cached.put()));
      winrt::check_hresult(self->engine->device->CreateShaderResourceView(self->cached.get(),nullptr,self->view.put()));}
     self->engine->context->CopyResource(self->cached.get(),texture.get());}
    frame.Close();if(dimensions.Width!=self->size.Width||dimensions.Height!=self->size.Height){self->size=dimensions;sender.Recreate(wd,DirectXPixelFormat::B8G8R8A8UIntNormalized,2,dimensions);}
   }catch(...){}}});wgc_stage="StartCapture";session.StartCapture();
 }
 void close(){if(closed.exchange(true))return;try{if(pool)pool.FrameArrived(token);if(session)session.Close();if(pool)pool.Close();}catch(...){}}
 ~Capture(){close();}
};
using CH=std::shared_ptr<Capture>;
#define API extern "C" __declspec(dllexport)
API int sw_gpu_version(){return 3;}
API const char* sw_gpu_error(){return error_text.c_str();}
API int sw_thread_init(){HRESULT hr=RoInitialize(RO_INIT_MULTITHREADED);return SUCCEEDED(hr)?1:0;}
API void sw_thread_uninit(){RoUninitialize();}
API void* sw_gpu_create(int adapter){try{return new EH(std::make_shared<Engine>(adapter));}catch(...){failed();return nullptr;}}
API void sw_gpu_destroy(void* h){delete static_cast<EH*>(h);}
API void* sw_gpu_device(void* h){return (*static_cast<EH*>(h))->device.get();}
API int sw_gpu_sample(void* h,void* srv,const float* crop,const float* mask,float* out){try{auto e=*static_cast<EH*>(h);std::lock_guard<std::mutex> g(e->mutex);
 return e->reduction.run(*e,static_cast<ID3D11ShaderResourceView*>(srv),crop,mask,out)?1:0;}catch(...){failed();return -1;}}
API void* sw_wgc_open(void* h,void* hwnd){try{auto s=std::make_shared<Capture>(*static_cast<EH*>(h));s->start(static_cast<HWND>(hwnd));return new CH(s);}catch(...){failed();error_text=std::string(wgc_stage)+": "+error_text;return nullptr;}}
API void sw_wgc_close(void* h){auto p=static_cast<CH*>(h);(*p)->close();delete p;}
API int sw_wgc_sample(void* h,const float* crop,float* out){try{auto s=*static_cast<CH*>(h);std::lock_guard<std::mutex> g(s->engine->mutex);
 if(!s->view)return 0;float mask[4]={-2,-2,-1,-1};return s->reduction.run(*s->engine,s->view.get(),crop,mask,out)?1:0;}catch(...){failed();return -1;}}
API void* sw_gpu_background(void* h,unsigned w,unsigned ht,const float* rgb){try{auto e=*static_cast<EH*>(h);std::lock_guard<std::mutex> g(e->mutex);
 e->draw_background(w,ht,rgb);return e->background.get();}catch(...){failed();return nullptr;}}
API void* sw_gpu_background_field(void* h,unsigned w,unsigned ht,const float* colors){try{auto e=*static_cast<EH*>(h);std::lock_guard<std::mutex> g(e->mutex);
 e->draw_background(w,ht,colors,true);return e->background.get();}catch(...){failed();return nullptr;}}
// Diagnostics create their own texture; never capture a desktop or VR frame.
API void* sw_gpu_fixture(void* h,unsigned w,unsigned ht,const unsigned char* rgba){try{auto e=*static_cast<EH*>(h);std::lock_guard<std::mutex> g(e->mutex);
 if(!w||!ht||w>4096||ht>4096)return nullptr;e->fixture_view=nullptr;e->fixture=nullptr;
 D3D11_TEXTURE2D_DESC t{};t.Width=w;t.Height=ht;t.MipLevels=t.ArraySize=1;t.Format=DXGI_FORMAT_R8G8B8A8_UNORM;t.SampleDesc.Count=1;t.BindFlags=D3D11_BIND_SHADER_RESOURCE;
 D3D11_SUBRESOURCE_DATA data{rgba,w*4,0};winrt::check_hresult(e->device->CreateTexture2D(&t,&data,e->fixture.put()));
 winrt::check_hresult(e->device->CreateShaderResourceView(e->fixture.get(),nullptr,e->fixture_view.put()));return e->fixture_view.get();}catch(...){failed();return nullptr;}}
API int sw_gpu_test_pixel(void* h,unsigned x,unsigned y,unsigned char* rgba){try{
 auto e=*static_cast<EH*>(h);std::lock_guard<std::mutex> g(e->mutex);
 if(!e->background||x>=e->bw||y>=e->bh)return -1;
 D3D11_TEXTURE2D_DESC d{};d.Width=d.Height=d.MipLevels=d.ArraySize=d.SampleDesc.Count=1;
 d.Format=DXGI_FORMAT_R8G8B8A8_UNORM;d.Usage=D3D11_USAGE_STAGING;d.CPUAccessFlags=D3D11_CPU_ACCESS_READ;
 com_ptr<ID3D11Texture2D> readback;winrt::check_hresult(e->device->CreateTexture2D(&d,nullptr,readback.put()));
 D3D11_BOX box{x,y,0,x+1,y+1,1};e->context->CopySubresourceRegion(readback.get(),0,0,0,0,e->background.get(),0,&box);
 D3D11_MAPPED_SUBRESOURCE m{};winrt::check_hresult(e->context->Map(readback.get(),0,D3D11_MAP_READ,0,&m));
 memcpy(rgba,m.pData,4);e->context->Unmap(readback.get(),0);return 1;
 }catch(...){failed();return -1;}}

// Default desktop capture: GPU desktop duplication, never a foreign repaint.
struct DesktopCapture {
 EH engine;com_ptr<IDXGIOutputDuplication> duplication;DXGI_OUTPUT_DESC output{};
 com_ptr<ID3D11Texture2D> cached;com_ptr<ID3D11ShaderResourceView> view;Reduction reduction;
 DesktopCapture(EH e,HMONITOR monitor):engine(e){
  auto dx=e->device.as<IDXGIDevice>();com_ptr<IDXGIAdapter> adapter;winrt::check_hresult(dx->GetAdapter(adapter.put()));
  bool found=false;
  for(unsigned i=0;;i++){com_ptr<IDXGIOutput> item;HRESULT hr=adapter->EnumOutputs(i,item.put());if(hr==DXGI_ERROR_NOT_FOUND)break;winrt::check_hresult(hr);
   DXGI_OUTPUT_DESC desc{};winrt::check_hresult(item->GetDesc(&desc));if(monitor&&desc.Monitor!=monitor)continue;
   auto modern=item.as<IDXGIOutput1>();winrt::check_hresult(modern->DuplicateOutput(e->device.get(),duplication.put()));output=desc;found=true;break;}
  if(!found)throw std::runtime_error("Desktop output is on another adapter or unavailable");reduction.init(e->device.get());
 }
 bool sample(const float* crop,const float* mask,float* out,float* actual_crop){
  DXGI_OUTDUPL_FRAME_INFO info{};com_ptr<IDXGIResource> resource;
  HRESULT hr=duplication->AcquireNextFrame(0,&info,resource.put());
  if(hr!=DXGI_ERROR_WAIT_TIMEOUT){winrt::check_hresult(hr);try{
   if(!cached||info.LastPresentTime.QuadPart){auto texture=resource.as<ID3D11Texture2D>();D3D11_TEXTURE2D_DESC desc{};texture->GetDesc(&desc);
    D3D11_TEXTURE2D_DESC previous{};if(cached)cached->GetDesc(&previous);
    if(!cached||desc.Width!=previous.Width||desc.Height!=previous.Height){view=nullptr;cached=nullptr;desc.BindFlags=D3D11_BIND_SHADER_RESOURCE;
     desc.MiscFlags=desc.CPUAccessFlags=0;desc.Usage=D3D11_USAGE_DEFAULT;winrt::check_hresult(engine->device->CreateTexture2D(&desc,nullptr,cached.put()));
     winrt::check_hresult(engine->device->CreateShaderResourceView(cached.get(),nullptr,view.put()));}
    engine->context->CopyResource(cached.get(),texture.get());}
  }catch(...){duplication->ReleaseFrame();throw;}winrt::check_hresult(duplication->ReleaseFrame());}
  return view&&reduction.run(*engine,view.get(),crop,mask,out,output.Rotation,actual_crop);
 }
};
API void* sw_desktop_open(void* h,void* monitor,long* rect){try{auto result=std::make_unique<DesktopCapture>(*static_cast<EH*>(h),static_cast<HMONITOR>(monitor));
 auto r=result->output.DesktopCoordinates;rect[0]=r.left;rect[1]=r.top;rect[2]=r.right;rect[3]=r.bottom;return result.release();}catch(...){failed();return nullptr;}}
API void sw_desktop_close(void* h){delete static_cast<DesktopCapture*>(h);}
API int sw_desktop_sample(void* h,const float* crop,const float* mask,float* out,float* actual_crop){try{auto s=static_cast<DesktopCapture*>(h);std::lock_guard<std::mutex> guard(s->engine->mutex);
 return s->sample(crop,mask,out,actual_crop)?1:0;}catch(...){failed();return -1;}}

// Full-resolution CPU material. Runs in a worker, never in Qt's paint event.
// Float cubic interpolation precedes the one and only 8-bit quantisation.
static std::array<float,4> weights(float t){float t2=t*t,t3=t2*t;return {-.5f*t+t2-.5f*t3,1-2.5f*t2+1.5f*t3,.5f*t+2*t2-1.5f*t3,-.5f*t2+.5f*t3};}

static inline float grain(unsigned x,unsigned y){uint32_t n=(x*0x9e3779b9u)^(y*0x85ebca6bu);n=(n^(n>>16))*0x45d9f3bu;n^=n>>16;return (float(n&1023)/1023.f-.5f)*.56f;}
static inline __m128 polynomial(const float* c,__m128 t){return _mm_add_ps(_mm_mul_ps(_mm_add_ps(_mm_mul_ps(_mm_add_ps(_mm_mul_ps(_mm_set1_ps(c[3]),t),_mm_set1_ps(c[2])),t),_mm_set1_ps(c[1])),t),_mm_set1_ps(c[0]));}
API int sw_cpu_render(unsigned w,unsigned h,float dpr,const float* field,unsigned char* pixels){try{
 if(!w||!h||uint64_t(w)*h>16777216||dpr<.5f||dpr>8)throw std::runtime_error("Invalid material dimensions");
 const auto zero=_mm_setzero_ps(),one=_mm_set1_ps(1.f),strength=_mm_set1_ps(.14f),scale=_mm_set1_ps(255*.14f);
 float step=5.f/std::max(1u,w-1);
 for(unsigned y=0;y<h;y++){
  float v=y*3.f/std::max(1u,h-1);int cell=int(v);auto wy=weights(v-cell);float row[6][3]{};
  for(int col=0;col<6;col++)for(int c=0;c<3;c++)for(int j=0;j<4;j++)row[col][c]+=field[(std::clamp(cell+j-1,0,3)*6+col)*4+c]*wy[j];
  float t=std::min(1.f,y/(900.f*dpr));float base[3];const float a[3]={17,23,34},b[3]={24,29,42},end[3]={20,27,39};
  for(int c=0;c<3;c++)base[c]=t<.55f?a[c]+(b[c]-a[c])*(t/.55f):b[c]+(end[c]-b[c])*((t-.55f)/.45f);
  __m128 br=_mm_set1_ps(base[0]),bg=_mm_set1_ps(base[1]),bb=_mm_set1_ps(base[2]);
  for(int segment=0;segment<5;segment++){
   float coeff[3][4];for(int c=0;c<3;c++){float p0=row[std::max(0,segment-1)][c],p1=row[segment][c],p2=row[segment+1][c],p3=row[std::min(5,segment+2)][c];
    coeff[c][0]=p1;coeff[c][1]=.5f*(-p0+p2);coeff[c][2]=.5f*(2*p0-5*p1+4*p2-p3);coeff[c][3]=.5f*(-p0+3*p1-3*p2+p3);}
   unsigned first=unsigned(std::ceil(segment/step)),last=segment==4?w:unsigned(std::ceil((segment+1)/step));
   unsigned x=first;
   for(;x+3<last;x+=4){float tx=x*step-segment;auto u=_mm_set_ps(tx+3*step,tx+2*step,tx+step,tx);
    auto r=_mm_min_ps(one,_mm_max_ps(zero,polynomial(coeff[0],u))),g=_mm_min_ps(one,_mm_max_ps(zero,polynomial(coeff[1],u))),bcol=_mm_min_ps(one,_mm_max_ps(zero,polynomial(coeff[2],u)));
    auto low=_mm_min_ps(r,_mm_min_ps(g,bcol)),high=_mm_max_ps(r,_mm_max_ps(g,bcol));auto opacity=_mm_sub_ps(one,_mm_mul_ps(_mm_sub_ps(high,low),strength));
    auto noise=_mm_set_ps(.5f+grain(x+3,y),.5f+grain(x+2,y),.5f+grain(x+1,y),.5f+grain(x,y));
    auto red=_mm_cvttps_epi32(_mm_add_ps(noise,_mm_add_ps(_mm_mul_ps(br,opacity),_mm_mul_ps(_mm_sub_ps(r,low),scale))));
    auto green=_mm_cvttps_epi32(_mm_add_ps(noise,_mm_add_ps(_mm_mul_ps(bg,opacity),_mm_mul_ps(_mm_sub_ps(g,low),scale))));
    auto blue=_mm_cvttps_epi32(_mm_add_ps(noise,_mm_add_ps(_mm_mul_ps(bb,opacity),_mm_mul_ps(_mm_sub_ps(bcol,low),scale))));
    auto rgba=_mm_or_si128(_mm_set1_epi32(int(0xff000000u)),_mm_or_si128(blue,_mm_or_si128(_mm_slli_epi32(green,8),_mm_slli_epi32(red,16))));
    _mm_storeu_si128(reinterpret_cast<__m128i*>(pixels+(uint64_t(y)*w+x)*4),rgba);
   }
   for(;x<last;x++){float u=x*step-segment,light[3];for(int c=0;c<3;c++)light[c]=std::clamp(((coeff[c][3]*u+coeff[c][2])*u+coeff[c][1])*u+coeff[c][0],0.f,1.f);
    float low=std::min(light[0],std::min(light[1],light[2])),high=std::max(light[0],std::max(light[1],light[2]));float opacity=1-(high-low)*.14f;
    auto out=pixels+(uint64_t(y)*w+x)*4;float noise=.5f+grain(x,y);for(int c=0;c<3;c++)out[2-c]=static_cast<unsigned char>(base[c]*opacity+(light[c]-low)*(.14f*255)+noise);out[3]=255;}
  }
 }
 return 1;
}catch(...){failed();return -1;}}
