#!/usr/bin/env python3
"""映像の場面の絵(tools/film_hd.py の 128×80 の PNG)を、半ドットずらしの映像データにする。

SCREEN 3 の絵 2 枚(相 A・相 B)を垂直帰線ごとに交互に出し、相 B を右と上へ 2 ドットずらす(MsxVideoGame の sc3s と同じ考え方)。
目には 2 枚の光の平均が見えるので、平均が元の絵に近くなるよう 2 枚の色を合わせて決める。

  film_vid.py <PNG のフォルダ> <1 枚あたりのティック数> <出力 .bin> <出力 .h> [前と同じ色を残す強さ] [ちらつきを嫌う強さ] [物の重み] [番号=RGB …] [cut] [ord] [bg=背景だけの絵を使うカット,…] [カット:番号=RGB …]
  物の重み(0 = 使わない): 色を選ぶとき、背景だけの絵と違う所(機体・台地)をこの倍で数え、そこでは背景の色をひいきしない(ほかの所は背景の色そのものに戻す)
  番号=RGB: 固定する色(字幕の話し手の色など。例 3=150)。cut: カットごと(背景だけの絵 bgNNNN.png ごと)に色を選ぶ

■ 1 枚の並び(2,592 バイト。再生側は RAM に広げてから、裏の VRAM へ全部送る)
  0-1279 = 相 A のパターン(横 2 ブロック × 縦 8 行 = 8 バイトの組 × 160)、1280-2559 = 相 B、2560-2591 = 相 B の 41 行目(下の端に 2 ドット出る)
■ 命令
  00nnnnnn 値…   n + 1 バイトをそのまま
  01nnnnnn       n + 1 バイトは前の絵のまま(n < 62)
  7Eh n          63 + n バイトは前の絵のまま
  7Fh            1 枚の終わり
  10nnnnnn 値    同じ値を n + 2 バイト
  11nnnnnn 下 上 広げている最中の並びの(上下)番目から n + 4 バイトを写す(前にあれば今の絵、後ろにあれば前の絵)
"""
import glob
import multiprocessing as mp
import sys
import numpy as np
from PIL import Image

