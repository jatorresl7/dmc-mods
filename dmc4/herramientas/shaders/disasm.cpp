// disasm.exe <carpeta>: desensambla cada *.dxbc de la carpeta a *.asm con D3DDisassemble (d3dcompiler_47.dll de Microsoft).
// Se ejecuta con Wine/Proton; poner d3dcompiler_47.dll nativo al lado (WINEDLLOVERRIDES=d3dcompiler_47=n).
#include <windows.h>
#include <d3dcompiler.h>
#include <cstdio>
#include <string>
#include <vector>
typedef HRESULT(WINAPI* PFN_Dis)(LPCVOID, SIZE_T, UINT, LPCSTR, ID3DBlob**);
int main(int argc, char** argv)
{
	if (argc < 2) { printf("uso: disasm.exe <carpeta>\n"); return 1; }
	HMODULE m = LoadLibraryA("d3dcompiler_47.dll");
	PFN_Dis dis = m ? (PFN_Dis)GetProcAddress(m, "D3DDisassemble") : nullptr;
	if (!dis) { printf("no encuentro D3DDisassemble\n"); return 1; }
	std::string dir = argv[1]; WIN32_FIND_DATAA fd; int n = 0, err = 0;
	HANDLE h = FindFirstFileA((dir + "\\*.dxbc").c_str(), &fd);
	if (h == INVALID_HANDLE_VALUE) { printf("sin .dxbc\n"); return 1; }
	do {
		std::string in = dir + "\\" + fd.cFileName; FILE* f = fopen(in.c_str(), "rb"); if (!f) continue;
		fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET); std::vector<char> b(sz); fread(b.data(), 1, sz, f); fclose(f);
		ID3DBlob* o = nullptr;
		if (SUCCEEDED(dis(b.data(), b.size(), 0, nullptr, &o)) && o) {
			std::string out = in.substr(0, in.size() - 5) + ".asm"; FILE* g = fopen(out.c_str(), "wb");
			fwrite(o->GetBufferPointer(), 1, o->GetBufferSize() - 1, g); fclose(g); o->Release(); n++;
		} else err++;
	} while (FindNextFileA(h, &fd));
	printf("desensamblados %d, errores %d\n", n, err); return 0;
}
