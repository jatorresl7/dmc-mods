// dlss5_live: addon de ReShade (32 bits, D3D11 vía dgVoodoo) que manda cada imagen del juego a
// nrserver.exe (64 bits) por texturas compartidas, y pinta encima la imagen procesada por DLSS 5.
// Teclas: F2 lista de shaders · F4 shaders propios on/off · F9 recargar shaders propios · F10 barrido · F11 captura · F5 = pantalla partida · F7 = activar/desactivar · F6 / F8 = bajar / subir fuerza (LocalToneStrength).
// F2 = anota qué pixel shaders dibujan el fotograma (ver Shaders del juego). F11 = guarda una ráfaga de fotogramas en parejas: el mismo fotograma sin DLSS (_off) y con DLSS (_on), en DumpDir.
// ReShade.ini, sección [DLSS5]: DumpDir=<carpeta>, DumpBurst=6, DumpEvery=4, Enabled=1, Intensity=1.0, Server=<ruta nrserver.exe>, ModelDir=<carpeta del modelo>
#define ImTextureID ImU64
#include <charconv>   // antes de reshade.hpp: define _HAS_CXX17 para get_config_value<T>
#include <imgui.h>
#include <reshade.hpp>
#include <d3d11.h>
#include <d3d10_1.h>
#include <dxgi1_2.h>
#include <windows.h>
#include <cstdio>
#include <cstdint>
#include <string>
#include <set>
#include <map>
#include <vector>
#include <mutex>
#include <algorithm>
#include "dlss5_shared.h"

using namespace reshade::api;
static void shaders_por_fotograma(effect_runtime* rt);
static const char* barrido_nombre();
static void barrido_hecho();

extern "C" __declspec(dllexport) const char* NAME = "DLSS 5 Live";
extern "C" __declspec(dllexport) const char* DESCRIPTION = "DLSS 5 Neural Rendering en vivo vía nrserver (F7 on/off, F6/F8 fuerza).";

namespace
{
	effect_runtime* g_rt = nullptr;
	bool g_enabled = true;
	std::string g_server = "Z:\\home\\jaime\\captures\\dmc4\\dlss5_live\\nrserver.exe";
	std::string g_model = "Z:\\home\\jaime\\captures\\dlss5_dll";

	HANDLE g_map = nullptr, g_go = nullptr, g_done = nullptr, g_proc = nullptr;
	Dlss5Ctl* g_ctl = nullptr;
	ID3D11Texture2D *g_in = nullptr, *g_out = nullptr, *g_mv = nullptr, *g_dep = nullptr;
	bool g_accum = true;
	ID3D11Query* g_query = nullptr;
	UINT g_w = 0, g_h = 0;
	bool g_failed = false;
	bool g_split = false;
	float g_tone = 1.0f;  // F6/F8
	float g_keep = 0.0f;  // F9/F10: color de DLSS 5 (0 = colores del juego)
	float g_amp = 1.0f;   // F3/F4: amplificar el efecto (0 = original, 1 = DLSS 5 tal cual, >1 exagerado)
	float g_skin = -1.0f, g_struct = 1.0f; int g_style = 0;
	float g_temporal = 0.0f;
	uint32_t g_timeouts = 0;
	std::string g_dumpdir = "Z:\\home\\jaime\\captures\\dmc4\\dual";
	int g_burst = 6, g_every = 4, g_left = 0, g_wait = 0;
	unsigned g_frame = 0, g_dumpn = 0;
	ID3D11Texture2D* g_stage = nullptr;

	void log(const char* fmt, ...)
	{
		char b[512]; va_list a; va_start(a, fmt); vsnprintf(b, sizeof(b), fmt, a); va_end(a);
		reshade::log::message(reshade::log::level::info, b);
	}

	// copia una textura RGBA8 a disco como BMP de 32 bits (fotograma real, sin escalar)
	void dump_to(ID3D11Device* dev, ID3D11DeviceContext* ctx, ID3D11Texture2D* src, const char* path);
	void dump_tex(ID3D11Device* dev, ID3D11DeviceContext* ctx, ID3D11Texture2D* src, const char* tag)
	{
		char path[600]; snprintf(path, sizeof(path), "%s\\d%04u_f%07u_%s.bmp", g_dumpdir.c_str(), g_dumpn, g_frame, tag);
		dump_to(dev, ctx, src, path);
	}
	void dump_to(ID3D11Device* dev, ID3D11DeviceContext* ctx, ID3D11Texture2D* src, const char* path)
	{
		D3D11_TEXTURE2D_DESC td; src->GetDesc(&td);
		if (g_stage) { D3D11_TEXTURE2D_DESC sd; g_stage->GetDesc(&sd); if (sd.Width != td.Width || sd.Height != td.Height || sd.Format != td.Format) { g_stage->Release(); g_stage = nullptr; } }
		if (!g_stage) {
			D3D11_TEXTURE2D_DESC sd = td; sd.Usage = D3D11_USAGE_STAGING; sd.BindFlags = 0; sd.MiscFlags = 0;
			sd.CPUAccessFlags = D3D11_CPU_ACCESS_READ; sd.MipLevels = 1; sd.ArraySize = 1; sd.SampleDesc.Count = 1;
			if (FAILED(dev->CreateTexture2D(&sd, nullptr, &g_stage))) { log("dlss5: no pude crear textura de lectura"); return; }
		}
		ctx->CopyResource(g_stage, src);
		D3D11_MAPPED_SUBRESOURCE m;
		if (FAILED(ctx->Map(g_stage, 0, D3D11_MAP_READ, 0, &m))) { log("dlss5: Map falló"); return; }
		bool bgr = td.Format == DXGI_FORMAT_B8G8R8A8_UNORM || td.Format == DXGI_FORMAT_B8G8R8A8_UNORM_SRGB;
		FILE* f = fopen(path, "wb");
		if (f) {
			uint32_t w = td.Width, h = td.Height, sz = w * h * 4;
			uint8_t hd[54] = { 'B','M' }; *(uint32_t*)(hd + 2) = 54 + sz; *(uint32_t*)(hd + 10) = 54; *(uint32_t*)(hd + 14) = 40;
			*(int32_t*)(hd + 18) = (int32_t)w; *(int32_t*)(hd + 22) = -(int32_t)h; *(uint16_t*)(hd + 26) = 1; *(uint16_t*)(hd + 28) = 32; *(uint32_t*)(hd + 34) = sz;
			fwrite(hd, 1, 54, f);
			std::string row(w * 4, '\0');
			for (uint32_t y = 0; y < h; y++) {
				const uint8_t* r = (const uint8_t*)m.pData + (size_t)y * m.RowPitch;
				for (uint32_t x = 0; x < w; x++) {
					uint8_t* o = (uint8_t*)&row[x * 4];
					o[0] = bgr ? r[x * 4] : r[x * 4 + 2]; o[1] = r[x * 4 + 1]; o[2] = bgr ? r[x * 4 + 2] : r[x * 4]; o[3] = 255;
				}
				fwrite(row.data(), 1, row.size(), f);
			}
			fclose(f);
		} else log("dlss5: no pude escribir %s", path);
		ctx->Unmap(g_stage, 0);
	}

	void stop_server()
	{
		if (g_ctl) { g_ctl->quit = 1; g_ctl->server_ready = 0; }
		if (g_go) SetEvent(g_go);
		if (g_proc) { WaitForSingleObject(g_proc, 2000); CloseHandle(g_proc); g_proc = nullptr; }
		if (g_in) { g_in->Release(); g_in = nullptr; }
		if (g_out) { g_out->Release(); g_out = nullptr; }
		if (g_mv) { g_mv->Release(); g_mv = nullptr; }
		if (g_dep) { g_dep->Release(); g_dep = nullptr; }
		g_w = g_h = 0;
	}