N, FLICK = 2592, .15
HIDE = 4                                              # 左 8 ドットは隠れる(R#25 の MSK)
LUM = np.array([.2126, .7152, .0722])
FIX = {0: (0, 0, 0), 1: (0, 0, 0), 2: (7, 7, 7), 4: (7, 4, 1)}      # 字幕の帯と共通の色(黒・父の白・ヒナの橙)
FREE = [i for i in range(16) if i not in FIX]
lin = lambda x: np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4)
gam = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.maximum(x, 1e-9) ** (1 / 2.4) - .055)
cy, cx = np.mgrid[0:80, 0:128]
IA = (cy // 2 * 64 + cx // 2).ravel()
IB = ((cy + 1) // 2 * 64 + np.maximum(cx - 1, 0) // 2).ravel()
SEEN = (cx >= HIDE).ravel()

ORD = None        # 「ord」を付けたとき: A の組に明るい方の色を置く。そろえないと、同じ 2 色を逆順に使う区画が平らな面の中で隣り合い、境目に片方の色だけの線が出る
def mix(pal):
    p = lin(np.asarray(pal) / 7.)
    y = np.asarray(pal) / 7. @ LUM
    if ORD: return gam((p[:, None] + p[None]) / 2).reshape(-1, 3), (FLICK * (y[:, None] - y[None]) ** 2 + ORD * (y[:, None] < y[None] - 1e-6)).ravel()
    return gam((p[:, None] + p[None]) / 2).reshape(-1, 3), (FLICK * (y[:, None] - y[None]) ** 2).ravel()

SEA = ((7, 1, 0), (1, 3, 6), (0, 2, 5), (0, 1, 3), (3, 5, 7), (4, 6, 7), (2, 4, 7), (5, 5, 5), (3, 1, 4), (3, 3, 3), (6, 6, 5), (1, 1, 2))
DUSK = ((7, 1, 0), (2, 1, 3), (3, 1, 3), (5, 2, 2), (6, 3, 1), (7, 6, 3), (4, 1, 1), (3, 1, 0), (2, 0, 1), (2, 4, 1), (4, 4, 4), (1, 1, 1))     # 始めの色(青い場面・夕方の場面)
def choose(frames, masks=None, obj=0, both=False, own=()):
    """動かせる 12 色を、升ごとにいちばん近い 2 色の平均との差が小さくなるように 1 段ずつ動かして決める"""
    for i, c in own:
        FIX[i] = c; FREE.remove(i)
    rng = np.random.default_rng(1)
    px = np.concatenate([f.reshape(-1, 3)[SEEN] for f in frames]) / 255.
    w = np.where((px[:, 2] - px[:, 0] < .12), 6., 1.)                # 青以外(機体・港・光)は面積が小さいので重く
    if obj: w = np.where(np.concatenate([m.ravel()[SEEN] for m in masks]), obj, 1.)
    k = rng.choice(len(px), 5000, p=w / w.sum())
    px = px[k]
    iu = np.array([i * 16 + j for i in range(1, 16) for j in range(i, 16)])
    def cost(pal):
        m, f = mix(pal); m, f = m[iu], f[iu]
        return ((m * m).sum(1) + f - 2 * px @ m.T).min(1).sum()
    pal = np.zeros((16, 3), int)
    for i, c in FIX.items(): pal[i] = c
    starts = (SEA, DUSK) if both else (SEA if px[:, 2].mean() > px[:, 0].mean() else DUSK,)
    return min((descend(pal, s, cost) for s in starts), key=cost)

def descend(pal, start, cost):
    pal = pal.copy()
    for i, c in zip(FREE, start): pal[i] = c
    best = cost(pal); step = [(a, b, c) for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1) if a or b or c]
    while True:
        old = best
        for i in FREE:
            for d in step:
                q = pal.copy(); q[i] = np.clip(q[i] + d, 0, 7)
                c = cost(q)
                if c < best - 1e-9: best, pal = c, q
        if old - best < 1e-3: break
    return pal

def solve(img, tab, prev, lam, ref=None, mask=None):
    """prev = 前の絵の色(lam だけひいきして残す)。ref = 背景だけの絵の色(もっとひいきする。前の色だけをひいきすると、物が通った跡に色むらが残った)"""
    m, fl = tab
    t = (img.reshape(-1, 3) / 255.).astype(np.float32)
    err = (((m * m).sum(1) + fl).astype(np.float32) - 2 * t @ m.T.astype(np.float32)) * SEEN[:, None]
    err = err.reshape(-1, 16, 16)
    err[:, 0, :] = err[:, :, 0] = 1e3
    at = np.arange(len(t))
    ga, gb = np.arange(2560), np.arange(41 * 64)
    la = lb = 1.5 * lam
    if mask is not None:
        la, lb = [np.where(q < .5, 1e2, np.where(q < 1.5, 1.5 * lam, 0)) for q in (np.bincount(i, mask.ravel(), n) for i, n in ((IA, 2560), (IB, 41 * 64)))]
    def add(ids, e, n): return np.stack([np.bincount(ids, e[:, c], n) for c in range(16)], 1)
    if prev is None:
        pa = pb = None
        if ORD: a = np.stack([np.bincount(IA, q, 2560) for q in err.reshape(-1, 256).T], 1).argmin(1) // 16
        else: a = add(IA, err[:, np.arange(16), np.arange(16)], 2560).argmin(1)
    else:
        pa, pb = prev; a = pa
    for _ in range(4):
        e = add(IB, err[at, a[IA]], 41 * 64)
        if pb is not None: e[gb, pb] -= lam
        if ref is not None: e[gb, ref[1]] -= lb
        b = e.argmin(1)
        e = add(IA, err[at, :, b[IB]], 2560)
        if pa is not None: e[ga, pa] -= lam
        if ref is not None: e[ga, ref[0]] -= la
        a = e.argmin(1)
    return a, b

def pack(ab):
    out = []
    for p in ab:
        p = p.reshape(-1, 64); v = (p[:, ::2] << 4 | p[:, 1::2]).astype(np.uint8)
        out.append(v[:40].reshape(5, 8, 32).transpose(0, 2, 1).ravel())
        if len(v) > 40: out.append(v[40])
    return np.concatenate(out)

def encode(a):
    old, new = a
    first = old is None
    if first: old = np.zeros(N, np.uint8)
    # 位置ごとの、いちばん長い写し
    bl = np.zeros(N + 1, int); bs = np.zeros(N + 1, int)
    def run(eq):
        idx = np.arange(len(eq)); f = np.where(eq, len(eq), idx)
        return np.minimum.accumulate(f[::-1])[::-1] - idx
    for d in range(1, N - 4):
        r = run(new[d:] == new[:-d]); q = bl[d:N]; k = r > q; q[k] = r[k]; bs[d:N][k] = (np.arange(N - d))[k]
        r = run(new[:-d] == old[d:]); q = bl[:N - d]; k = r > q; q[k] = r[k]; bs[:N - d][k] = (np.arange(N - d) + d)[k]
    sk = np.append(run(new == old), 0)
    rn = np.append(run(np.append(new[1:] == new[:-1], False)) + 1, 0)
    INF = 1 << 30
    cost = [INF] * (N + 1); cost[N] = 0; how = [None] * (N + 1)
    for p in range(N - 1, -1, -1):
        b, h = INF, None
        for n in range(1, min(64, N - p) + 1):
            c = 1 + n + cost[p + n]
            if c < b: b, h = c, ('L', n)
        s = int(sk[p])
        for n in {s, min(s, 62), s // 2}:
            if n and n <= 318 and (1 if n <= 62 else 2) + cost[p + n] <= b: b, h = (1 if n <= 62 else 2) + cost[p + n], ('S', n)
        if s > 318 and 2 + cost[p + 318] <= b: b, h = 2 + cost[p + 318], ('S', 318)
        r = min(int(rn[p]), 65)
        for n in range(2, r + 1):
            if 2 + cost[p + n] < b: b, h = 2 + cost[p + n], ('R', n)
        r = min(int(bl[p]), 67)
        for n in range(4, r + 1):
            if 3 + cost[p + n] < b: b, h = 3 + cost[p + n], ('C', n)
        cost[p], how[p] = b, h
    out = bytearray(); p = 0
    while p < N:
        k, n = how[p]
        if k == 'L': out.append(n - 1); out += new[p:p + n].tobytes()
        elif k == 'S': out += bytes([0x40 + n - 1]) if n <= 62 else bytes([0x7E, n - 63])
        elif k == 'R': out += bytes([0x80 + n - 2, int(new[p])])
        else: out += bytes([0xC0 + n - 4, int(bs[p]) & 255, int(bs[p]) >> 8])
        p += n
    out.append(0x7F)
    return bytes(out)

def decode(buf, d, i):
    """再生側と同じ手順(確かめ用)。buf を書き換え、次の位置を返す"""
    p = 0
    while True:
        c = d[i]; i += 1
        if c == 0x7F: return i, p
        if c < 0x40: n = c + 1; buf[p:p + n] = d[i:i + n]; i += n
        elif c == 0x7E: n = 63 + d[i]; i += 1
        elif c < 0x80: n = c - 0x3F
        elif c < 0xC0: n = c - 0x7E; buf[p:p + n] = bytes([d[i]]) * n; i += 1
        else:
            n = c - 0xBC; s = d[i] | d[i + 1] << 8; i += 2
            for k in range(n): buf[p + k] = buf[s + k]
        p += n

def view(ab, tab):
    """目に見えるはずの絵(2 枚の光の平均)"""
    a, b = ab
    o = tab[0][a[IA] * 16 + b[IB]].reshape(80, 128, 3).copy(); o[:, :HIDE] = 0
    return (np.clip(o, 0, 1) * 255).round().astype(np.uint8)

def flick(ab, pal):
    """広い面(16×16 ドット)の明るさが 2 枚の間でどれだけ変わるか。平均と、いちばん大きい 5% の平均(明るさに対する割合)"""
    y = lin(np.asarray(pal) / 7.) @ LUM
    a, b = [y[p[i]].reshape(10, 8, 16, 8).mean((1, 3)) for p, i in zip(ab, (IA, IB))]
    d = np.sort((abs(a - b) / (a + b + .02)).ravel())
    return d.mean(), d[-8:].mean()

def main(src, tpf, out, hdr, lam=.012, flk=None, obj=0, *fix):
    global FLICK
    cut = 'cut' in fix
    global ORD
    if 'ord' in fix: ORD = .002
    still = None
    for a in fix:
        if a in ('cut', 'ord'): continue
        if ':' in a: continue
        if a[:3] == 'bg=': still = [int(q) for q in a[3:].split(',')]; continue
        i, c = a.split('='); FIX[int(i)] = tuple(map(int, c)); FREE.remove(int(i))
    if flk: FLICK = float(flk)
    files = sorted(glob.glob(src + '/[0-9]*.png'))
    fr = [np.asarray(Image.open(f).convert('RGB')) for f in files]
    step, obj = max(1, len(fr) // 24), float(obj)
    plate = [(int(f[-8:-4]), np.asarray(Image.open(f).convert('RGB'))) for f in sorted(glob.glob(src + '/bg*.png'))]
    masks = [(abs(f.astype(int) - [p for t, p in plate if t <= k * int(tpf)][-1]).max(2) > 22) for k, f in enumerate(fr)] if obj else None
    at = [t // int(tpf) + (t % int(tpf) > 0) for t, _ in plate] if cut else [0]        # 色の表ごとの始めの絵
    which = [max(i for i, a in enumerate(at) if a <= k) for k in range(len(fr))]
    jobs = []
    for i in range(len(at)):
        ks = [k for k in range(len(fr)) if which[k] == i]; ks = ks[::max(1, len(ks) // 24) if cut else step]
        jobs.append(([fr[k] for k in ks], masks and [masks[k] for k in ks], obj, cut,
                     [(int(q.split('=')[0]), tuple(map(int, q.split('=')[1]))) for n, q in (a.split(':') for a in fix if ':' in a) if int(n) == i]))
    with mp.get_context('fork').Pool(4, maxtasksperchild=1) as p: pals = p.starmap(choose, jobs, 1)
    tabs = [mix(q) for q in pals]
    bg = [(t, solve(p, tabs[i if cut else 0], None, 0)) for i, (t, p) in enumerate(plate)]
    prev, last, sol = None, None, []
    for k, f in enumerate(fr):
        tab = tabs[which[k]]
        ref = [r for t, r in bg if t <= k * int(tpf)][-1] if bg else None
        if ref is not None and ref is not last: last, prev = ref, None if ORD else ref      # カットの最初は、前の場面の色をひいきしない(ord では背景の色の組からも始めない。大きな物の平らな面に線が残った)
        far = ORD and masks and masks[k].mean() > .45 or still is not None and which[k] not in still          # カメラが動いて、背景だけの絵とは別の所を映している: たまたま色の近い所を背景の色に戻すと、線が残る
        prev = solve(f, tab, prev, float(lam), None if far else ref, None if far else masks and masks[k]); sol.append(prev)
    pk = [pack(s) for s in sol]
    with mp.Pool() as p: enc = p.map(encode, list(zip([None] + pk[:-1], pk)), 4)
    data = b''.join(enc)
    buf = bytearray(N); i = 0
    for k in pk:
        i, n = decode(buf, data, i)
        assert n == N and bytes(buf) == k.tobytes(), '展開した絵が合わない'
    open(out, 'wb').write(data)
    with open(hdr, 'w') as h:
        h.write('/* tools/film_vid.py が生成 */\n#define VID_FRAMES %d\n#define VID_TPF %d\n' % (len(fr), int(tpf)))
        h.write('#define VID_NPAL %d\nstatic const u16 vid_palf[] = {%s};      /* この番目の絵から次の色の表 */\n' % (len(at), ','.join(map(str, at))))
        h.write('static const u8 vid_pal[] = {' + ','.join('0x%02X,%d' % (r << 4 | b, g) for q in pals for r, g, b in q) + '};\n')
    for k, s in enumerate(sol): Image.fromarray(view(s, tabs[which[k]])).save('%s/v%03d.ppm' % (src, k))
    e = np.mean([(fr[k][:, HIDE:].astype(float) - view(sol[k], tabs[which[k]])[:, HIDE:]) ** 2 for k in range(0, len(fr), 8)])
    L = [len(x) for x in enc]
    print('film_vid: %d 枚 %d B(1 枚 平均 %d・最大 %d、1 秒 %d B)、PSNR %.1f dB' % (len(fr), len(data), np.mean(L), max(L), len(data) * 60 / (len(fr) * int(tpf)), 10 * np.log10(65025 / e)))
    q = np.mean([flick(x, pals[which[k]]) for k, x in enumerate(sol)], 0)
    print('film_vid: 広い面のちらつき 平均 %.1f%%・大きい所 %.1f%%' % (q[0] * 100, q[1] * 100))
    for pal in pals: print('film_vid: 色', [tuple(map(int, c)) for c in pal])

if __name__ == '__main__':
    main(*sys.argv[1:])
