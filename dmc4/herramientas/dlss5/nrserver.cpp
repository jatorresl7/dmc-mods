// nrserver: proceso de 64 bits que aplica DLSS 5 Neural Rendering (feature 18 de NGX) a cada imagen
// que le manda el juego (32 bits) por texturas compartidas. Mismo camino oficial que nrtest:
// núcleo NGX del driver (_nvngx.dll) -> nvngx_dlssnr.dll desde la carpeta del modelo.
//
// Uso: nrserver.exe <pid_juego> <handle_entrada> <handle_salida> <ancho> <alto> <carpeta_modelo>
// Sincronización por eventos con nombre y memoria compartida "Local\\dlss5nr_ctl".
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d12.h>
#include <dxgi1_4.h>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <string>
#include "ngx/nvsdk_ngx_defs.h"
#include "ngx/nvsdk_ngx_params.h"
#include "dlss5_shared.h"
#include <d3dcompiler.h>

// Shader de amplificación: O = A + k*(B - A)
static const char* kAmpHlsl =
	"Texture2D<float4> A : register(t0); Texture2D<float4> B : register(t1);"
	"RWTexture2D<float4> O : register(u0); RWTexture2D<float> Hst : register(u1);"
	"cbuffer C : register(b0) { float k; float col; uint W; uint H; float alpha; };"
	"float Y(float3 c) { return dot(c, float3(0.2126, 0.7152, 0.0722)); }"
	// factor de luz que aplica DLSS 5 (amplificado y acotado) en un píxel
	"float R(int2 p) { p = clamp(p, int2(0,0), int2(W-1,H-1)); float ya = Y(A[p].rgb), yb = Y(B[p].rgb);"
	"  float yo = clamp(ya + k * (yb - ya), ya * 0.55, ya * 1.6 + 0.03); return yo / max(ya, 0.004); }"
	"[numthreads(8,8,1)] void main(uint3 id : SV_DispatchThreadID) {"
	"  int2 c = int2(id.xy); if (c.x >= (int)W || c.y >= (int)H) return;"
	"  float3 a = A[c].rgb, b = B[c].rgb;"
	"  float r = R(c), rmin = r, rmax = r;"
	"  [unroll] for (int y = -1; y <= 1; ++y) [unroll] for (int x = -1; x <= 1; ++x) { float n = R(c + int2(x,y)); rmin = min(rmin, n); rmax = max(rmax, n); }"
	// memoria temporal limitada al rango de la vecindad actual (sin vectores de movimiento: evita estelas)
	"  float h = Hst[c]; if (h <= 0) h = r;"
	"  float rs = lerp(r, clamp(h, rmin, rmax), alpha); Hst[c] = rs;"
	"  float3 lumOnly = a * rs;"
	"  float3 full = a + k * (b - a);"
	"  O[c] = float4(saturate(lerp(lumOnly, full, col)), 1); }";
using PFN_D3DCompile = HRESULT(WINAPI*)(LPCVOID, SIZE_T, LPCSTR, const D3D_SHADER_MACRO*, ID3DInclude*, LPCSTR, LPCSTR, UINT, UINT, ID3DBlob**, ID3DBlob**);

#pragma comment(lib, "d3d12.lib")
#pragma comment(lib, "dxgi.lib")

static FILE* g_log = nullptr;
static void L(const char* fmt, ...)
{
	if (!g_log) return;
	va_list a; va_start(a, fmt); vfprintf(g_log, fmt, a); va_end(a); fprintf(g_log, "\n"); fflush(g_log);
}
static void NVSDK_CONV NgxLog(const char* m, NVSDK_NGX_Logging_Level, NVSDK_NGX_Feature f) { L("[ngx f%d] %s", (int)f, m); }

