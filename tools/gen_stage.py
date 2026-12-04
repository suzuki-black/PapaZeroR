#!/usr/bin/env python3
"""モジュール(経路・区画・台本・モデル)のバイナリを作る(指示書 10.5 / 10.6)。

  gen_stage.py <出力ディレクトリ>   → modN.bin(16KB、N = 0〜7)と ids.h
stage_data.py がモジュールの中身を定義する。
"""
import math
import os
import struct
import sys
import content
from content import M
import stage_data
from stage_data import MODS

BASE = 0x8000
LIMIT = 0x4000
DATA_LIMIT = 0x2300   # 0xA300- は全モジュール共通のコード(game_ai.c・sndtest.c。tools/mkrom.py の HICODE_BASE)


def main(out):
    names = sorted(M)
    ids = {n: i + 1 for i, n in enumerate(names)}
    text = '/* tools/gen_stage.py が生成 */\n' + ''.join('#define M_%s %d\n' % (n, ids[n]) for n in names) + '#define M_COUNT %d\n' % (len(names) + 1)
    path = os.path.join(out, 'ids.h')
    if not os.path.exists(path) or open(path).read() != text:      # 変わらなければ書かない(本体を全部コンパイルし直さずに済む)
        with open(path, 'w') as f:
            f.write(text)
    for mod in MODS:
        build(mod, ids, len(names) + 1, out)
        if mod.film:
            with open(os.path.join(out, 'film%d.h' % mod.n), 'w') as f:
                f.write(mod.film.header(ids))



class Blob:
    def __init__(self):
        self.b = bytearray()
    def at(self):
        return BASE + len(self.b)
    def add(self, data):
        a = self.at()
        self.b += data
        return a


def mesh_bytes(blob, m, cache):
    vb, fb, sh, r, nv0 = m.encode()
    nr, rects = m.lod2()
    key = (bytes(vb), bytes(fb), sh)
    if key in cache:
        return cache[key]
    ra = blob.add(bytes(rects)) if nr else 0
    a = blob.add(bytes([len(m.v), len(m.f), sh, r, nr]) + struct.pack('<H', ra) + bytes([nv0]) + vb + fb)
    cache[key] = a
    return a


HDR = 2 * 4 + 2 + 2 + 2 + 2 + 2 + 2 + 2 + 4 + 4
HOOK_OFS = 24          # 見出しの中の、場面の演出のコードの番地(0 のまま書き、mkrom.py がオープニングにだけ入れる)


def build(mod, ids, nids, out):
    b = Blob()
    b.add(bytes(HDR))
    cache = {}
    pal = b.add(mod.pal)
    pal2 = b.add(mod.pal2)
    # モデル
    tab = [0] * nids
    for n in mod.models:
        tab[ids[n]] = mesh_bytes(b, M[n], cache)
    meshes = b.add(struct.pack('<%dH' % nids, *tab))
    # 区画
    secs = bytearray()
    for s in mod.sections:
        ma = mesh_bytes(b, s['mesh'], cache) if s['mesh'] else 0
        secs += struct.pack('<HhhhBBhb', ma, s['x'], s['y'], s['z'], s['spd'], s['yaw'], s['py'], s['pitch'])
    sa = b.add(secs)
    # 字幕
    strs = []
    for s in mod.strs:
        strs.append(b.add(s.encode('ascii') + b'\0'))
    st = b.add(struct.pack('<%dH' % len(strs), *strs) if strs else b'\0\0')
    name = b.add(mod.name.encode('ascii') + b'\0')
    # ボス
    ba = 0
    if mod.boss:
        d = bytearray([mod.boss['mov'], mod.boss['dist'], len(mod.boss['parts'])])
        for p in mod.boss['parts']:
            d += bytes([ids[p[0]]] + [x & 255 for x in p[1:]])
        ba = b.add(d)
    # 台本
    ev = bytearray()
    for e in sorted(mod.events, key=lambda e: e[0]):
        at, cmd, a0, a1, a2, x, y, z = e
        if isinstance(a0, str):
            a0 = ids[a0]
        ev += struct.pack('<HBBBBhhh', at, cmd, a0 & 255, a1 & 255, a2 & 255, x, y, z)
    ea = b.add(ev)
    sky = b.add(b'\0')                             # 飾りの無いモジュールも、空のデータを指す(sky_marks が 0 を確かめずにすむ)
    if mod.sky or mod.waves or mod.dust:
        # 空の飾り(src/engine/game.c の sky_marks)。(色, 方位, 仰角, 長さ) の方位・仰角は 256 で 1 周、長さ 0 = 星
        d = bytearray()
        sk = list(mod.sky)
        while sk:                                       # 筋雲・星: [点の数][色]{方位, 仰角, 長さ}。続く同じ色を 1 組にまとめる(src/engine/game.c の sky_marks が角度のまま画面へ写す)
            col = sk[0][0]
            k = 1
            while k < len(sk) and k < 255 and sk[k][0] == col:
                k += 1
            d += bytes([k, col]) + bytes(v & 255 for _, az, el, n in sk[:k] for v in (az, el, n))
            sk = sk[k:]
        for i in range(0, len(mod.dust), 80):           # 宇宙の塵(C0h を立てた組): (y, x, z)。src/engine/game.c の sky_marks が y を先に読む
            w = mod.dust[i:i + 80]
            d += bytes([len(w), mod.dust_color | 0xC0]) + bytes(v for x, y, z in w for v in (y, x, z))
        for i in range(0, len(mod.waves), 120):         # 海の白波(80h を立てた組): (x, z) は 64 単位四方の中の位置
            w = mod.waves[i:i + 120]
            d += bytes([len(w), 11 | 0x80]) + bytes(v for pt in w for v in pt)   # 11 = src/engine/engine.h の C_GND1
        sky = b.add(bytes(d) + b'\0')
    hdr = struct.pack('<HHHHHHHHHBBBBHHHH', sa, len(mod.sections), ea, len(mod.events), pal, meshes, st, ba, name,
                      mod.bgm, mod.flags, mod.weapon, mod.ahead - 1, pal2, 0, sky, mod.alt0)
    b.b[:len(hdr)] = hdr
    limit = mod.op_base - BASE if mod.op_base else DATA_LIMIT
    if len(b.b) > limit:
        sys.exit('gen_stage: モジュール %s が %d バイトで %d を超えた' % (mod.name, len(b.b), limit))
    with open(os.path.join(out, 'mod%d.bin' % mod.n), 'wb') as f:
        f.write(b.b + bytes(LIMIT - len(b.b)))
    print('gen_stage: mod%d %-24s %5d B  区画 %d 命令 %d メッシュ %d' % (mod.n, mod.name, len(b.b), len(mod.sections), len(mod.events), len(cache)))


if __name__ == '__main__':
    main(sys.argv[1])
