#!/usr/bin/env bash
# Compila nrserver.exe (64 bits) y dlss5_live.addon32 (32 bits)
set -euo pipefail
cd "$(dirname "$0")"
S64=$HOME/captures/dmc5/tools/xwin-sdk
S32=$HOME/captures/dmc5/tools/xwin-sdk-x86
RS=$HOME/captures/dmc5/tools/reshade-src/include
EXT=$HOME/captures/dmc4/dlss5_live   # imgui/ y ngx/ (cabeceras de terceros, fuera del repo)
inc() { echo /imsvc "$1/crt/include" /imsvc "$1/sdk/include/ucrt" /imsvc "$1/sdk/include/um" /imsvc "$1/sdk/include/shared"; }
FL="/std:c++17 /O2 /EHsc /MT /utf-8 -Wno-unused-command-line-argument -Wno-deprecated-declarations -Wno-microsoft-cast"
clang-cl --target=x86_64-pc-windows-msvc $FL $(inc $S64) /I "$EXT" nrserver.cpp /Fe:nrserver.exe -fuse-ld=lld \
  /link -libpath:"$S64/crt/lib/x86_64" -libpath:"$S64/sdk/lib/um/x86_64" -libpath:"$S64/sdk/lib/ucrt/x86_64"
clang-cl --target=i686-pc-windows-msvc $FL /LD $(inc $S32) /I "$RS" /I "$EXT/imgui" dlss5_live.cpp /Fe:dlss5_live.addon32 -fuse-ld=lld \
  /link -libpath:"$S32/crt/lib/x86" -libpath:"$S32/sdk/lib/um/x86" -libpath:"$S32/sdk/lib/ucrt/x86" d3d11.lib dxgi.lib
rm -f *.obj *.lib *.exp
ls -la nrserver.exe dlss5_live.addon32