using PFN_Init_Ext = NVSDK_NGX_Result(__cdecl*)(unsigned long long, const wchar_t*, ID3D12Device*, NVSDK_NGX_Version, const NVSDK_NGX_FeatureCommonInfo*);
using PFN_GetCap = NVSDK_NGX_Result(__cdecl*)(NVSDK_NGX_Parameter**);
using PFN_Create = NVSDK_NGX_Result(__cdecl*)(ID3D12GraphicsCommandList*, NVSDK_NGX_Feature, NVSDK_NGX_Parameter*, NVSDK_NGX_Handle**);
using PFN_Eval = NVSDK_NGX_Result(__cdecl*)(ID3D12GraphicsCommandList*, const NVSDK_NGX_Handle*, const NVSDK_NGX_Parameter*, void*);
using PFN_Release = NVSDK_NGX_Result(__cdecl*)(NVSDK_NGX_Handle*);
using PFN_Shutdown = NVSDK_NGX_Result(__cdecl*)(ID3D12Device*);

struct Gpu
{
	ID3D12Device* dev = nullptr; ID3D12CommandQueue* q = nullptr; ID3D12CommandAllocator* alloc = nullptr;
	ID3D12GraphicsCommandList* cl = nullptr; ID3D12Fence* fence = nullptr; UINT64 fv = 0; HANDLE ev = nullptr;
	void submit_wait()
	{
		cl->Close(); ID3D12CommandList* l[] = { cl }; q->ExecuteCommandLists(1, l);
		q->Signal(fence, ++fv); fence->SetEventOnCompletion(fv, ev); WaitForSingleObject(ev, INFINITE);
		alloc->Reset(); cl->Reset(alloc, nullptr);
	}
};

static ID3D12Resource* make_tex(Gpu& g, UINT w, UINT h, DXGI_FORMAT f, bool uav, D3D12_RESOURCE_STATES st)
{
	D3D12_HEAP_PROPERTIES hp = { D3D12_HEAP_TYPE_DEFAULT };
	D3D12_RESOURCE_DESC d = {}; d.Dimension = D3D12_RESOURCE_DIMENSION_TEXTURE2D; d.Width = w; d.Height = h; d.DepthOrArraySize = 1;
	d.MipLevels = 1; d.Format = f; d.SampleDesc.Count = 1; d.Flags = uav ? D3D12_RESOURCE_FLAG_ALLOW_UNORDERED_ACCESS : D3D12_RESOURCE_FLAG_NONE;
	ID3D12Resource* r = nullptr;
	g.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &d, st, nullptr, IID_PPV_ARGS(&r));
	return r;
}
static void barrier(Gpu& g, ID3D12Resource* r, D3D12_RESOURCE_STATES a, D3D12_RESOURCE_STATES b)
{
	D3D12_RESOURCE_BARRIER br = {}; br.Type = D3D12_RESOURCE_BARRIER_TYPE_TRANSITION; br.Transition.pResource = r;
	br.Transition.Subresource = D3D12_RESOURCE_BARRIER_ALL_SUBRESOURCES; br.Transition.StateBefore = a; br.Transition.StateAfter = b;
	g.cl->ResourceBarrier(1, &br);
}
// Rellena una textura con un valor constante (vía buffer de subida)
static void fill(Gpu& g, ID3D12Resource* tex, const void* px, UINT bpp)
{
	D3D12_RESOURCE_DESC d = tex->GetDesc(); D3D12_PLACED_SUBRESOURCE_FOOTPRINT fp; UINT64 total;
	g.dev->GetCopyableFootprints(&d, 0, 1, 0, &fp, nullptr, nullptr, &total);
	D3D12_HEAP_PROPERTIES hp = { D3D12_HEAP_TYPE_UPLOAD };
	D3D12_RESOURCE_DESC bd = {}; bd.Dimension = D3D12_RESOURCE_DIMENSION_BUFFER; bd.Width = total; bd.Height = 1; bd.DepthOrArraySize = 1;
	bd.MipLevels = 1; bd.SampleDesc.Count = 1; bd.Layout = D3D12_TEXTURE_LAYOUT_ROW_MAJOR;
	ID3D12Resource* up = nullptr;
	g.dev->CreateCommittedResource(&hp, D3D12_HEAP_FLAG_NONE, &bd, D3D12_RESOURCE_STATE_GENERIC_READ, nullptr, IID_PPV_ARGS(&up));
	uint8_t* p; up->Map(0, nullptr, (void**)&p);
	for (UINT y = 0; y < d.Height; ++y) for (UINT x = 0; x < (UINT)d.Width; ++x) memcpy(p + fp.Offset + (size_t)y * fp.Footprint.RowPitch + (size_t)x * bpp, px, bpp);
	up->Unmap(0, nullptr);
	D3D12_TEXTURE_COPY_LOCATION dst = { tex, D3D12_TEXTURE_COPY_TYPE_SUBRESOURCE_INDEX }; dst.SubresourceIndex = 0;
	D3D12_TEXTURE_COPY_LOCATION src = { up, D3D12_TEXTURE_COPY_TYPE_PLACED_FOOTPRINT }; src.PlacedFootprint = fp;
	g.cl->CopyTextureRegion(&dst, 0, 0, 0, &src, nullptr);
	g.submit_wait(); up->Release();
}

