# Lector/escritor mínimo de modelos MOD v0xD2 de DMC4 SE (MT Framework) + subdivisión suave.
# Probado con armas (wp001 Red Queen). Formato deducido del archivo:
#   cabecera: u16 huesos @6, u16 mallas @8, u16 materiales @0xA, u32 vértices @0xC, u32 índices @0x10,
#             u32 triángulos @0x14, u32 tamaño VB @0x18, offsets: huesos @0x24, grupos @0x28, materiales @0x2C,
#             mallas @0x30, VB @0x34, IB @0x38, fin @0x3C; esfera @0x40, caja min @0x50, caja max @0x60.
#   malla (48 bytes): u16 tipo @0, u16 nvert @2, ... u8 stride @0xA, u32 offset VB (bytes) @0x10, u32 formato @0x14,
#                     u32 inicio índices @0x18, u32 nº índices @0x1C, u16 índice min @0x28, u16 índice max @0x2A.
#   vértice stride 20 (formato 0xa8fab019): s16 pos[3] + s16 hueso, s8 normal[4], s8 tangente[4], f16 uv[2].
#   posición = caja_min + s16/32767 * max(caja_max - caja_min)  (misma escala en los 3 ejes)
import struct, sys
import numpy as np

MESH_SZ = 48

class Mod:
    def __init__(self, data):
        self.d = bytearray(data)
        h = self.d
        self.nmesh = struct.unpack_from('<H', h, 8)[0]
        self.off_mesh, self.off_vb, self.off_ib, self.off_end = struct.unpack_from('<4I', h, 0x30)
        self.bmin = np.array(struct.unpack_from('<3f', h, 0x50)); self.bmax = np.array(struct.unpack_from('<3f', h, 0x60))
        self.scale = float((self.bmax - self.bmin).max())  # escala única para los 3 ejes
        self.meshes = []
        for i in range(self.nmesh):
            o = self.off_mesh + i * MESH_SZ
            m = dict(raw=bytes(h[o:o + MESH_SZ]))
            m['nv'] = struct.unpack_from('<H', h, o + 2)[0]
            m['stride'] = h[o + 0xA]
            m['vboff'], m['fmt'], m['istart'], m['icount'] = struct.unpack_from('<4I', h, o + 0x10)
            m['vstart'] = struct.unpack_from('<I', h, o + 0x0C)[0]  # primer vértice dentro del bloque compartido
            a = self.off_vb + m['vboff'] + m['vstart'] * m['stride']
            vb = h[a: a + m['nv'] * m['stride']]
            m['vb'] = np.frombuffer(bytes(vb), np.uint8).reshape(m['nv'], m['stride']).copy()
            ib = np.frombuffer(bytes(h[self.off_ib + 2 * m['istart']: self.off_ib + 2 * (m['istart'] + m['icount'])]), '<u2')
            m['tris'] = ib.reshape(-1, 3).astype(np.int64) - m['vstart']
            self.meshes.append(m)
        self.tail = bytes(h[self.off_end:])

    def pos(self, m):
        q = m['vb'][:, 0:6].copy().view('<i2').astype(np.float64)
        return self.bmin + q / 32767.0 * self.scale

    def write(self):
        h = bytearray(self.d[:self.off_vb])
        vb = bytearray(); ib = bytearray(); istart = 0; ntri = 0; nv = 0
        for i, m in enumerate(self.meshes):
            o = self.off_mesh + i * MESH_SZ
            raw = bytearray(m['raw'])
            struct.pack_into('<H', raw, 2, len(m['vb']))
            struct.pack_into('<I', raw, 0x0C, 0)
            struct.pack_into('<I', raw, 0x10, len(vb))
            struct.pack_into('<I', raw, 0x18, istart)
            struct.pack_into('<I', raw, 0x1C, m['tris'].size)
            struct.pack_into('<HH', raw, 0x28, int(m['tris'].min()), int(m['tris'].max()))
            h[o:o + MESH_SZ] = raw
            vb += m['vb'].tobytes(); ib += m['tris'].astype('<u2').tobytes()
            istart += m['tris'].size; ntri += len(m['tris']); nv += len(m['vb'])
        struct.pack_into('<III', h, 0x0C, nv, istart, ntri)
        struct.pack_into('<I', h, 0x18, len(vb))
        struct.pack_into('<II', h, 0x38, self.off_vb + len(vb), self.off_vb + len(vb) + len(ib))
        return bytes(h + vb + ib + self.tail)

