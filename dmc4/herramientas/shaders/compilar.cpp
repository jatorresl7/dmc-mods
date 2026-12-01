// compilar.exe <in.hlsl> <out.dxbc> [perfil=ps_4_0] [entrada=main]: compila HLSL con D3DCompile (d3dcompiler_47.dll de Microsoft).
#include <windows.h>
#include <d3dcompiler.h>
#include <cstdio>
#include <vector>
typedef HRESULT(WINAPI* PFN_C)(LPCVOID, SIZE_T, LPCSTR, const D3D_SHADER_MACRO*, ID3DInclude*, LPCSTR, LPCSTR, UINT, UINT, ID3DBlob**, ID3DBlob**);
int main(int argc, char** argv)
{
	if (argc < 3) { printf("uso: compilar.exe in.hlsl out.dxbc [perfil] [entrada]\n"); return 1; }
	HMODULE m = LoadLibraryA("d3dcompiler_47.dll"); PFN_C c = m ? (PFN_C)GetProcAddress(m, "D3DCompile") : nullptr;
	if (!c) { printf("no encuentro D3DCompile\n"); return 1; }
	FILE* f = fopen(argv[1], "rb"); if (!f) { printf("no abro %s\n", argv[1]); return 1; }
	fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET); std::vector<char> s(n); fread(s.data(), 1, n, f); fclose(f);
	ID3DBlob *o = nullptr, *e = nullptr;
	HRESULT hr = c(s.data(), s.size(), argv[1], nullptr, nullptr, argc > 4 ? argv[4] : "main", argc > 3 ? argv[3] : "ps_4_0", D3DCOMPILE_OPTIMIZATION_LEVEL3, 0, &o, &e);
	if (e) printf("%s\n", (const char*)e->GetBufferPointer());
	if (FAILED(hr) || !o) { printf("error 0x%08lx\n", hr); return 1; }
	FILE* g = fopen(argv[2], "wb"); fwrite(o->GetBufferPointer(), 1, o->GetBufferSize(), g); fclose(g);
	printf("ok %s (%u bytes)\n", argv[2], (unsigned)o->GetBufferSize()); return 0;
}