	bool start_server(ID3D11Device* dev, UINT w, UINT h, DXGI_FORMAT fmt)
	{
		if (!g_map) {
			g_map = CreateFileMappingW(INVALID_HANDLE_VALUE, nullptr, PAGE_READWRITE, 0, sizeof(Dlss5Ctl), DLSS5_CTL_NAME);
			g_ctl = (Dlss5Ctl*)MapViewOfFile(g_map, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(Dlss5Ctl));
			g_go = CreateEventW(nullptr, FALSE, FALSE, DLSS5_EV_GO);
			g_done = CreateEventW(nullptr, FALSE, FALSE, DLSS5_EV_DONE);
		}
		if (!g_ctl || !g_go || !g_done) { log("dlss5: no pude crear la memoria/eventos compartidos"); return false; }
		g_ctl->quit = 0; g_ctl->server_ready = 0;

		D3D11_TEXTURE2D_DESC td = {}; td.Width = w; td.Height = h; td.MipLevels = 1; td.ArraySize = 1;
		td.Format = fmt; td.SampleDesc.Count = 1; td.Usage = D3D11_USAGE_DEFAULT;
		td.BindFlags = D3D11_BIND_SHADER_RESOURCE | D3D11_BIND_RENDER_TARGET;
		td.MiscFlags = D3D11_RESOURCE_MISC_SHARED | D3D11_RESOURCE_MISC_SHARED_NTHANDLE;
		if (FAILED(dev->CreateTexture2D(&td, nullptr, &g_in)) || FAILED(dev->CreateTexture2D(&td, nullptr, &g_out))) {
			log("dlss5: no pude crear texturas compartidas (formato %d)", (int)fmt); return false;
		}
		HANDLE hIn = nullptr, hOut = nullptr; IDXGIResource1* r = nullptr;
		g_in->QueryInterface(__uuidof(IDXGIResource1), (void**)&r); r->CreateSharedHandle(nullptr, GENERIC_ALL, nullptr, &hIn); r->Release();
		g_out->QueryInterface(__uuidof(IDXGIResource1), (void**)&r); r->CreateSharedHandle(nullptr, GENERIC_ALL, nullptr, &hOut); r->Release();
		if (!hIn || !hOut) { log("dlss5: CreateSharedHandle falló"); return false; }
		// guías: vectores de movimiento (RG16F, píxeles) y profundidad (R32F) de DLSS5_Feed.fx
		HANDLE hMv = nullptr, hDep = nullptr;
		D3D11_TEXTURE2D_DESC gd = td; gd.BindFlags = D3D11_BIND_SHADER_RESOURCE;
		gd.Format = DXGI_FORMAT_R16G16_FLOAT;
		if (SUCCEEDED(dev->CreateTexture2D(&gd, nullptr, &g_mv))) { g_mv->QueryInterface(__uuidof(IDXGIResource1), (void**)&r); r->CreateSharedHandle(nullptr, GENERIC_ALL, nullptr, &hMv); r->Release(); }
		gd.Format = DXGI_FORMAT_R32_FLOAT;
		if (SUCCEEDED(dev->CreateTexture2D(&gd, nullptr, &g_dep))) { g_dep->QueryInterface(__uuidof(IDXGIResource1), (void**)&r); r->CreateSharedHandle(nullptr, GENERIC_ALL, nullptr, &hDep); r->Release(); }
		if (!g_query) { D3D11_QUERY_DESC qd = { D3D11_QUERY_EVENT, 0 }; dev->CreateQuery(&qd, &g_query); }

		char cmd[1024];
		snprintf(cmd, sizeof(cmd), "\"%s\" %lu %llu %llu %u %u \"%s\" %llu %llu", g_server.c_str(), GetCurrentProcessId(),
			(unsigned long long)(uintptr_t)hIn, (unsigned long long)(uintptr_t)hOut, w, h, g_model.c_str(),
			(unsigned long long)(uintptr_t)hMv, (unsigned long long)(uintptr_t)hDep);
		STARTUPINFOA si = { sizeof(si) }; PROCESS_INFORMATION pi = {};
		if (!CreateProcessA(nullptr, cmd, nullptr, nullptr, FALSE, CREATE_NO_WINDOW, nullptr, nullptr, &si, &pi)) {
			log("dlss5: no pude lanzar %s (error %lu)", g_server.c_str(), GetLastError()); return false;
		}
		CloseHandle(pi.hThread); g_proc = pi.hProcess;
		g_w = w; g_h = h;
		log("dlss5: servidor lanzado para %ux%u (formato %d)", w, h, (int)fmt);
		return true;
	}

	void on_init_runtime(effect_runtime* rt)
	{
		g_rt = rt;
		char buf[512] = {}; size_t n = sizeof(buf);
		if (reshade::get_config_value(rt, "DLSS5", "Server", buf, &n) && buf[0]) g_server = buf;
		n = sizeof(buf); buf[0] = 0;
		if (reshade::get_config_value(rt, "DLSS5", "ModelDir", buf, &n) && buf[0]) g_model = buf;
		reshade::get_config_value(rt, "DLSS5", "Enabled", g_enabled);
		reshade::get_config_value(rt, "DLSS5", "Split", g_split);
		reshade::get_config_value(rt, "DLSS5", "Tone", g_tone);
		reshade::get_config_value(rt, "DLSS5", "Amplify", g_amp);
		reshade::get_config_value(rt, "DLSS5", "KeepBright", g_keep);
		reshade::get_config_value(rt, "DLSS5", "Skin", g_skin);
		reshade::get_config_value(rt, "DLSS5", "Structure", g_struct);
		reshade::get_config_value(rt, "DLSS5", "Style", g_style);
		reshade::get_config_value(rt, "DLSS5", "Temporal", g_temporal);
		reshade::get_config_value(rt, "DLSS5", "Accumulate", g_accum);
		n = sizeof(buf); buf[0] = 0;
		if (reshade::get_config_value(rt, "DLSS5", "DumpDir", buf, &n) && buf[0]) g_dumpdir = buf;
		reshade::get_config_value(rt, "DLSS5", "DumpBurst", g_burst);
		reshade::get_config_value(rt, "DLSS5", "DumpEvery", g_every);
		CreateDirectoryA(g_dumpdir.c_str(), nullptr);
	}
	void on_destroy_runtime(effect_runtime* rt) { if (g_rt == rt) g_rt = nullptr; }

	// recurso nativo D3D11 de una textura de un efecto de ReShade (o nullptr)
	ID3D11Resource* effect_tex(effect_runtime* rt, device* d, const char* fx, const char* name)
	{
		effect_texture_variable v = rt->find_texture_variable(fx, name);
		if (v.handle == 0) return nullptr;
		resource_view srv = {}, srvs = {}; rt->get_texture_binding(v, &srv, &srvs);
		if (srv.handle == 0) return nullptr;
		resource res = d->get_resource_from_view(srv);
		ID3D11Resource* r = nullptr;
		if (res.handle) ((IUnknown*)res.handle)->QueryInterface(__uuidof(ID3D11Resource), (void**)&r);
		if (r) r->Release();  // ReShade lo mantiene vivo
		return r;
	}