def subdivide_pn(mod, m, curvar=True):
    """Una subdivisión: cada triángulo -> 4. Vértices originales intactos; los nuevos (mitad de arista) se curvan
    según las normales (triángulos PN). Si los dos extremos tienen normales muy distintas (arista viva), queda recto."""
    vb = m['vb']; P = mod.pos(m)
    N = vb[:, 8:11].view(np.int8).astype(np.float64) / 127.0
    N /= np.linalg.norm(N, axis=1, keepdims=True) + 1e-9
    T = vb[:, 12:16].view(np.int8).astype(np.float64)
    UV = vb[:, 16:20].copy().view('<f2').astype(np.float64)
    # Para cada arista (por posiciones soldadas) se prueban las normales de TODAS sus copias (una por superficie
    # que la comparte: p.ej. la tapa plana y el lateral curvo de un casquillo) y se usa la curva mayor.
    # Así el contorno de un círculo se redondea aunque sea arista viva, y una arista recta sigue recta (w = 0).
    key = np.round(P / (mod.scale * 1e-5)).astype(np.int64)
    _, weld = np.unique(key, axis=0, return_inverse=True); weld = weld.ravel()
    copias = {}
    for a, b, c in m['tris']:
        for u, v in ((a, b), (b, c), (c, a)):
            wu, wv = weld[u], weld[v]
            k2 = (wu, wv) if wu < wv else (wv, wu)
            pair = (N[u], N[v]) if wu < wv else (N[v], N[u])
            copias.setdefault(k2, []).append(pair)
    def curva(p0, p1, n0, n1):
        d = p1 - p0; w01, w10 = np.dot(d, n0), np.dot(-d, n1)
        b1 = (2 * p0 + p1 - w01 * n0) / 3; b2 = (2 * p1 + p0 - w10 * n1) / 3
        return (p0 + 3 * b1 + 3 * b2 + p1) / 8
    edges = {}; new_rows = []; base = len(vb)
    def mid(a, b):
        key = (min(a, b), max(a, b))
        if key in edges: return edges[key]
        p0, p1, n0, n1 = P[a], P[b], N[a], N[b]
        wa, wb = weld[a], weld[b]
        lo, hi = (a, b) if wa < wb else (b, a)
        lin = (p0 + p1) / 2; pm = lin; best = -1.0
        for c0, c1 in ([] if not curvar else  copias.get((min(wa, wb), max(wa, wb)), [(N[lo], N[hi])])):
            if np.dot(c0, c1) < 0.6: continue  # >53° entre normales: es una esquina (caja), no una curva
            q = curva(P[lo], P[hi], c0, c1); dd = np.linalg.norm(q - lin)
            if dd > best: best, pm = dd, q
        nm = n0 + n1; nm /= np.linalg.norm(nm) + 1e-9
        row = vb[a].copy()
        q = np.clip(np.round((pm - mod.bmin) / mod.scale * 32767), -32768, 32767).astype('<i2')
        row[0:6] = q.view(np.uint8)
        row[8:11] = np.clip(np.round(nm * 127), -127, 127).astype(np.int8).view(np.uint8)
        t = (T[a] + T[b]) / 2; row[12:16] = np.clip(np.round(t), -127, 127).astype(np.int8).view(np.uint8)
        row[16:20] = ((UV[a] + UV[b]) / 2).astype('<f2').view(np.uint8)
        idx = base + len(new_rows); new_rows.append(row); edges[key] = idx
        return idx
    tris = []
    for a, b, c in m['tris']:
        ab, bc, ca = mid(a, b), mid(b, c), mid(c, a)
        tris += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
    m['vb'] = np.vstack([vb] + new_rows) if new_rows else vb
    m['tris'] = np.array(tris, np.int64)

def to_obj(mod, path, only_stride=20):
    with open(path, 'w') as f:
        vo = 1
        for i, m in enumerate(mod.meshes):
            if m['stride'] != only_stride: continue
            P = mod.pos(m); UV = m['vb'][:, 16:20].copy().view('<f2').astype(float)
            f.write('o malla%d\n' % i)
            for p in P: f.write('v %.5f %.5f %.5f\n' % tuple(p))
            for uv in UV: f.write('vt %.5f %.5f\n' % (uv[0], 1 - uv[1]))
            for t in m['tris'] + vo: f.write('f %d/%d %d/%d %d/%d\n' % (t[0], t[0], t[1], t[1], t[2], t[2]))
            vo += len(P)

if __name__ == '__main__':
    src, levels, out_mod, out_obj = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
    mod = Mod(open(src, 'rb').read())
    to_obj(mod, out_obj.replace('.obj', '_original.obj'))
    for m in mod.meshes:
        print('malla stride %d formato %08x: %d vértices, %d triángulos' % (m['stride'], m['fmt'], m['nv'], len(m['tris'])))
    for _ in range(levels):
        for m in mod.meshes:
            if m['stride'] == 20 and m['fmt'] == 0xa8fab019: subdivide_pn(mod, m)
    out = mod.write(); open(out_mod, 'wb').write(out)
    to_obj(mod, out_obj)
    print('tras %d nivel(es):' % levels, sum(len(m['tris']) for m in mod.meshes), 'triángulos; archivo', len(out), 'bytes')
    # comprobación: releer
    m2 = Mod(out); assert all(len(a['tris']) == len(b['tris']) for a, b in zip(m2.meshes, mod.meshes)); print('relectura ok')