static int run(int argc, wchar_t** argv)
{
	if (argc < 7) return 2;
	DWORD ppid = wcstoul(argv[1], 0, 10);
	HANDLE srcIn = (HANDLE)(uintptr_t)_wcstoui64(argv[2], 0, 10), srcOut = (HANDLE)(uintptr_t)_wcstoui64(argv[3], 0, 10);
	UINT w = wcstoul(argv[4], 0, 10), h = wcstoul(argv[5], 0, 10);
	std::wstring modelDir = argv[6];
	HANDLE srcMv = argc > 7 ? (HANDLE)(uintptr_t)_wcstoui64(argv[7], 0, 10) : nullptr;
	HANDLE srcDep = argc > 8 ? (HANDLE)(uintptr_t)_wcstoui64(argv[8], 0, 10) : nullptr;

	HANDLE ctlMap = OpenFileMappingW(FILE_MAP_ALL_ACCESS, FALSE, DLSS5_CTL_NAME);
	if (!ctlMap) { L("no abro la memoria de control"); return 3; }
	auto* ctl = (Dlss5Ctl*)MapViewOfFile(ctlMap, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(Dlss5Ctl));
	HANDLE evGo = OpenEventW(SYNCHRONIZE | EVENT_MODIFY_STATE, FALSE, DLSS5_EV_GO);
	HANDLE evDone = OpenEventW(SYNCHRONIZE | EVENT_MODIFY_STATE, FALSE, DLSS5_EV_DONE);
	HANDLE parent = OpenProcess(PROCESS_DUP_HANDLE | SYNCHRONIZE, FALSE, ppid);
	if (!evGo || !evDone || !parent) { L("faltan eventos o proceso padre"); return 4; }
	HANDLE hIn = nullptr, hOut = nullptr;
	DuplicateHandle(parent, srcIn, GetCurrentProcess(), &hIn, 0, FALSE, DUPLICATE_SAME_ACCESS);
	DuplicateHandle(parent, srcOut, GetCurrentProcess(), &hOut, 0, FALSE, DUPLICATE_SAME_ACCESS);
	HANDLE hMv = nullptr, hDep = nullptr;
	if (srcMv) DuplicateHandle(parent, srcMv, GetCurrentProcess(), &hMv, 0, FALSE, DUPLICATE_SAME_ACCESS);
	if (srcDep) DuplicateHandle(parent, srcDep, GetCurrentProcess(), &hDep, 0, FALSE, DUPLICATE_SAME_ACCESS);

	// GPU NVIDIA
	Gpu g;
	IDXGIFactory4* fac = nullptr; CreateDXGIFactory1(IID_PPV_ARGS(&fac));
	IDXGIAdapter1* ad = nullptr, *pick = nullptr;
	for (UINT i = 0; fac->EnumAdapters1(i, &ad) == S_OK; ++i) { DXGI_ADAPTER_DESC1 d; ad->GetDesc1(&d); if (d.VendorId == 0x10DE && !pick) pick = ad; else ad->Release(); }
	if (FAILED(D3D12CreateDevice(pick, D3D_FEATURE_LEVEL_12_0, IID_PPV_ARGS(&g.dev)))) { L("sin D3D12"); return 5; }
	D3D12_COMMAND_QUEUE_DESC qd = { D3D12_COMMAND_LIST_TYPE_DIRECT };
	g.dev->CreateCommandQueue(&qd, IID_PPV_ARGS(&g.q));
	g.dev->CreateCommandAllocator(D3D12_COMMAND_LIST_TYPE_DIRECT, IID_PPV_ARGS(&g.alloc));
	g.dev->CreateCommandList(0, D3D12_COMMAND_LIST_TYPE_DIRECT, g.alloc, nullptr, IID_PPV_ARGS(&g.cl));
	g.dev->CreateFence(0, D3D12_FENCE_FLAG_NONE, IID_PPV_ARGS(&g.fence));
	g.ev = CreateEventW(nullptr, FALSE, FALSE, nullptr);

	ID3D12Resource *tIn = nullptr, *tShOut = nullptr;
	if (FAILED(g.dev->OpenSharedHandle(hIn, IID_PPV_ARGS(&tIn))) || FAILED(g.dev->OpenSharedHandle(hOut, IID_PPV_ARGS(&tShOut)))) { L("no abro las texturas compartidas"); return 6; }
	ID3D12Resource *tGMv = nullptr, *tGDep = nullptr;
	if (hMv) g.dev->OpenSharedHandle(hMv, IID_PPV_ARGS(&tGMv));
	if (hDep) g.dev->OpenSharedHandle(hDep, IID_PPV_ARGS(&tGDep));
	L("guías compartidas: vectores %s, profundidad %s", tGMv ? "sí" : "no", tGDep ? "sí" : "no");
	D3D12_RESOURCE_DESC idesc = tIn->GetDesc();
	L("textura del juego %llux%u formato %d", idesc.Width, idesc.Height, idesc.Format);

	// NGX
	HMODULE core = LoadLibraryW(L"_nvngx.dll"); if (!core) core = LoadLibraryW(L"nvngx.dll");
	if (!core) { L("no encuentro _nvngx.dll (¿PROTON_ENABLE_NVAPI=1?)"); return 7; }
	auto Init = (PFN_Init_Ext)GetProcAddress(core, "NVSDK_NGX_D3D12_Init_Ext");
	auto GetCap = (PFN_GetCap)GetProcAddress(core, "NVSDK_NGX_D3D12_GetCapabilityParameters");
	auto Create = (PFN_Create)GetProcAddress(core, "NVSDK_NGX_D3D12_CreateFeature");
	auto Eval = (PFN_Eval)GetProcAddress(core, "NVSDK_NGX_D3D12_EvaluateFeature");
	auto Release = (PFN_Release)GetProcAddress(core, "NVSDK_NGX_D3D12_ReleaseFeature");
	auto Shutdown = (PFN_Shutdown)GetProcAddress(core, "NVSDK_NGX_D3D12_Shutdown1");
	const wchar_t* paths[] = { modelDir.c_str() };
	NVSDK_NGX_FeatureCommonInfo fci = {};
	fci.PathListInfo.Path = paths; fci.PathListInfo.Length = 1;
	fci.LoggingInfo.LoggingCallback = NgxLog; fci.LoggingInfo.MinimumLoggingLevel = NVSDK_NGX_LOGGING_LEVEL_ON;
	wchar_t dataPath[MAX_PATH]; GetTempPathW(MAX_PATH, dataPath);
	NVSDK_NGX_Result r = Init(0x24480451ull, dataPath, g.dev, (NVSDK_NGX_Version)0x15, &fci);
	L("Init_Ext -> 0x%08X", (unsigned)r); if (NVSDK_NGX_FAILED(r)) return 8;
	NVSDK_NGX_Parameter* p = nullptr; GetCap(&p);

	auto set_tuning = [&]() {
		p->Set("DLSSNR.Intensity", ctl->intensity); p->Set("DLSSNR.Style", (int)ctl->style);
		p->Set("DLSSNR.LocalStructureStrength", ctl->structure); p->Set("DLSSNR.LocalToneStrength", ctl->tone);
		p->Set("DLSSNR.SkinStructureStrength", ctl->skin); p->Set("DLSSNR.UseAutoMask", (int)1);
	};
	p->Set("DLSSNR.Enabled", (int)1); p->Set("DLSSNR.Width", (int)w); p->Set("DLSSNR.Height", (int)h);
	p->Set("CreationNodeMask", (int)1); p->Set("VisibilityNodeMask", (int)1); p->Set("DLSSNR.Hint.Render.Preset", (int)0);
	p->Set("DLSSNR.UICorrection", (int)1);
	set_tuning();
	NVSDK_NGX_Handle* feat = nullptr;
	r = Create(g.cl, (NVSDK_NGX_Feature)18, p, &feat);
	g.submit_wait();
	L("CreateFeature(18) -> 0x%08X", (unsigned)r); if (NVSDK_NGX_FAILED(r) || !feat) return 9;

	// Recursos propios: salida UAV, profundidad y movimiento constantes
	DXGI_FORMAT cf = DXGI_FORMAT_R8G8B8A8_UNORM;
	ID3D12Resource* tOut = make_tex(g, w, h, cf, true, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
	ID3D12Resource* tDepth = make_tex(g, w, h, DXGI_FORMAT_R32_FLOAT, false, D3D12_RESOURCE_STATE_COPY_DEST);
	ID3D12Resource* tMv = make_tex(g, w, h, DXGI_FORMAT_R16G16_FLOAT, false, D3D12_RESOURCE_STATE_COPY_DEST);
	float z = 0.5f; uint32_t mv0 = 0;
	fill(g, tDepth, &z, 4); fill(g, tMv, &mv0, 4);
	barrier(g, tDepth, D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
	barrier(g, tMv, D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
	g.submit_wait();

	p->Set("DLSSNR.Color", (void*)tIn); p->Set("DLSSNR.Depth", (void*)tDepth); p->Set("DLSSNR.MVec", (void*)tMv); p->Set("DLSSNR.Output", (void*)tOut);
	p->Set("DLSSNR.DepthInverted", (int)0);
	const char* rects[] = { "Color", "Output", "Depth", "MVec" };
	for (auto* rn : rects) {
		char k[64];
		snprintf(k, 64, "DLSSNR.%sSubrectBaseX", rn); p->Set(k, (int)0); snprintf(k, 64, "DLSSNR.%sSubrectBaseY", rn); p->Set(k, (int)0);
		snprintf(k, 64, "DLSSNR.%sSubrectWidth", rn); p->Set(k, (int)w); snprintf(k, 64, "DLSSNR.%sSubrectHeight", rn); p->Set(k, (int)h);
	}
	p->Set("DLSSNR.MVecScaleX", 1.0f); p->Set("DLSSNR.MVecScaleY", 1.0f);

	// Amplificación: root signature, PSO y descriptores
	ID3D12RootSignature* ampRS = nullptr; ID3D12PipelineState* ampPSO = nullptr; ID3D12DescriptorHeap* heap = nullptr;
	ID3D12Resource* tAmp = make_tex(g, w, h, cf, true, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
	ID3D12Resource* tHist = make_tex(g, w, h, DXGI_FORMAT_R16_FLOAT, true, D3D12_RESOURCE_STATE_COPY_DEST);
	{ uint16_t z0 = 0; fill(g, tHist, &z0, 2); barrier(g, tHist, D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_UNORDERED_ACCESS); g.submit_wait(); }
	{
		HMODULE dc = LoadLibraryW(L"d3dcompiler_47.dll");
		auto comp = dc ? (PFN_D3DCompile)GetProcAddress(dc, "D3DCompile") : nullptr;
		ID3DBlob *cs = nullptr, *err = nullptr;
		if (comp && SUCCEEDED(comp(kAmpHlsl, strlen(kAmpHlsl), "amp", nullptr, nullptr, "main", "cs_5_0", 0, 0, &cs, &err))) {
			D3D12_DESCRIPTOR_RANGE rg[2] = {};
			rg[0].RangeType = D3D12_DESCRIPTOR_RANGE_TYPE_SRV; rg[0].NumDescriptors = 2; rg[0].OffsetInDescriptorsFromTableStart = 0;
			rg[1].RangeType = D3D12_DESCRIPTOR_RANGE_TYPE_UAV; rg[1].NumDescriptors = 2; rg[1].OffsetInDescriptorsFromTableStart = 2;
			D3D12_ROOT_PARAMETER rp[2] = {};
			rp[0].ParameterType = D3D12_ROOT_PARAMETER_TYPE_DESCRIPTOR_TABLE; rp[0].DescriptorTable.NumDescriptorRanges = 2; rp[0].DescriptorTable.pDescriptorRanges = rg;
			rp[1].ParameterType = D3D12_ROOT_PARAMETER_TYPE_32BIT_CONSTANTS; rp[1].Constants.Num32BitValues = 5;
			D3D12_ROOT_SIGNATURE_DESC rsd = { 2, rp, 0, nullptr, D3D12_ROOT_SIGNATURE_FLAG_NONE };
			ID3DBlob* rsb = nullptr;
			D3D12SerializeRootSignature(&rsd, D3D_ROOT_SIGNATURE_VERSION_1, &rsb, nullptr);
			g.dev->CreateRootSignature(0, rsb->GetBufferPointer(), rsb->GetBufferSize(), IID_PPV_ARGS(&ampRS));
			D3D12_COMPUTE_PIPELINE_STATE_DESC pd = {}; pd.pRootSignature = ampRS; pd.CS = { cs->GetBufferPointer(), cs->GetBufferSize() };
			g.dev->CreateComputePipelineState(&pd, IID_PPV_ARGS(&ampPSO));
			D3D12_DESCRIPTOR_HEAP_DESC hd = { D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV, 4, D3D12_DESCRIPTOR_HEAP_FLAG_SHADER_VISIBLE };
			g.dev->CreateDescriptorHeap(&hd, IID_PPV_ARGS(&heap));
			UINT inc = g.dev->GetDescriptorHandleIncrementSize(D3D12_DESCRIPTOR_HEAP_TYPE_CBV_SRV_UAV);
			D3D12_CPU_DESCRIPTOR_HANDLE c0 = heap->GetCPUDescriptorHandleForHeapStart();
			D3D12_SHADER_RESOURCE_VIEW_DESC sv = {}; sv.Format = cf; sv.ViewDimension = D3D12_SRV_DIMENSION_TEXTURE2D; sv.Texture2D.MipLevels = 1;
			sv.Shader4ComponentMapping = D3D12_DEFAULT_SHADER_4_COMPONENT_MAPPING;
			g.dev->CreateShaderResourceView(tIn, &sv, c0); c0.ptr += inc;
			g.dev->CreateShaderResourceView(tOut, &sv, c0); c0.ptr += inc;
			D3D12_UNORDERED_ACCESS_VIEW_DESC uv = {}; uv.Format = cf; uv.ViewDimension = D3D12_UAV_DIMENSION_TEXTURE2D;
			g.dev->CreateUnorderedAccessView(tAmp, nullptr, &uv, c0); c0.ptr += inc;
			D3D12_UNORDERED_ACCESS_VIEW_DESC uh = {}; uh.Format = DXGI_FORMAT_R16_FLOAT; uh.ViewDimension = D3D12_UAV_DIMENSION_TEXTURE2D;
			g.dev->CreateUnorderedAccessView(tHist, nullptr, &uh, c0);
		} else L("no pude compilar el shader de amplificación (%s)", err ? (const char*)err->GetBufferPointer() : "sin d3dcompiler");
		L("amplificación %s", ampPSO ? "lista" : "NO disponible");
	}

	ctl->server_ready = 1;
	L("listo: %ux%u", w, h);
	LARGE_INTEGER qf, t0, t1; QueryPerformanceFrequency(&qf);
	double acc = 0; int n = 0;
	for (;;) {
		HANDLE waits[2] = { evGo, parent };
		DWORD wr = WaitForMultipleObjects(2, waits, FALSE, 2000);
		if (wr == WAIT_OBJECT_0 + 1) { L("el juego se cerró"); break; }
		if (wr != WAIT_OBJECT_0) { if (ctl->quit) break; continue; }
		if (ctl->quit) break;
		QueryPerformanceCounter(&t0);
		set_tuning();
		p->Set("DLSSNR.Enabled", (int)1); p->Set("DLSSNR.Width", (int)w); p->Set("DLSSNR.Height", (int)h);
		// Con guías reales (vectores + profundidad del juego) DLSS 5 acumula entre imágenes: así quita el grano.
		bool guias = ctl->accumulate && ctl->have_guides && tGMv && tGDep;
		static bool prevGuias = false; static bool first = true;
		bool reset = first || !guias || guias != prevGuias || ctl->reset_req;
		ctl->reset_req = 0; first = false; prevGuias = guias;
		p->Set("DLSSNR.Reset", (int)(reset ? 1 : 0));
		p->Set("DLSSNR.MVec", (void*)(guias ? tGMv : tMv)); p->Set("DLSSNR.Depth", (void*)(guias ? tGDep : tDepth));
		p->Set("DLSSNR.DepthInverted", (int)0);
		barrier(g, tIn, D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
		if (guias) { barrier(g, tGMv, D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE); barrier(g, tGDep, D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE); }
		r = Eval(g.cl, feat, p, nullptr);
		if (guias) { barrier(g, tGMv, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_COMMON); barrier(g, tGDep, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_COMMON); }
		ID3D12Resource* src = tOut;
		float k = ctl->amplify;
		float qk = ctl->keep_bright;
		float ta = ctl->temporal;
		if (ampPSO && (k != 1.0f || qk != 1.0f || ta > 0.0f)) {
			// tIn sigue en NON_PIXEL_SHADER_RESOURCE; tOut pasa a SRV; tAmp es la UAV de salida
			barrier(g, tOut, D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE);
			g.cl->SetComputeRootSignature(ampRS); g.cl->SetPipelineState(ampPSO);
			g.cl->SetDescriptorHeaps(1, &heap);
			g.cl->SetComputeRootDescriptorTable(0, heap->GetGPUDescriptorHandleForHeapStart());
			struct { float k, q; UINT w, h; float a; } cb = { k, qk, w, h, ta };
			g.cl->SetComputeRoot32BitConstants(1, 5, &cb, 0);
			g.cl->Dispatch((w + 7) / 8, (h + 7) / 8, 1);
			D3D12_RESOURCE_BARRIER ub = {}; ub.Type = D3D12_RESOURCE_BARRIER_TYPE_UAV; ub.UAV.pResource = tHist; g.cl->ResourceBarrier(1, &ub);
			barrier(g, tOut, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
			src = tAmp;
		}
		barrier(g, tIn, D3D12_RESOURCE_STATE_NON_PIXEL_SHADER_RESOURCE, D3D12_RESOURCE_STATE_COMMON);
		barrier(g, src, D3D12_RESOURCE_STATE_UNORDERED_ACCESS, D3D12_RESOURCE_STATE_COPY_SOURCE);
		barrier(g, tShOut, D3D12_RESOURCE_STATE_COMMON, D3D12_RESOURCE_STATE_COPY_DEST);
		g.cl->CopyResource(tShOut, src);
		barrier(g, tShOut, D3D12_RESOURCE_STATE_COPY_DEST, D3D12_RESOURCE_STATE_COMMON);
		barrier(g, src, D3D12_RESOURCE_STATE_COPY_SOURCE, D3D12_RESOURCE_STATE_UNORDERED_ACCESS);
		g.submit_wait();
		QueryPerformanceCounter(&t1);
		double ms = (t1.QuadPart - t0.QuadPart) * 1000.0 / qf.QuadPart;
		ctl->last_ms = (float)ms; ctl->last_result = (uint32_t)r; ctl->frames++;
		acc += ms; if (++n == 120) { L("media %.2f ms por imagen (resultado 0x%08X, %s)", acc / n, (unsigned)r, guias ? "acumulando con vectores" : "sin vectores"); acc = 0; n = 0; }
		SetEvent(evDone);
		if (g.dev->GetDeviceRemovedReason() != S_OK) { L("dispositivo perdido 0x%08X", (unsigned)g.dev->GetDeviceRemovedReason()); break; }
	}
	ctl->server_ready = 0;
	if (Release) Release(feat);
	if (Shutdown) Shutdown(g.dev);
	return 0;
}

int wmain(int argc, wchar_t** argv)
{
	wchar_t exe[MAX_PATH]; GetModuleFileNameW(nullptr, exe, MAX_PATH);
	std::wstring lp = exe; lp = lp.substr(0, lp.find_last_of(L'\\') + 1) + L"nrserver.log";
	g_log = _wfopen(lp.c_str(), L"w");
	int rc = run(argc, argv);
	L("fin (%d)", rc);
	return rc;
}