	void on_finish_effects(effect_runtime* rt, command_list*, resource_view rtv, resource_view)
	{
		if (!rt || g_failed || rt != g_rt) return;
		device* d = rt->get_device();
		ID3D11Device* dev = nullptr;
		if (d->get_api() == device_api::d3d11) { dev = (ID3D11Device*)d->get_native(); dev->AddRef(); }
		else if (d->get_api() == device_api::d3d10) {
			// DXVK implementa D3D10 encima de D3D11: el dispositivo D3D10 da su ID3D11Device por QueryInterface
			((IUnknown*)d->get_native())->QueryInterface(__uuidof(ID3D11Device), (void**)&dev);
		}
		if (!dev) { log("dlss5: API %d sin ID3D11Device", (int)d->get_api()); g_failed = true; return; }
		struct Rel { ID3D11Device* p; ~Rel() { p->Release(); } } rel{ dev };
		ID3D11DeviceContext* ctx = nullptr; dev->GetImmediateContext(&ctx);

		float tone = g_tone, amp = g_amp;
		if (amp < 0) amp = 0; if (amp > 4) amp = 4;
		if (amp != g_amp) { g_amp = amp; log("dlss5: amplificar x%.2f", amp); }
		float keep = g_keep;
		if (keep < 0) keep = 0; if (keep > 1) keep = 1;
		if (keep != g_keep) { g_keep = keep; log("dlss5: color de DLSS 5 %.2f", keep); }
		if (rt->is_key_pressed(VK_F5)) { g_split = !g_split; log("dlss5: pantalla partida %s", g_split ? "ON" : "OFF"); }
		if (rt->is_key_pressed(VK_F7)) { g_enabled = !g_enabled; log("dlss5: %s", g_enabled ? "ACTIVADO" : "desactivado"); }
		shaders_por_fotograma(rt);
		if (rt->is_key_pressed(VK_F11)) { g_left = g_burst; g_wait = 0; log("dlss5: ráfaga de %d parejas", g_burst); }
		g_frame++;
		bool dump = false;
		if (g_left > 0) { if (g_wait-- <= 0) { dump = true; g_left--; g_wait = g_every - 1; } }
		if (rt->is_key_pressed(VK_F6)) tone -= 0.5f;
		if (rt->is_key_pressed(VK_F8)) tone += 0.5f;
		if (tone < 0) tone = 0; if (tone > 5) tone = 5;
		if (tone != g_tone) { g_tone = tone; log("dlss5: fuerza (tono) %.1f", tone); }

		ID3D11Resource* bb = nullptr;
		resource bbres = d->get_resource_from_view(rtv);
		if (bbres.handle) ((IUnknown*)bbres.handle)->QueryInterface(__uuidof(ID3D11Resource), (void**)&bb);
		if (!bb) { log("dlss5: el backbuffer no da ID3D11Resource"); g_failed = true; ctx->Release(); return; }
		bb->Release();  // el swapchain lo mantiene vivo
		ID3D11Texture2D* bbt = nullptr; bb->QueryInterface(__uuidof(ID3D11Texture2D), (void**)&bbt);
		D3D11_TEXTURE2D_DESC bd; bbt->GetDesc(&bd); bbt->Release();  // el swapchain lo mantiene vivo
		if (const char* bn = barrido_nombre()) { dump_to(dev, ctx, bbt, bn); barrido_hecho(); }

		if (g_enabled && (bd.Width != g_w || bd.Height != g_h)) {
			stop_server();
			if (!start_server(dev, bd.Width, bd.Height, bd.Format)) { g_failed = true; ctx->Release(); return; }
			g_ctl->intensity = 1.0f;
		}
		if (g_ctl) { g_ctl->tone = g_tone; g_ctl->amplify = g_amp; g_ctl->keep_bright = g_keep; g_ctl->intensity = 1.0f;
			g_ctl->skin = g_skin; g_ctl->structure = g_struct; g_ctl->style = g_style; g_ctl->temporal = g_temporal; }
		if (g_proc && WaitForSingleObject(g_proc, 0) == WAIT_OBJECT_0) {
			DWORD code = 0; GetExitCodeProcess(g_proc, &code);
			log("dlss5: el servidor terminó (código %lu); mira nrserver.log", code);
			CloseHandle(g_proc); g_proc = nullptr; g_failed = true; ctx->Release(); return;
		}
		if (!g_enabled || !g_ctl || !g_ctl->server_ready) {
			if (dump) { dump_tex(dev, ctx, bbt, "solo"); g_dumpn++; }
			ctx->Release(); return;
		}

		// 1) copiar la imagen del juego (y las guías de DLSS5_Feed.fx) a las texturas compartidas
		ctx->CopyResource(g_in, bb);
		ID3D11Resource* fmv = effect_tex(rt, d, "DLSS5_Feed.fx", "DLSS5_MV");
		ID3D11Resource* fdep = effect_tex(rt, d, "DLSS5_Feed.fx", "DLSS5_Depth");
		bool guias = g_accum && fmv && fdep && g_mv && g_dep;
		if (guias) { ctx->CopyResource(g_mv, fmv); ctx->CopyResource(g_dep, fdep); }
		static bool avisado = false;
		if (g_accum && !guias && !avisado) { avisado = true; log("dlss5: no encuentro DLSS5_MV/DLSS5_Depth (¿DLSS5_Feed.fx activo?); sin acumulación"); }
		g_ctl->have_guides = guias ? 1 : 0; g_ctl->accumulate = g_accum ? 1 : 0;
		ctx->End(g_query); ctx->Flush();
		BOOL doneq = FALSE; int spins = 0;
		while (ctx->GetData(g_query, &doneq, sizeof(doneq), 0) != S_OK && spins++ < 20000) SwitchToThread();
		// 2) DLSS 5 en el proceso de 64 bits
		ResetEvent(g_done);
		SetEvent(g_go);
		if (WaitForSingleObject(g_done, 250) != WAIT_OBJECT_0) {
			if (++g_timeouts % 60 == 1) log("dlss5: el servidor no respondió a tiempo (%u veces)", g_timeouts);
			ctx->Release(); return;
		}
		// pareja exacta: el mismo fotograma sin DLSS (g_in) y con DLSS (g_out)
		if (dump) { dump_tex(dev, ctx, g_in, "off"); dump_tex(dev, ctx, g_out, "on"); g_dumpn++; }
		// 3) pintar el resultado encima
		if (g_split) {
			D3D11_BOX box = { g_w / 2, 0, 0, g_w, g_h, 1 };
			ctx->CopySubresourceRegion(bb, 0, g_w / 2, 0, 0, g_out, 0, &box);
		} else ctx->CopyResource(bb, g_out);
		ctx->Release();
	}
}


