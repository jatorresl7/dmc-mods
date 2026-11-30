// testhost32: simula al juego (32 bits, D3D11). Carga una imagen RGBA cruda, la pasa por nrserver
// igual que el addon y guarda la salida cruda. Uso: testhost32.exe <in.rgba> <w> <h> <out.rgba> <frames>
#include <windows.h>
#include <d3d11.h>
#include <dxgi1_2.h>
#include <cstdio>
#include <vector>
#include "dlss5_shared.h"
#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "dxgi.lib")

int wmain(int argc, wchar_t** argv)
{
	_wfreopen(L"Z:\\home\\jaime\\captures\\dmc4\\dlss5_live\\testhost.log", L"w", stdout); setvbuf(stdout, nullptr, _IONBF, 0);
	UINT w = _wtoi(argv[2]), h = _wtoi(argv[3]); int frames = _wtoi(argv[5]);
	std::vector<uint8_t> px((size_t)w * h * 4);
	FILE* f = _wfopen(argv[1], L"rb"); fread(px.data(), 1, px.size(), f); fclose(f);
	IDXGIFactory1* fac; CreateDXGIFactory1(__uuidof(IDXGIFactory1), (void**)&fac);
	IDXGIAdapter1* ad, *pick = nullptr;
	for (UINT i = 0; fac->EnumAdapters1(i, &ad) == S_OK; ++i) { DXGI_ADAPTER_DESC1 d; ad->GetDesc1(&d); if (d.VendorId == 0x10DE && !pick) pick = ad; }
	ID3D11Device* dev; ID3D11DeviceContext* ctx;
	D3D11CreateDevice(pick, pick ? D3D_DRIVER_TYPE_UNKNOWN : D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, nullptr, 0, D3D11_SDK_VERSION, &dev, nullptr, &ctx);
	D3D11_TEXTURE2D_DESC td = {}; td.Width = w; td.Height = h; td.MipLevels = 1; td.ArraySize = 1; td.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
	td.SampleDesc.Count = 1; td.BindFlags = D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_RENDER_TARGET;
	ID3D11Texture2D* game; D3D11_SUBRESOURCE_DATA sd = { px.data(), w * 4, 0 }; dev->CreateTexture2D(&td, &sd, &game);
	td.MiscFlags = D3D11_RESOURCE_MISC_SHARED | D3D11_RESOURCE_MISC_SHARED_NTHANDLE;
	ID3D11Texture2D *tin, *tout; dev->CreateTexture2D(&td, nullptr, &tin); dev->CreateTexture2D(&td, nullptr, &tout);
	HANDLE hIn, hOut; IDXGIResource1* r;
	tin->QueryInterface(__uuidof(IDXGIResource1), (void**)&r); r->CreateSharedHandle(nullptr, GENERIC_ALL, nullptr, &hIn); r->Release();
	tout->QueryInterface(__uuidof(IDXGIResource1), (void**)&r); r->CreateSharedHandle(nullptr, GENERIC_ALL, nullptr, &hOut); r->Release();
	HANDLE map = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, sizeof(Dlss5Ctl), DLSS5_CTL_NAME);
	auto* ctl = (Dlss5Ctl*)MapViewOfFile(map, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(Dlss5Ctl));
	// Opcionales: argv[6]=tono, argv[7]=amplificacion, argv[8]=conservar brillo (mismos valores que ReShade.ini [DLSS5])
	ctl->intensity = 1.0f; ctl->skin = -1.0f; ctl->style = 0; ctl->structure = 1.0f; ctl->temporal = 0.8f;
	ctl->tone = argc > 6 ? (float)_wtof(argv[6]) : 1.0f;
	ctl->amplify = argc > 7 ? (float)_wtof(argv[7]) : 2.0f;
	ctl->keep_bright = argc > 8 ? (float)_wtof(argv[8]) : 0.0f;
	HANDLE go = CreateEventW(nullptr, FALSE, FALSE, DLSS5_EV_GO), done = CreateEventW(nullptr, FALSE, FALSE, DLSS5_EV_DONE);
	wchar_t cmd[1024];
	swprintf(cmd, 1024, L"\"Z:\\home\\jaime\\captures\\dmc4\\dlss5_live\\nrserver.exe\" %lu %llu %llu %u %u \"Z:\\home\\jaime\\captures\\dlss5_dll\"",
		GetCurrentProcessId(), (unsigned long long)(uintptr_t)hIn, (unsigned long long)(uintptr_t)hOut, w, h);
	STARTUPINFOW si = { sizeof(si) }; PROCESS_INFORMATION pi;
	CreateProcessW(nullptr, cmd, nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi);
	DWORD t0 = GetTickCount();
	while (!ctl->server_ready && GetTickCount() - t0 < 60000) { if (WaitForSingleObject(pi.hProcess, 100) == WAIT_OBJECT_0) break; }
	printf("servidor listo=%d tras %lu ms\n", ctl->server_ready, GetTickCount() - t0);
	if (!ctl->server_ready) return 1;
	D3D11_QUERY_DESC qd = { D3D11_QUERY_EVENT, 0 }; ID3D11Query* q; dev->CreateQuery(&qd, &q);
	LARGE_INTEGER fq, a, b; QueryPerformanceFrequency(&fq);
	for (int i = 0; i < frames; ++i) {
		QueryPerformanceCounter(&a);
		ctx->CopyResource(tin, game); ctx->End(q); ctx->Flush(); BOOL dq; while (ctx->GetData(q, &dq, sizeof(dq), 0) != S_OK) YieldProcessor();
		ResetEvent(done); SetEvent(go);
		DWORD wr = WaitForSingleObject(done, 2000);
		QueryPerformanceCounter(&b);
		printf("cuadro %d: %s, total %.2f ms (servidor %.2f ms, resultado 0x%08X)\n", i, wr == WAIT_OBJECT_0 ? "ok" : "TIMEOUT",
			(b.QuadPart - a.QuadPart) * 1000.0 / fq.QuadPart, ctl->last_ms, ctl->last_result);
	}
	td.Usage = D3D11_USAGE_STAGING; td.BindFlags = 0; td.MiscFlags = 0; td.CPUAccessFlags = D3D11_CPU_ACCESS_READ;
	ID3D11Texture2D* st; dev->CreateTexture2D(&td, nullptr, &st); ctx->CopyResource(st, tout);
	D3D11_MAPPED_SUBRESOURCE m; ctx->Map(st, 0, D3D11_MAP_READ, 0, &m);
	f = _wfopen(argv[4], L"wb"); for (UINT y = 0; y < h; ++y) fwrite((char*)m.pData + y * m.RowPitch, 1, w * 4, f); fclose(f);
	ctl->quit = 1; SetEvent(go); WaitForSingleObject(pi.hProcess, 5000);
	printf("fin\n");
	return 0;
}
