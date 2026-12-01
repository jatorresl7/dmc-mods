// dlss5_live: addon de ReShade (32 bits, D3D11 vía dgVoodoo) que manda cada imagen del juego a
// nrserver.exe (64 bits) por texturas compartidas, y pinta encima la imagen procesada por DLSS 5.
// Teclas: F9 / F10 = menos / más color de DLSS 5 (0..1) · F3 / F4 = menos / más amplificación (0..4) · F5 = pantalla partida · F7 = activar/desactivar · F6 / F8 = bajar / subir fuerza (LocalToneStrength).
// F11 = guarda una ráfaga de fotogramas en parejas: el mismo fotograma sin DLSS (_off) y con DLSS (_on), en DumpDir.
// ReShade.ini, sección [DLSS5]: DumpDir=<carpeta>, DumpBurst=6, DumpEvery=4, Enabled=1, Intensity=1.0, Server=<ruta nrserver.exe>, ModelDir=<carpeta del modelo>
#define ImTextureID ImU64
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
#include "dlss5_shared.h"

using namespace reshade::api;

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
	void dump_tex(ID3D11Device* dev, ID3D11DeviceContext* ctx, ID3D11Texture2D* src, const char* tag)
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
		char path[600]; snprintf(path, sizeof(path), "%s\\d%04u_f%07u_%s.bmp", g_dumpdir.c_str(), g_dumpn, g_frame, tag);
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
		if (rt->is_key_pressed(VK_F3)) amp -= 0.25f;
		if (rt->is_key_pressed(VK_F4)) amp += 0.25f;
		if (amp < 0) amp = 0; if (amp > 4) amp = 4;
		if (amp != g_amp) { g_amp = amp; log("dlss5: amplificar x%.2f", amp); }
		float keep = g_keep;
		if (rt->is_key_pressed(VK_F9)) keep -= 0.25f;
		if (rt->is_key_pressed(VK_F10)) keep += 0.25f;
		if (keep < 0) keep = 0; if (keep > 1) keep = 1;
		if (keep != g_keep) { g_keep = keep; log("dlss5: color de DLSS 5 %.2f", keep); }
		if (rt->is_key_pressed(VK_F5)) { g_split = !g_split; log("dlss5: pantalla partida %s", g_split ? "ON" : "OFF"); }
		if (rt->is_key_pressed(VK_F7)) { g_enabled = !g_enabled; log("dlss5: %s", g_enabled ? "ACTIVADO" : "desactivado"); }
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
static void on_init_resource(device*, const resource_desc& d, const subresource_data*, resource_usage usage, resource r)
{
	if (d.type != resource_type::texture_2d) return;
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
		reshade::register_event<reshade::addon_event::init_resource>(on_init_resource);
		reshade::register_event<reshade::addon_event::init_resource_view>(on_init_resource_view);
		break;
	case DLL_PROCESS_DETACH:
		stop_server();
		reshade::unregister_addon(hmod);
		break;
	}
	return TRUE;
}