// Diagnóstico de formatos (Fase 0 de shaders): anota en ReShade.log cada combinación nueva de formato y uso
// de las texturas y vistas que crea el juego. Si aparecen formatos *_SRGB, el juego trabaja en lineal.
static std::set<uint32_t> g_vistos;
// ---- Texturas por dibujo (F12): qué textura lleva cada pixel shader ----
// Huella de la textura = FNV-1a de sus datos iniciales (la misma información que tiene el .arc).
// Por cada dibujo se anota la pareja (pixel shader, textura de la ranura t0).
struct TexInfo { uint64_t hash = 0; uint32_t w = 0, h = 0; uint32_t uso = 0xFFFFFFFFu, fmt = 0xFFFFFFFFu; bool ref_mat = false; };
static bool material_ref(uint64_t hash, int delta);   // carga/libera el material propio de esa textura (más abajo)
struct TexUse { uint32_t draws = 0; uint64_t indices = 0; uint32_t w = 0, h = 0; uint32_t uso = 0xFFFFFFFFu, fmt = 0xFFFFFFFFu; };
static std::mutex g_tm;
static std::map<uint64_t, uint32_t> g_map_n;                        // recurso -> veces mapeado (más de 1 = dinámica)
static std::map<uint64_t, TexInfo> g_tex_of;                        // recurso -> huella y tamaño
static uint64_t g_srv_now[128] = {};                                // recurso enlazado a cada ranura de pixel shader
static std::map<std::pair<std::pair<uint64_t, uint64_t>, uint32_t>, TexUse> g_tex_use;  // ((pixel shader, textura), ranura) -> dibujos
static int g_tex_state = 0;                                         // 0 nada, 1 pedido, 2 contando
static uint64_t hash_datos(const void* d, size_t n)
{
	uint64_t h = 1469598103934665603ull; const uint8_t* b = (const uint8_t*)d;
	for (size_t i = 0; i < n; i++) { h ^= b[i]; h *= 1099511628211ull; }
	return h;
}
static void on_init_resource(device*, const resource_desc& d, const subresource_data* sd, resource_usage usage, resource r)
{
	if (d.type != resource_type::texture_2d) return;
	{
		TexInfo ti; ti.w = d.texture.width; ti.h = d.texture.height; ti.uso = (uint32_t)d.usage; ti.fmt = (uint32_t)d.texture.format;
		if (sd && sd->data && sd->row_pitch) { size_t n = format_slice_pitch(d.texture.format, sd->row_pitch, d.texture.height); if (n <= (32u << 20)) ti.hash = hash_datos(sd->data, n); }
		if (ti.hash) ti.ref_mat = material_ref(ti.hash, +1);
		std::lock_guard<std::mutex> l(g_tm); g_tex_of[r.handle] = ti; g_map_n.erase(r.handle);
	}
	uint32_t k = ((uint32_t)d.texture.format << 16) | ((uint32_t)d.usage & 0xFFFF);
	if (g_vistos.insert(k).second)
		log("dlss5: textura formato %u uso 0x%x %ux%u", (unsigned)d.texture.format, (unsigned)d.usage, d.texture.width, d.texture.height);
}
static void on_init_resource_view(device*, resource, resource_usage usage, const resource_view_desc& d, resource_view)
{
	uint32_t k = 0x80000000u | ((uint32_t)d.format << 16) | ((uint32_t)usage & 0xFFFF);
	if (g_vistos.insert(k).second)
		log("dlss5: vista formato %u uso 0x%x", (unsigned)d.format, (unsigned)usage);
}

// ---- Shaders del juego (Fase 1) ----
// Cada pixel shader se identifica por una huella FNV-1a de 64 bits de su bytecode original.
// F2: cuenta qué pixel shaders dibujan el fotograma siguiente; los anota en ReShade.log y guarda su bytecode
//      en <DumpDir>\\shaders\\<huella>.dxbc (para desensamblarlos).
// Reemplazo: si existe <DumpDir>\\reemplazo\\<huella>.dxbc cuando el juego crea ese shader, se usa ese en su lugar.
static std::mutex g_shm;
static std::map<uint64_t, std::vector<uint8_t>> g_ps_code;   // huella -> bytecode original
static std::map<uint64_t, uint64_t> g_ps_of;                 // pipeline -> huella
static std::map<uint64_t, uint32_t> g_draws;                 // huella -> dibujos en el fotograma contado
static device* g_dev = nullptr;
static thread_local uint64_t t_last_hash = 0;
static thread_local std::vector<uint8_t> t_repl;
static uint64_t g_cur_ps = 0;
static int g_count_state = 0;  // 0 nada, 1 pedido (empieza en el próximo fotograma), 2 contando
static uint32_t g_replaced = 0;

static uint64_t fnv64(const void* d, size_t n)
{
	uint64_t h = 1469598103934665603ull; const uint8_t* b = (const uint8_t*)d;
	for (size_t i = 0; i < n; i++) { h ^= b[i]; h *= 1099511628211ull; }
	return h;
}
static bool on_create_pipeline(device*, pipeline_layout, uint32_t n, const pipeline_subobject* so)
{
	t_last_hash = 0;
	for (uint32_t i = 0; i < n; i++) {
		if (so[i].type != pipeline_subobject_type::pixel_shader || !so[i].data) continue;
		shader_desc& sd = *(shader_desc*)so[i].data;
		if (!sd.code || !sd.code_size) continue;
		uint64_t h = fnv64(sd.code, sd.code_size); t_last_hash = h;
		bool nuevo = false;
		{ std::lock_guard<std::mutex> l(g_shm); if (!g_ps_code.count(h)) { g_ps_code[h].assign((const uint8_t*)sd.code, (const uint8_t*)sd.code + sd.code_size); nuevo = true; } }
		// Volcado automático: el bytecode de cada pixel shader nuevo va a <DumpDir>\shaders\<huella>.dxbc si no estaba
		// (así basta con pasar por una zona para poder traducir todos sus shaders; antes solo F2 y solo el fotograma visible).
		if (nuevo) {
			char pd[600]; snprintf(pd, sizeof(pd), "%s\\shaders\\%016llx.dxbc", g_dumpdir.c_str(), (unsigned long long)h);
			FILE* fe = fopen(pd, "rb");
			if (fe) fclose(fe);
			else { FILE* fo = fopen(pd, "wb"); if (fo) { fwrite(sd.code, 1, sd.code_size, fo); fclose(fo); } }
		}
		char path[600]; snprintf(path, sizeof(path), "%s\\reemplazo\\%016llx.dxbc", g_dumpdir.c_str(), (unsigned long long)h);
		FILE* f = fopen(path, "rb");
		if (f) {
			fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
			t_repl.resize(sz); fread(t_repl.data(), 1, sz, f); fclose(f);
			sd.code = t_repl.data(); sd.code_size = t_repl.size();
			g_replaced++; log("dlss5: shader %016llx REEMPLAZADO (%ld bytes)", (unsigned long long)h, sz);
			return true;
		}
	}
	return false;
}
static void on_init_pipeline(device* dev, pipeline_layout, uint32_t, const pipeline_subobject*, pipeline p)
{
	g_dev = dev;
	if (t_last_hash) { std::lock_guard<std::mutex> l(g_shm); g_ps_of[p.handle] = t_last_hash; }
	t_last_hash = 0;
}
static void on_destroy_pipeline(device*, pipeline p) { std::lock_guard<std::mutex> l(g_shm); g_ps_of.erase(p.handle); }
// ---- Cambio en vivo y barrido por bits ----
// F9: carga <DumpDir>\\vivo\\<huella>.dxbc y los usa en vivo (se cambia el shader cada vez que el juego lo usa; sin reiniciar). F4: encender/apagar.
// F10:    barrido por bits de los shaders de objeto del último F2: fase 00 normal, 01 todos negros, 02 todos blancos,
//         03.. un bit del número de cada shader (blanco = 1). Guarda <DumpDir>\\barrido\\fase_NN.bmp e ids.txt.
static std::map<uint64_t, pipeline> g_live, g_sweep_ov;
static bool g_live_on = true;
static pipeline g_white = {}, g_black = {};
static std::vector<uint64_t> g_ids;
static int g_sw_phase = -1, g_sw_wait = 0, g_sw_nphase = 0;
static char g_sw_name[600] = {};

