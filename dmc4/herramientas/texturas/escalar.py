# escalar.py <modelo.pth> <salida_dir> <png...> : x4 con la IA y luego reduce a x2 (Lanczos)
import sys, torch, numpy as np, os
from PIL import Image
from spandrel import ModelLoader
m = ModelLoader().load_from_file(sys.argv[1]).cuda().eval()
HALF = m.supports_half
if HALF: m = m.half()
def run(x, T=256, O=16):
    # inferencia por mosaicos para no llenar la VRAM
    _, _, H, W = x.shape; S = 4
    out = torch.zeros(1, 3, H*S, W*S, device='cuda')
    for y0 in range(0, H, T):
        for x0 in range(0, W, T):
            ya, xa = max(0, y0-O), max(0, x0-O); yb, xb = min(H, y0+T+O), min(W, x0+T+O)
            r = m(x[:, :, ya:yb, xa:xb]).float()
            oy, ox = (y0-ya)*S, (x0-xa)*S
            hh, ww = (min(H, y0+T)-y0)*S, (min(W, x0+T)-x0)*S
            out[:, :, y0*S:y0*S+hh, x0*S:x0*S+ww] = r[:, :, oy:oy+hh, ox:ox+ww]
    return out
out = sys.argv[2]
for f in sys.argv[3:]:
    im = Image.open(f); rgba = im.convert('RGBA'); a = rgba.getchannel('A')
    x = torch.from_numpy(np.asarray(rgba.convert('RGB'))).permute(2, 0, 1)[None].float().div(255).cuda()
    x = x.half() if HALF else x
    with torch.no_grad():
        y = run(x).clamp(0, 1)[0].permute(1, 2, 0).float().cpu().numpy()
    up = Image.fromarray((y * 255 + 0.5).astype(np.uint8))
    w, h = im.size
    up2 = up.resize((w * 2, h * 2), Image.LANCZOS)
    up2.putalpha(a.resize((w * 2, h * 2), Image.LANCZOS))
    b = os.path.basename(f)
    up2.save(os.path.join(out, b.replace('.png', '_' + os.environ.get('SUF','ia') + '.png')))
    print(b, im.size, '->', up2.size, flush=True)