static bool leer(const std::string& path, std::vector<uint8_t>& out)
{
	FILE* f = fopen(path.c_str(), "rb"); if (!f) return false;
	fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET); out.resize(n); fread(out.data(), 1, n, f); fclose(f); return n > 0;
}
static pipeline crear_ps(const std::vector<uint8_t>& code)
{
	pipeline p = {}; if (!g_dev || code.empty()) return p;
	shader_desc sd = {}; sd.code = code.data(); sd.code_size = code.size();
	pipeline_subobject so = { pipeline_subobject_type::pixel_shader, 1, &sd };
	if (!g_dev->create_pipeline(pipeline_layout {}, 1, &so, &p)) { log("dlss5: no pude crear un shader en vivo"); p = {}; }
	return p;
}
static void cargar_vivo()
{
	std::lock_guard<std::mutex> l(g_shm);
	for (auto& kv : g_live) g_dev->destroy_pipeline(kv.second);
	g_live.clear();
	WIN32_FIND_DATAA fd; std::string dir = g_dumpdir + "\\vivo\\";
	HANDLE h = FindFirstFileA((dir + "*.dxbc").c_str(), &fd);
	if (h != INVALID_HANDLE_VALUE) {
		do {
			uint64_t hash = strtoull(fd.cFileName, nullptr, 16); std::vector<uint8_t> code;
			if (hash && leer(dir + fd.cFileName, code)) { pipeline p = crear_ps(code); if (p.handle) g_live[hash] = p; }
		} while (FindNextFileA(h, &fd));
		FindClose(h);
	}
	log("dlss5: shaders en vivo cargados: %u", (unsigned)g_live.size());
}
// ---- Materiales extra (fase 4): una textura propia por cada textura de color del juego ----
// <DumpDir>\materiales\<huella>.ra: 'RA01', ancho, alto, mips (uint32) y la cadena de mips en RGBA8.
// Canales: R = rugosidad, G = AO, B = altura, A = 1 (A = 0 significa "sin datos").
// Antes de cada dibujo de un shader propio se busca en t0..t4 una textura de color con material y se enlaza su
// textura extra en t8 (los shaders del juego no usan t8). Si no hay, se enlaza una 1x1 vacía (A = 0).
struct MatTex { resource res = {}; resource_view srv = {}; };
static std::mutex g_mm;
static std::map<uint64_t, MatTex> g_mat;
static MatTex g_mat_vacia;
static const uint32_t RANURA_MAT = 8;
static bool crear_tex_rgba(uint32_t w, uint32_t h, uint32_t mips, const uint8_t* datos, MatTex& out)
{
	std::vector<subresource_data> sub(mips);
	const uint8_t* p = datos;
	for (uint32_t m = 0; m < mips; m++) {
		uint32_t mw = (std::max)(1u, w >> m), mh = (std::max)(1u, h >> m);
		sub[m].data = (void*)p; sub[m].row_pitch = mw * 4; sub[m].slice_pitch = mw * 4 * mh; p += (size_t)mw * 4 * mh;
	}
	resource_desc d(w, h, 1, (uint16_t)mips, format::r8g8b8a8_unorm, 1, memory_heap::gpu_only, resource_usage::shader_resource);
	if (!g_dev->create_resource(d, sub.data(), resource_usage::shader_resource, &out.res)) return false;
	if (!g_dev->create_resource_view(out.res, resource_usage::shader_resource, resource_view_desc(format::r8g8b8a8_unorm, 0, mips, 0, 1), &out.srv)) {
		g_dev->destroy_resource(out.res); out.res = {}; return false;
	}
	return true;
}
static std::set<uint64_t> g_mat_disp;          // huellas con archivo .ra en disco
static std::map<uint64_t, int> g_mat_ref;      // huella -> texturas del juego vivas con esa huella
static void mat_liberar(MatTex& t) { if (t.srv.handle) g_dev->destroy_resource_view(t.srv); if (t.res.handle) g_dev->destroy_resource(t.res); t = {}; }
// Lee <huella>.ra y crea la textura. Llamar con g_mm tomado.
static bool mat_cargar(uint64_t hash)
{
	if (g_mat.count(hash)) return true;
	if (!g_dev || !g_mat_disp.count(hash)) return false;
	char nombre[64]; snprintf(nombre, sizeof(nombre), "%016llx.ra", (unsigned long long)hash);
	std::vector<uint8_t> f;
	if (!leer(g_dumpdir + "\\materiales\\" + nombre, f) || f.size() < 16 || memcmp(f.data(), "RA01", 4) != 0) { g_mat_disp.erase(hash); return false; }
	uint32_t w, hh, mips; memcpy(&w, &f[4], 4); memcpy(&hh, &f[8], 4); memcpy(&mips, &f[12], 4);
	size_t need = 0; for (uint32_t m = 0; m < mips; m++) need += (size_t)(std::max)(1u, w >> m) * (std::max)(1u, hh >> m) * 4;
	if (!w || !hh || !mips || mips > 16 || f.size() < 16 + need) { log("dlss5: material mal formado: %s", nombre); g_mat_disp.erase(hash); return false; }
	MatTex t; if (!crear_tex_rgba(w, hh, mips, &f[16], t)) return false;
	g_mat[hash] = t; return true;
}
// +1 al crear una textura del juego con esa huella (carga el material si hay), -1 al destruirla (lo libera en 0).
// Devuelve true si la huella tiene material (para que la destrucción descuente).
static bool material_ref(uint64_t hash, int delta)
{
	std::lock_guard<std::mutex> l(g_mm);
	if (!g_mat_disp.count(hash) && !g_mat.count(hash)) return false;
	int& n = g_mat_ref[hash]; n += delta;
	if (delta > 0 && n == 1) mat_cargar(hash);
	if (n <= 0) { g_mat_ref.erase(hash); auto it = g_mat.find(hash); if (it != g_mat.end()) { mat_liberar(it->second); g_mat.erase(it); } }
	return true;
}
static void on_destroy_resource(device*, resource r)
{
	TexInfo ti;
	{ std::lock_guard<std::mutex> l(g_tm); auto it = g_tex_of.find(r.handle); if (it == g_tex_of.end()) return; ti = it->second; g_tex_of.erase(it); g_map_n.erase(r.handle); }
	if (ti.ref_mat) material_ref(ti.hash, -1);
}
// Al arrancar y con F9: relee la lista de .ra (no los carga: se cargan cuando el juego crea su textura).
static void cargar_materiales()
{
	std::lock_guard<std::mutex> l(g_mm);
	for (auto& kv : g_mat) mat_liberar(kv.second);
	g_mat.clear(); g_mat_disp.clear();
	if (!g_mat_vacia.srv.handle) { const uint8_t z[4] = { 0, 0, 0, 0 }; crear_tex_rgba(1, 1, 1, z, g_mat_vacia); }
	WIN32_FIND_DATAA fd; std::string dir = g_dumpdir + "\\materiales\\";
	HANDLE h = FindFirstFileA((dir + "*.ra").c_str(), &fd);
	if (h != INVALID_HANDLE_VALUE) {
		do { uint64_t hash = strtoull(fd.cFileName, nullptr, 16); if (hash) g_mat_disp.insert(hash); } while (FindNextFileA(h, &fd));
		FindClose(h);
	}
	unsigned n = 0; for (auto& kv : g_mat_ref) if (kv.second > 0 && mat_cargar(kv.first)) n++;   // los que ya están en uso
	log("dlss5: materiales disponibles %u, cargados ahora %u", (unsigned)g_mat_disp.size(), n);
}
// Antes de dibujar con un shader propio: enlaza en t8 el material de la textura de color que esté puesta.
static void enlazar_material(command_list* cmd)
{
	if (!g_live_on || !g_cur_ps) return;
	{ std::lock_guard<std::mutex> l(g_shm); if (!g_live.count(g_cur_ps)) return; }
	resource_view v = {};
	{
		std::lock_guard<std::mutex> lm(g_mm);
		v = g_mat_vacia.srv;
		if (!g_mat_disp.empty()) {
			std::lock_guard<std::mutex> lt(g_tm);
			for (uint32_t s = 0; s < 5; s++) {
				auto it = g_tex_of.find(g_srv_now[s]); if (it == g_tex_of.end() || !it->second.hash) continue;
				if (!mat_cargar(it->second.hash)) continue;   // huella que llegó después de crear la textura: se carga aquí
				v = g_mat[it->second.hash].srv; break;
			}
		}
	}
	if (!v.handle) return;
	descriptor_table_update u = {}; u.binding = RANURA_MAT; u.count = 1; u.type = descriptor_type::shader_resource_view; u.descriptors = &v;
	cmd->push_descriptors(shader_stage::pixel, pipeline_layout {}, 0, u);
}
static void on_bind_pipeline(command_list* cmd, pipeline_stage st, pipeline p)
{
	if (((uint32_t)st & (uint32_t)pipeline_stage::pixel_shader) == 0) return;
	pipeline ov = {};
	{
		std::lock_guard<std::mutex> l(g_shm); auto it = g_ps_of.find(p.handle); g_cur_ps = it == g_ps_of.end() ? 0 : it->second;
		if (g_cur_ps) {
			auto s2 = g_sweep_ov.find(g_cur_ps);
			if (s2 != g_sweep_ov.end()) ov = s2->second;
			else if (g_live_on) { auto v = g_live.find(g_cur_ps); if (v != g_live.end()) ov = v->second; }
		}
	}
	if (ov.handle) cmd->bind_pipeline(pipeline_stage::pixel_shader, ov);
}
static bool es_de_objeto(uint64_t h)
{
	auto it = g_ps_code.find(h); if (it == g_ps_code.end()) return false;
	static const char k[] = "SV_IsFrontFace";
	return std::search(it->second.begin(), it->second.end(), k, k + sizeof(k) - 1) != it->second.end();
}
static void barrido_fase()
{
	std::lock_guard<std::mutex> l(g_shm); g_sweep_ov.clear();
	int f = g_sw_phase;
	for (size_t i = 0; i < g_ids.size(); i++) {
		if (f == 0) break;
		bool blanco = f == 2 ? true : f == 1 ? false : (((i + 1) >> (f - 3)) & 1) != 0;
		g_sweep_ov[g_ids[i]] = blanco ? g_white : g_black;
	}
}
static void barrido_iniciar()
{
	if (!g_dev) return;
	std::vector<uint8_t> w, b;
	if (!g_white.handle && leer(g_dumpdir + "\\blanco.dxbc", w)) g_white = crear_ps(w);
	if (!g_black.handle && leer(g_dumpdir + "\\negro.dxbc", b)) g_black = crear_ps(b);
	if (!g_white.handle || !g_black.handle) { log("dlss5: barrido: faltan blanco.dxbc / negro.dxbc en DumpDir"); return; }
	g_ids.clear();
	{ std::lock_guard<std::mutex> l(g_shm); for (auto& kv : g_draws) if (kv.first && es_de_objeto(kv.first)) g_ids.push_back(kv.first); }
	if (g_ids.empty()) { log("dlss5: barrido: pulsa F2 antes (lista de shaders vacía)"); return; }
	int bits = 0; while ((1u << bits) <= g_ids.size()) bits++;
	g_sw_nphase = 3 + bits;
	std::string dir = g_dumpdir + "\\barrido"; CreateDirectoryA(dir.c_str(), nullptr);
	FILE* f = fopen((dir + "\\ids.txt").c_str(), "w");
	if (f) { for (size_t i = 0; i < g_ids.size(); i++) fprintf(f, "%u %016llx\n", (unsigned)(i + 1), (unsigned long long)g_ids[i]); fclose(f); }
	g_sw_phase = 0; g_sw_wait = 4; barrido_fase();
	log("dlss5: barrido de %u shaders de objeto en %d fases", (unsigned)g_ids.size(), g_sw_nphase);
}
static void barrido_tick()
{
	if (g_sw_phase < 0 || g_sw_name[0]) return;
	if (--g_sw_wait > 0) return;
	snprintf(g_sw_name, sizeof(g_sw_name), "%s\\barrido\\fase_%02d.bmp", g_dumpdir.c_str(), g_sw_phase);
}
static const char* barrido_nombre() { return g_sw_name[0] ? g_sw_name : nullptr; }
static void barrido_hecho()
{
	g_sw_name[0] = 0;
	if (++g_sw_phase >= g_sw_nphase) { g_sw_phase = -1; std::lock_guard<std::mutex> l(g_shm); g_sweep_ov.clear(); log("dlss5: barrido terminado"); return; }
	g_sw_wait = 4; barrido_fase();
}
static void contar() { if (g_count_state == 2) { std::lock_guard<std::mutex> l(g_shm); g_draws[g_cur_ps]++; } }
// Texturas que el juego rellena con Map/Unmap: se toma la huella al desmapear (datos completos).
static std::map<uint64_t, std::pair<const uint8_t*, uint32_t>> g_mapped;
static void on_map_texture_region(device* dev, resource r, uint32_t sub, const subresource_box* box, map_access, subresource_data* data)
{
	if (sub != 0 || (box && (box->left != 0 || box->top != 0))) return;
	resource_desc d = dev->get_resource_desc(r);
	if (d.type != resource_type::texture_2d || !data || !data->data) return;
	std::lock_guard<std::mutex> l(g_tm);
	g_mapped[r.handle] = { (const uint8_t*)data->data, data->row_pitch };
}
static void on_unmap_texture_region(device* dev, resource r, uint32_t sub)
{
	if (sub != 0) return;
	std::pair<const uint8_t*, uint32_t> m;
	{ std::lock_guard<std::mutex> l(g_tm); auto it = g_mapped.find(r.handle); if (it == g_mapped.end()) return; m = it->second; g_mapped.erase(it); }
	resource_desc d = dev->get_resource_desc(r);
	{ std::lock_guard<std::mutex> l(g_tm); if (++g_map_n[r.handle] > 1) return; }   // dinámica: no se rehashea cada fotograma
	size_t n = format_slice_pitch(d.texture.format, m.second, d.texture.height);
	if (n == 0 || n > (16u << 20)) return;
	uint64_t h = hash_datos(m.first, n);
	std::lock_guard<std::mutex> l(g_tm);
	TexInfo& ti = g_tex_of[r.handle]; ti.w = d.texture.width; ti.h = d.texture.height; ti.hash = h;
}
// Texturas rellenadas por copia (CopyResource/CopySubresourceRegion) desde otra que sí tiene huella: la copia hereda la huella.
static void propagar_huella(device* dev, resource src, resource dst)
{
	if (src.handle == dst.handle) return;
	resource_desc dd = dev->get_resource_desc(dst);
	if (dd.type != resource_type::texture_2d) return;
	std::lock_guard<std::mutex> l(g_tm);
	auto it = g_tex_of.find(src.handle); if (it == g_tex_of.end() || !it->second.hash) return;
	TexInfo& t = g_tex_of[dst.handle]; t.w = dd.texture.width; t.h = dd.texture.height;
	if (!t.hash) t.hash = it->second.hash;
}
static bool on_copy_resource(command_list* cmd, resource src, resource dst)
{
	propagar_huella(cmd->get_device(), src, dst);
	return false;
}
static bool on_copy_texture_region(command_list* cmd, resource src, uint32_t src_sub, const subresource_box* sb, resource dst, uint32_t dst_sub, const subresource_box* db, filter_mode)
{
	if (src_sub == 0 && dst_sub == 0 && !sb && !db) propagar_huella(cmd->get_device(), src, dst);
	return false;
}
// Texturas que el juego crea vacías y rellena después (UpdateSubresource): se toma la huella al subir los datos completos.
static bool on_update_texture_region(device* dev, const subresource_data& data, resource dest, uint32_t sub, const subresource_box* box)
{
	if (sub != 0 || !data.data || !data.row_pitch) return false;
	resource_desc d = dev->get_resource_desc(dest);
	if (d.type != resource_type::texture_2d) return false;
	if (box && (box->left != 0 || box->top != 0 || box->right < d.texture.width || box->bottom < d.texture.height)) return false;
	size_t n = format_slice_pitch(d.texture.format, data.row_pitch, d.texture.height);
	if (n == 0 || n > (32u << 20)) return false;
	{ std::lock_guard<std::mutex> l(g_tm); if (++g_map_n[dest.handle] > 1) return false; }   // subida repetida: dinámica
	uint64_t h = hash_datos(data.data, n);
	std::lock_guard<std::mutex> l(g_tm);
	TexInfo& ti = g_tex_of[dest.handle]; ti.w = d.texture.width; ti.h = d.texture.height; ti.hash = h;
	return false;
}
static void contar_tex(uint64_t indices)
{
	if (g_tex_state != 2) return;
	std::lock_guard<std::mutex> l(g_tm);
	for (uint32_t slot = 0; slot < 8; slot++) {   // ranuras t0..t7
		uint64_t res = g_srv_now[slot];
		if (!res && slot > 0) continue;
		TexInfo ti; auto it = g_tex_of.find(res); if (it != g_tex_of.end()) ti = it->second;
		uint64_t key = ti.hash ? ti.hash : (0x8000000000000000ull | res);
		TexUse& u = g_tex_use[{ { g_cur_ps, key }, slot }]; u.draws++; u.indices += indices; u.w = ti.w; u.h = ti.h; u.uso = ti.uso; u.fmt = ti.fmt;
	}
}
static void on_push_descriptors(command_list* cmd, shader_stage stages, pipeline_layout, uint32_t, const descriptor_table_update& up)
{
	if (((uint32_t)stages & (uint32_t)shader_stage::pixel) == 0) return;
	if (up.type != descriptor_type::shader_resource_view || !up.descriptors) return;
	const resource_view* v = (const resource_view*)up.descriptors;
	device* dev = cmd->get_device();
	std::lock_guard<std::mutex> l(g_tm);
	for (uint32_t i = 0; i < up.count; i++) {
		uint32_t s = up.binding + up.array_offset + i; if (s >= 128) continue;
		if (!v[i].handle) { g_srv_now[s] = 0; continue; }   // ranura desenlazada: el juego pasa vistas vacías
		g_srv_now[s] = dev->get_resource_from_view(v[i]).handle;
	}
}
static void volcar_texturas()
{
	std::string dir = g_dumpdir + "\\texturas"; CreateDirectoryA(dir.c_str(), nullptr);
	std::vector<std::pair<uint32_t, std::pair<std::pair<uint64_t, uint64_t>, uint32_t>>> v;
	{ std::lock_guard<std::mutex> l(g_tm); for (auto& kv : g_tex_use) v.push_back({ kv.second.draws, kv.first }); }
	std::sort(v.rbegin(), v.rend());
	char path[600]; snprintf(path, sizeof(path), "%s\\fotograma_%07u.txt", dir.c_str(), (unsigned)g_frame);
	FILE* f = fopen(path, "w"); if (!f) return;
	fprintf(f, "pixel_shader textura ranura w h dibujos indices uso formato\n");
	{
		std::lock_guard<std::mutex> l(g_tm);
		for (auto& e : v) { const TexUse& u = g_tex_use[e.second]; fprintf(f, "%016llx %016llx %u %u %u %u %llu %08x %u\n", (unsigned long long)e.second.first.first, (unsigned long long)e.second.first.second, (unsigned)e.second.second, u.w, u.h, u.draws, (unsigned long long)u.indices, (unsigned)u.uso, (unsigned)u.fmt); }
	}
	fclose(f);
	log("dlss5: texturas: %u parejas shader-textura -> %s", (unsigned)v.size(), path);
}
static bool on_draw(command_list* cmd, uint32_t vertex_count, uint32_t, uint32_t, uint32_t) { contar(); contar_tex(vertex_count); enlazar_material(cmd); return false; }
static bool on_draw_indexed(command_list* cmd, uint32_t index_count, uint32_t, uint32_t, int32_t, uint32_t) { contar(); contar_tex(index_count); enlazar_material(cmd); return false; }

// se llama una vez por fotograma (en on_finish_effects)
static void shaders_por_fotograma(effect_runtime* rt)
{
	if (!g_dev) g_dev = rt->get_device();
	static bool cargado = false; if (!cargado && g_dev) { cargado = true; cargar_vivo(); cargar_materiales(); }
	if (rt->is_key_pressed(VK_F9)) { cargar_vivo(); cargar_materiales(); }
	// Recarga automática: auto.py toca <DumpDir>\vivo\.listo cuando instala shaders nuevos; se mira cada ~2 s.
	{
		static int cuenta = 0; static FILETIME visto = {};
		if (++cuenta >= 120) {
			cuenta = 0; WIN32_FILE_ATTRIBUTE_DATA fa;
			if (GetFileAttributesExA((g_dumpdir + "\\vivo\\.listo").c_str(), GetFileExInfoStandard, &fa)) {
				bool primera = !visto.dwLowDateTime && !visto.dwHighDateTime;
				if (CompareFileTime(&fa.ftLastWriteTime, &visto) != 0) {
					visto = fa.ftLastWriteTime;
					if (!primera) { log("dlss5: shaders nuevos de auto.py: recargando"); cargar_vivo(); cargar_materiales(); }
				}
			}
		}
	}
	if (rt->is_key_pressed(VK_F4)) { g_live_on = !g_live_on; log("dlss5: shaders propios %s", g_live_on ? "ENCENDIDOS" : "apagados"); }
	if (rt->is_key_pressed(VK_F10) && g_sw_phase < 0) barrido_iniciar();
	barrido_tick();
	if (rt->is_key_pressed(VK_F12) && g_tex_state == 0) { g_tex_state = 1; log("dlss5: contando texturas del próximo fotograma"); }
	if (g_tex_state == 1) { std::lock_guard<std::mutex> l(g_tm); g_tex_use.clear(); g_tex_state = 2; }
	else if (g_tex_state == 2) { g_tex_state = 0; volcar_texturas(); }
	if (rt->is_key_pressed(VK_F2) && g_count_state == 0) { g_count_state = 1; log("dlss5: contando shaders del próximo fotograma"); return; }
	if (g_count_state == 1) { std::lock_guard<std::mutex> l(g_shm); g_draws.clear(); g_count_state = 2; return; }
	if (g_count_state == 2) {
		g_count_state = 0;
		std::vector<std::pair<uint32_t, uint64_t>> v;
		{ std::lock_guard<std::mutex> l(g_shm); for (auto& kv : g_draws) v.push_back({ kv.second, kv.first }); }
		std::sort(v.rbegin(), v.rend());
		std::string dir = g_dumpdir + "\\shaders"; CreateDirectoryA(dir.c_str(), nullptr);
		log("dlss5: === fotograma contado: %u pixel shaders distintos ===", (unsigned)v.size());
		for (auto& e : v) {
			log("dlss5: ps %016llx  %u dibujos", (unsigned long long)e.second, e.first);
			std::lock_guard<std::mutex> l(g_shm); auto it = g_ps_code.find(e.second); if (it == g_ps_code.end()) continue;
			char path[600]; snprintf(path, sizeof(path), "%s\\%016llx.dxbc", dir.c_str(), (unsigned long long)e.second);
			FILE* f = fopen(path, "wb"); if (f) { fwrite(it->second.data(), 1, it->second.size(), f); fclose(f); }
		}
	}
}

// Cartel de estado siempre visible (arriba a la derecha). Se dibuja después de las capturas F11, así que no sale en ellas.
static void linea(const char* nombre, bool on, const char* extra = "")
{
	ImGui::TextUnformatted(nombre); ImGui::SameLine(190);
	ImGui::TextColored(on ? ImVec4(0.46f, 0.73f, 0.0f, 1) : ImVec4(0.95f, 0.3f, 0.3f, 1), "%s%s", on ? "ENCENDIDO" : "apagado", extra);
}
static void on_overlay(effect_runtime* rt)
{
	ImGui::SetNextWindowPos(ImVec2(ImGui::GetIO().DisplaySize.x - 12, 12), ImGuiCond_Always, ImVec2(1, 0));
	ImGui::SetNextWindowBgAlpha(0.6f);
	const ImGuiWindowFlags fl = ImGuiWindowFlags_NoDecoration | ImGuiWindowFlags_AlwaysAutoResize | ImGuiWindowFlags_NoInputs |
		ImGuiWindowFlags_NoSavedSettings | ImGuiWindowFlags_NoFocusOnAppearing | ImGuiWindowFlags_NoNav;
	if (ImGui::Begin("##estado_dmc4", nullptr, fl)) {
		linea("DLSS 5 (F7)", g_enabled && g_ctl && g_ctl->server_ready);
		effect_technique t = rt->find_technique("qUINT_mxao.fx", "MXAO");
		linea("SSAO (F3)", t.handle != 0 && rt->get_technique_state(t));
		char extra[32]; snprintf(extra, sizeof(extra), "  (%u)", (unsigned)g_live.size());
		linea("Shaders propios (F4)", g_live_on && !g_live.empty(), extra);
		if (g_sw_phase >= 0) ImGui::TextUnformatted("Barrido en curso...");
	}
	ImGui::End();
}

static void draw_panel(effect_runtime* rt)
{
	ImGui::Checkbox("DLSS 5 activado (F7)", &g_enabled);
	ImGui::SameLine(); ImGui::Checkbox("Pantalla partida (F5)", &g_split);
	if (g_ctl && g_ctl->server_ready)
		ImGui::Text("%.1f ms por imagen  ·  %u imágenes  ·  resultado 0x%08X", g_ctl->last_ms, g_ctl->frames, g_ctl->last_result);
	else
		ImGui::TextUnformatted(g_failed ? "Error: mira ReShade.log y nrserver.log" : "Arrancando DLSS 5...");
	ImGui::Separator();
	ImGui::TextUnformatted("Nuestro post-proceso");
	ImGui::SliderFloat("Amplificar", &g_amp, 0.0f, 4.0f, "x%.2f");
	ImGui::SliderFloat("Color de DLSS 5", &g_keep, 0.0f, 1.0f, "%.2f");
	if (ImGui::IsItemHovered()) ImGui::SetTooltip("0 = colores del juego (solo luz y detalle de DLSS 5)\n1 = colores de DLSS 5");
	if (ImGui::Checkbox("Acumular imagenes (vectores de movimiento)", &g_accum) && g_ctl) g_ctl->reset_req = 1;
	if (ImGui::IsItemHovered()) ImGui::SetTooltip("DLSS 5 usa las imagenes anteriores (recolocadas con los vectores de DLSS5_Feed.fx)\nIgual que en los juegos con DLSS: quita el grano. Necesita DLSS5_Feed.fx activo.");
	if (g_ctl) ImGui::Text(g_ctl->have_guides ? "Vectores y profundidad: OK" : "Vectores y profundidad: NO (sin acumulacion)");
	ImGui::SliderFloat("Estabilidad temporal (nuestra)", &g_temporal, 0.0f, 0.95f, "%.2f");
	if (ImGui::IsItemHovered()) ImGui::SetTooltip("Mezcla el cambio de luz con el de las imagenes anteriores para quitar el parpadeo.\n0 = sin memoria; 0,9 = muy estable (puede dejar algo de estela)");
	ImGui::Separator();
	ImGui::TextUnformatted("Modelo DLSS 5");
	ImGui::SliderFloat("Fuerza de tono", &g_tone, 0.0f, 5.0f, "%.2f");
	ImGui::SliderFloat("Estructura local", &g_struct, 0.0f, 3.0f, "%.2f");
	ImGui::SliderFloat("Piel", &g_skin, -1.0f, 3.0f, g_skin < 0 ? "automática" : "%.2f");
	ImGui::SliderInt("Estilo", &g_style, 0, 3);
	ImGui::Separator();
	if (ImGui::Button("Guardar")) {
		reshade::set_config_value(rt, "DLSS5", "Enabled", g_enabled);
		reshade::set_config_value(rt, "DLSS5", "Split", g_split);
		reshade::set_config_value(rt, "DLSS5", "Amplify", g_amp);
		reshade::set_config_value(rt, "DLSS5", "KeepBright", g_keep);
		reshade::set_config_value(rt, "DLSS5", "Tone", g_tone);
		reshade::set_config_value(rt, "DLSS5", "Structure", g_struct);
		reshade::set_config_value(rt, "DLSS5", "Skin", g_skin);
		reshade::set_config_value(rt, "DLSS5", "Style", g_style);
		reshade::set_config_value(rt, "DLSS5", "Temporal", g_temporal);
		reshade::set_config_value(rt, "DLSS5", "Accumulate", g_accum);
		log("dlss5: configuración guardada");
	}
	ImGui::SameLine();
	if (ImGui::Button("Valores por defecto")) { g_amp = 1; g_keep = 0; g_tone = 1; g_struct = 1; g_skin = -1; g_style = 0; g_temporal = 0.8f; }
}

BOOL APIENTRY DllMain(HMODULE hmod, DWORD reason, LPVOID)
{
	switch (reason)
	{
	case DLL_PROCESS_ATTACH:
		if (!reshade::register_addon(hmod)) return FALSE;
		reshade::register_event<reshade::addon_event::init_effect_runtime>(on_init_runtime);
		reshade::register_event<reshade::addon_event::destroy_effect_runtime>(on_destroy_runtime);
		reshade::register_event<reshade::addon_event::reshade_finish_effects>(on_finish_effects);
		reshade::register_overlay("DLSS 5", draw_panel);
		reshade::register_event<reshade::addon_event::reshade_overlay>(on_overlay);
		reshade::register_event<reshade::addon_event::init_resource>(on_init_resource);
		reshade::register_event<reshade::addon_event::init_resource_view>(on_init_resource_view);
		reshade::register_event<reshade::addon_event::create_pipeline>(on_create_pipeline);
		reshade::register_event<reshade::addon_event::init_pipeline>(on_init_pipeline);
		reshade::register_event<reshade::addon_event::destroy_pipeline>(on_destroy_pipeline);
		reshade::register_event<reshade::addon_event::destroy_resource>(on_destroy_resource);
		reshade::register_event<reshade::addon_event::bind_pipeline>(on_bind_pipeline);
		reshade::register_event<reshade::addon_event::draw>(on_draw);
		reshade::register_event<reshade::addon_event::draw_indexed>(on_draw_indexed);
		reshade::register_event<reshade::addon_event::push_descriptors>(on_push_descriptors);
		reshade::register_event<reshade::addon_event::update_texture_region>(on_update_texture_region);
		reshade::register_event<reshade::addon_event::map_texture_region>(on_map_texture_region);
		reshade::register_event<reshade::addon_event::unmap_texture_region>(on_unmap_texture_region);
		reshade::register_event<reshade::addon_event::copy_resource>(on_copy_resource);
		reshade::register_event<reshade::addon_event::copy_texture_region>(on_copy_texture_region);
		break;
	case DLL_PROCESS_DETACH:
		stop_server();
		reshade::unregister_addon(hmod);
		break;
	}
	return TRUE;
}
