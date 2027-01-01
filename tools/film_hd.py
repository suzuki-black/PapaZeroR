#!/usr/bin/env python3
"""映像の場面を Mac の上で細かく描く(半ドットずらしの映像の元の絵。継ぎ目 1・2)。

台本(tools/stage_data.py の Film: カメラと役者のキー)はゲームの 3D とそのまま同じものを使い、絵だけを細かいモデルと
なめらかな陰影で描き直す。投影も同じ(横 64 ブロックのとき焦点距離 32 ブロック、中心は画面の真ん中)。
  film_hd.py <場面 seam1|seam2> <出力ディレクトリ> [1 枚あたりのティック数] [最初 最後]   → NNN.png(128×80)
numpy が要る(MsxVideoGame の .venv の python で動かす)。
"""
import math
import multiprocessing as mp
import os
import sys
import numpy as np
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import film_spr
import stage_data

CW, CH, SS = 128, 80, 5
W, H = CW * SS, CH * SS
F = W / 2
SUN = np.array([.45, .75, -.48]); SUN = SUN / np.linalg.norm(SUN)
rgb = lambda r, g, b: np.array([r, g, b], float) / 7

# ---------------------------------------------------------------- モデル
class Model:
    def __init__(self):
        self.v, self.n, self.t, self.m = [], [], [], []

    def grid(self, P, mat, close=False):
        """P[i][j] = 点の格子 → なめらかな面。法線は格子の向きから"""
        P = np.asarray(P, float)
        a, b = P.shape[:2]
        du = np.gradient(P, axis=0)
        dv = (np.roll(P, -1, 1) - np.roll(P, 1, 1)) if close else np.gradient(P, axis=1)
        n = np.cross(du, dv)
        n /= np.maximum(np.linalg.norm(n, axis=2, keepdims=True), 1e-9)
        o = sum(len(x) for x in self.v)
        self.v.append(P.reshape(-1, 3)); self.n.append(n.reshape(-1, 3))
        for i in range(a - 1):
            for j in range(b if close else b - 1):
                k = (j + 1) % b
                q = [o + i * b + j, o + i * b + k, o + (i + 1) * b + k, o + (i + 1) * b + j]
                self.t += [(q[0], q[1], q[2]), (q[0], q[2], q[3])]
                self.m += [mat, mat]

    def loft(self, st, mat, n=20, p=2.0):
        """st = [(z, y の中心, 半幅, 半高)…]。z の間はなめらかにつなぐ"""
        st = np.asarray(st, float)
        z = np.unique(np.concatenate([np.linspace(st[0, 0], st[-1, 0], 24), st[:, 0]]))
        cols = [np.interp(z, st[:, 0], st[:, k]) for k in (1, 2, 3)]
        a = np.arange(n) * 2 * math.pi / n
        s, c = np.sin(a), np.cos(a)
        e = 2 / p
        x = np.sign(c) * abs(c) ** e; y = np.sign(s) * abs(s) ** e
        self.grid([[(cols[1][i] * x[j], cols[0][i] + cols[2][i] * y[j], z[i]) for j in range(n)] for i in range(len(z))], mat, True)

    def wing(self, secs, mat, vert=False):
        """secs = [(x, y, 前縁 z, 後縁 z, 厚み)…]。翼の断面を付けて張る。vert = 立てた尾翼(厚みが x の向き)"""
        u = np.array([0, .03, .12, .3, .55, .8, 1])
        th = np.array([0, .5, .9, 1, .75, .35, 0])
        rows = []
        for x, y, z0, z1, t in secs:
            up = [(z0 + (z1 - z0) * a, t * b / 2) for a, b in zip(u, th)]
            lo = [(z, -h) for z, h in up[::-1][1:-1]]
            rows.append([((x + h, y, z) if vert else (x, y + h, z)) for z, h in up + lo])
        self.grid(rows, mat, True)

    def box(self, c, s, mat):
        c, s = np.array(c, float), np.array(s, float) / 2
        for ax in range(3):
            for sg in (-1, 1):
                u, v = (ax + 1) % 3, (ax + 2) % 3
                P = np.zeros((2, 2, 3))
                for i in (0, 1):
                    for j in (0, 1):
                        q = c.copy(); q[ax] += sg * s[ax]; q[u] += (2 * i - 1) * s[u]; q[v] += (2 * j - 1) * s[v]
                        P[i, j] = q
                self.grid(P, mat)

    def done(self):
        self.v = np.concatenate(self.v); self.n = np.concatenate(self.n)
        self.t = np.array(self.t); self.m = np.array(self.m)
        return self


Z = lambda d: d - 4.5

def zero():
    m = Model()
    m.loft([(Z(.42), 0, .42, .42), (Z(.5), 0, .56, .56), (Z(.8), 0, .63, .63), (Z(1.55), 0, .64, .64)], 1)       # カウリング
    m.loft([(Z(1.55), 0, .60, .61), (Z(2.7), .02, .57, .62), (Z(4.7), .06, .48, .55), (Z(7.0), .14, .27, .33), (Z(8.6), .24, .09, .15), (Z(9.0), .26, .02, .05)], 0)
    m.loft([(Z(.0), 0, .02, .02), (Z(.15), 0, .14, .14), (Z(.45), 0, .22, .22)], 2, 12)                              # スピナー
    m.loft([(Z(2.75), .52, .06, .04), (Z(3.2), .58, .3, .42), (Z(3.8), .6, .33, .5), (Z(4.7), .58, .31, .45), (Z(5.5), .5, .12, .14)], 3, 16)   # 風防
    y = lambda x: -.36 + (x - .3) * math.tan(math.radians(6))
    for s in (-1, 1):
        m.wing([(s * x, y(x), Z(a), Z(b), t) for x, a, b, t in ((.2, 1.95, 4.5, .32), (2.5, 2.32, 4.3, .26), (4.9, 2.75, 4.05, .15), (5.5, 2.92, 3.95, .1), (5.85, 3.15, 3.8, .06), (6.0, 3.4, 3.6, .02))], 4)
        m.wing([(s * x, .22, Z(a), Z(b), t) for x, a, b, t in ((.05, 7.3, 8.75, .12), (1.8, 7.7, 8.6, .08), (2.25, 7.95, 8.5, .04), (2.35, 8.1, 8.4, .02))], 0)
    m.wing([(0, h, Z(a), Z(b), t) for h, a, b, t in ((.2, 7.0, 8.95, .12), (1.0, 7.7, 8.95, .09), (1.5, 8.05, 8.8, .05), (1.62, 8.3, 8.65, .02))], 5, True)
    return m.done()

def raider():
    m = Model()
    m.loft([(-6.2, 2.5, .03, .03), (-5, 2.55, .32, .28), (-3.4, 2.65, .66, .6), (-1, 2.75, .95, .72), (1.5, 2.8, 1.05, .75), (4.4, 2.8, .95, .62)], 10, 20, 2.6)
    m.loft([(-4.0, 3.0, .05, .05), (-3.2, 3.25, .34, .36), (-2.2, 3.4, .38, .46), (-.6, 3.35, .2, .2)], 11, 14)                       # 赤い風防
    for s in (-1, 1):
        m.wing([(s * x, yy, a, b, t) for x, yy, a, b, t in ((.6, 2.6, -2.4, 3.2, .3), (2.6, 2.66, -.3, 3.1, .2), (5.0, 2.75, 2.2, 3.5, .1), (5.4, 2.76, 2.7, 3.5, .04))], 12)
        P = [(s * (.75 + .55 * k), 3.2 + 2.0 * k, 2.4 + 1.6 * k, 4.9 + .1 * k, .14 - .1 * k) for k in (0, .5, .9, 1)]
        m.wing(P, 13, True)
        m.wing([(s * .7, 2.7, 3.4, 5.0, .12), (s * 2.5, 2.7, 4.6, 5.5, .04)], 12)
        m.loft([(3.8, 2.8, .42, .42), (5.0, 2.8, .36, .36)], 14, 14)
        q = m.v[-1]; q[:, 0] += s * .47                                                                                             # 噴射口は左右に 2 つ
        m.box((s * .3, 1.9, .3), (.08, 1.0, .5), 10)
    m.loft([(-1.5, .95, .1, .1), (-1.2, .95, .45, .45), (-.6, .95, .66, .66), (1.7, .95, .66, .66), (2.1, .95, .4, .4), (2.2, .95, .05, .05)], 15, 18)   # カプセル
    return m.done()

def crane():
    m = Model()
    for x in (-1.6, 1.6):
        for z in (-1, 1):
            m.box((x, 7, z), (.35, 14, .35), 20)
    for yy in (3, 7, 11):
        m.box((0, yy, 0), (3.4, .3, 2.2), 20)
    m.box((-3.5, 14.2, 0), (15, .8, 1), 20)
    m.box((1.2, 15.2, 0), (2.4, 1.6, 1.8), 21)
    m.box((0, 17, 0), (.3, 5, .3), 20)
    for k in range(9):
        m.box((-1.1 * k, 19.2 - .52 * k, 0), (1.2, .22, .2), 20)
    m.box((-8.5, 11, 0), (.12, 6, .12), 22)
    return m.done()

def depot():
    m = Model()
    for x, w, h in ((-5, 8, 5), (4.5, 9, 4)):
        m.box((x, h / 2, 0), (w, h, 8), 23)
        m.grid([[(x - w / 2, h, z), (x, h + 1.5, z), (x + w / 2, h, z)] for z in (4.05, -4.05)], 24)
        for k in range(3):
            m.box((x - w / 3 + k * w / 3, 1.5, -4.05), (1.6, 2.6, .1), 22)
            m.box((x - w / 3 + k * w / 3, 1.5, 4.05), (1.6, 2.6, .1), 22)
    return m.done()

def shore():
    """港の陸: 岸壁・倉庫の列・油槽・後ろの低い山"""
    m = Model()
    m.box((0, .5, 14), (150, 1.6, 24), 25)
    for x, w, h in ((-34, 9, 4), (-23, 8, 6), (22, 10, 5), (35, 8, 3.5), (48, 11, 6), (-50, 12, 4)):
        m.box((x, h / 2 + 1, 10), (w, h, 8), 23)
        m.box((x, h + 1.2, 10), (w + .4, .5, 8.4), 24)
    for x in (13, 17.5, -14, -42):
        m.loft([(-1.8, 0, 1.8, 1.8), (1.8, 0, 1.8, 1.8)], 26, 12)
        q = m.v[-1]; q[:] = q[:, [0, 2, 1]] + (x, 3, 9); m.n[-1] = m.n[-1][:, [0, 2, 1]]
    xs = np.linspace(-150, 150, 61)
    hh = 7 + 5 * np.sin(xs * .05 + 1) + 3 * np.sin(xs * .13) + 1.5 * np.sin(xs * .37)
    m.grid([[(x, 0, 60) for x in xs], [(x, h, 75) for x, h in zip(xs, hh)], [(x, 0, 95) for x in xs]], 27)
    return m.done()

def mustang():
    """P-51: 角ばった翼、腹の冷却器、涙滴の風防。大きさはゲームの映像用のモデル(全幅 11.2)に合わせる"""
    m = Model()
    m.loft([(-4.3, 0, .05, .05), (-4.05, 0, .26, .26), (-3.8, 0, .4, .42)], 30, 14)                                  # 赤いスピナー
    m.loft([(-3.8, 0, .46, .5), (-3.0, .02, .58, .68), (-1.4, .05, .62, .74), (.8, .1, .58, .72), (2.6, .2, .36, .46), (4.2, .3, .12, .26), (4.5, .32, .03, .12)], 31)
    m.loft([(-.4, -.6, .1, .1), (.3, -.78, .36, .34), (1.5, -.72, .36, .34), (2.4, -.45, .1, .1)], 31, 14)             # 冷却器
    m.loft([(-1.2, .6, .08, .05), (-.7, .78, .32, .42), (.1, .82, .34, .5), (1.1, .68, .26, .34), (1.9, .55, .06, .08)], 32, 16)   # 風防
    y = lambda x: -.42 + x * .085
    for s in (-1, 1):
        m.wing([(s * x, y(x), a, b, t) for x, a, b, t in ((.2, -1.75, 1.25, .34), (2.6, -1.3, 1.05, .26), (5.2, -.8, .75, .14), (5.6, -.65, .65, .05))], 33)
        m.wing([(s * x, .35, a, b, t) for x, a, b, t in ((.05, 2.9, 4.3, .12), (2.1, 3.3, 4.2, .07), (2.25, 3.45, 4.1, .03))], 31)
    m.wing([(0, h, a, b, t) for h, a, b, t in ((.3, 2.6, 4.5, .12), (1.9, 3.45, 4.5, .07), (2.05, 3.65, 4.4, .03))], 34, True)
    return m.done()

def mesa(seed, tiers):
    """台地: 裾のなだらかな崩れ、切り立った崖、平らな上の面を段に重ねる。tiers = [(x, z, 半幅 x, 半幅 z, 下の高さ, 上の高さ)…]"""
    m = Model(); rg = np.random.default_rng(seed)
    a = np.arange(40) * 2 * math.pi / 40
    for cx_, cz_, wx, wz, y0, y1 in tiers:
        ph = rg.uniform(0, 6.3, 4)
        k = 1 + .07 * np.sin(3 * a + ph[0]) + .05 * np.sin(5 * a + ph[1]) + .05 * np.sin(9 * a + ph[2])
        e = 2 / 3.2
        X, Z_ = np.sign(np.cos(a)) * abs(np.cos(a)) ** e * k, np.sign(np.sin(a)) * abs(np.sin(a)) ** e * k
        rows = []
        h = y1 - y0
        for f, w in ((0, 1.45), (.2, 1.18), (.4, 1.02), (.97, .95), (1, .93), (1, .5), (1, .001)):
            rows.append([(cx_ + wx * w * X[j], y0 + h * f, cz_ + wz * w * Z_[j]) for j in range(40)])
        m.grid(rows[:4], 40, True); m.grid(rows[4:], 41, True)
    return m.done()

GLASS = rgb(1.2, 2.6, 3.8)
HULL, LINE = rgb(5.5, 4.9, 4.1), rgb(3.5, 3.1, 2.6)      # 零戦の地の色(灰がかったカーキ)と継ぎ目の線。タイトルの絵から測った(2027-01-01 作者の指示)
def material(mid, p, n):
    """面の番号とローカル座標 → 色と艶"""
    x, y, z = p.T
    c = np.zeros((len(x), 3)); g = .15
    def put(mask, col): c[mask] = col
    if mid in (0, 4, 5):
        c[:] = HULL; g = .12
        ax = abs(x)
        if mid == 4:
            put((abs(z - Z(3.75 - .02 * ax)) < .05) & (ax > 3.0), LINE)
            put((abs(ax - 3.0) < .05) & (z > Z(3.7)), LINE)
            put((ax - 4.3) ** 2 + (z - Z(3.35)) ** 2 < .60 ** 2, rgb(7, .5, .4))
        elif mid == 0:
            put(((z - Z(6.2)) ** 2 + (y - .12) ** 2 < .42 ** 2) & (ax > .1) & (z < Z(7)), rgb(6.6, 6.4, 6))
            put(((z - Z(6.2)) ** 2 + (y - .12) ** 2 < .34 ** 2) & (ax > .1) & (z < Z(7)), rgb(7, .5, .4))
            put((z < Z(1.75)) & (ax < .7), rgb(3.2, 2.9, 2.5))
            put((abs(z - Z(5.3)) < .05) & (ax < .6), LINE)
        else:
            put(abs(y - 1.15) < .12, rgb(7, .5, .4))
            put(abs(z - Z(8.45)) < .04, LINE)
    elif mid == 1: c[:] = rgb(.9, .9, 1.1); g = .5
    elif mid == 2: c[:] = rgb(3.7, 3.6, 4.7); g = .6
    elif mid == 3:
        c[:] = GLASS; g = 1.0
        put(np.minimum.reduce([abs(z - Z(k)) for k in (3.2, 3.75, 4.3, 4.85)]) < .045, HULL)
        put(abs(x) < .04, HULL)
    elif mid == 10: c[:] = rgb(2.7, 2.5, 3.4); g = .3; put(abs(z - .2) < .08, rgb(1.2, 1.2, 1.5))
    elif mid == 11: c[:] = rgb(6.5, .8, .5); g = 1.0
    elif mid == 12:
        c[:] = rgb(4.6, 1.5, 5.6); g = .2
        put(abs(x) > 4.75, rgb(6.5, 1, .8))
    elif mid == 13: c[:] = rgb(4.6, 1.5, 5.6); g = .2; put(y > 4.7, rgb(6.5, 1, .8))
    elif mid == 14: c[:] = rgb(1.2, 1.1, 1.2)
    elif mid == 15: c[:] = rgb(6.8, 6.8, 6.8); g = .6; put(abs(z - .5) < .28, rgb(1.5, 5.2, 6.5)); put(abs(abs(z - .5) - 1.0) < .06, rgb(3.5, 3.6, 3.8))
    elif mid == 20: c[:] = rgb(6.6, 3.2, .7)
    elif mid == 21: c[:] = rgb(5.5, 5.5, 5)
    elif mid == 22: c[:] = rgb(1.3, 1.3, 1.5)
    elif mid == 23: c[:] = rgb(5, 4.3, 3.3); put((x * 1.0 % 1.6) < .3, rgb(4.2, 3.5, 2.7))
    elif mid == 24: c[:] = rgb(3.6, 2.2, 1.7)
    elif mid == 25: c[:] = rgb(4.2, 4.1, 3.8)
    elif mid == 26: c[:] = rgb(6, 6, 5.8)
    elif mid == 27: c[:] = rgb(1.2, 3.4, 1.6)
    elif mid == 30: c[:] = rgb(7, .9, .5); g = .5
    elif mid in (31, 33, 34):
        c[:] = rgb(2.6, 6.0, 1.6); g = .1
        ax = abs(x)
        put(n[:, 1] < -.5, rgb(5.6, 5.8, 5.2))                     # 腹は灰
        if mid == 31: put((z < -3.3) & (ax < .8), rgb(7, 1, .5)); put(abs(z - 2.3) < .16, rgb(6.6, 6.6, 6.4))
        if mid == 33:
            put((ax - 4.0) ** 2 + (z - .05) ** 2 < .66 ** 2, rgb(.8, 1.2, 3.6))      # 青い丸に白い星(遠目には白い点)
            put((ax - 4.0) ** 2 + (z - .05) ** 2 < .42 ** 2, rgb(7, 7, 7))
            put((ax > 1.6) & (ax < 2.2), rgb(6.6, 6.6, 6.4))
        if mid == 34: put(y > 1.55, rgb(7, 1, .5))
    elif mid == 32: c[:] = rgb(2.4, 4.2, 5.6); g = 1.0
    elif mid == 40:
        c[:] = rgb(6.0, 2.9, 1.2)
        s = (y * .9 + .25 * np.sin(x * .8) + .2 * np.sin(z * .9)) % 4.2        # 地層の縞
        put(s < 1.3, rgb(3.6, 1.1, .8))
        g = 0
    elif mid == 41: c[:] = rgb(7, 5.2, 2.4); g = 0
    return c, g

# 人・機体・ロケットなど、いくつもの場面に出るもの(CHAR)の光: 元の色が場面で変わって見えないよう、光の当て方を全場面で共通にし、
# 場面で変えるのは明るさ(LEVEL)と、日の色のごくわずかな色味だけにする(2027-01-01 作者の指示)
CHAR = {0, 1, 2, 3, 4, 5, 10, 11, 12, 13, 14, 15, 31, 32, 33, 34}
CHAR_AMB, LEVEL = (.64, .18, .32), 1.
def char_tint():
    t = np.ones(3) * TINT; return LEVEL * (t / t.mean()) ** .3

# ---------------------------------------------------------------- 雑音(繰り返す格子)
_rng = np.random.default_rng(7)
_N = _rng.random((256, 256))
def noise(x, y):
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b, c, d = xi & 255, (xi + 1) & 255, yi & 255, (yi + 1) & 255
    return (_N[c, a] * (1 - fx) + _N[c, b] * fx) * (1 - fy) + (_N[d, a] * (1 - fx) + _N[d, b] * fx) * fy
def fbm(x, y, o=4):
    v, a = 0, .5
    for _ in range(o):
        v = v + a * noise(x, y); x, y, a = x * 2.03 + 17, y * 2.03 + 5, a / 2
    return v
sm = lambda a, b, x: np.clip((x - a) / (b - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b - a), 0, 1))

# ---------------------------------------------------------------- 1 枚
HORIZ, ZEN = rgb(4.6, 6.3, 7), rgb(1.3, 3.2, 6.6)
AMB = (.36, .28, .62)                                # 明るさ: 底上げ・空から・日から
HAZE, TINT, CLD = HORIZ * .92, 1., (rgb(4.3, 5.2, 6.6), rgb(7, 7, 7))      # 遠くのかすみの色、日の色、そばの雲の陰と明るい所
gy, gx = np.mgrid[0:H, 0:W]
RAY = np.stack([(gx + .5 - W / 2) / F, (H / 2 - gy - .5) / F, np.ones((H, W))], -1)

def background(R, cam, t, plain=False):
    """空と海。plain = 動くもの(白波)を描かない"""
    d = RAY @ R                                         # カメラ → 世界
    d = d / np.linalg.norm(d, axis=2, keepdims=True)
    el = d[..., 1]
    az = np.arctan2(d[..., 0], d[..., 2])
    row = np.repeat(el[:, W // 2:W // 2 + 1], W, 1)     # 階調は行ごとにそろえる(水平な帯。弓なりの境目は目立ち、データも増える)
    k = sm(0, .55, row)[..., None]
    sky = HORIZ * (1 - k) + ZEN * k
    cu = fbm(az * 7 + 3, el * 22 + 40, 5) - .1 * np.clip(el - .02, 0, 1) * 10      # 遠くの積雲の帯(動かない)
    a = sm(.47, .56, cu) * sm(-.005, .02, el) * sm(.27, .10, el)
    lit = sm(.46, .66, cu)
    cl = rgb(5.2, 5.9, 6.9) * (1 - lit[..., None]) + rgb(7, 7, 7) * lit[..., None]
    sky = sky * (1 - a[..., None]) + cl * a[..., None]
    # 海
    dn = np.maximum(-el, 1e-4)
    dist = cam[1] / dn
    sx, sz = cam[0] + d[..., 0] * dist, cam[2] + d[..., 2] * dist
    fp = dist * dist / cam[1] / F * SS                  # 画素の奥行きの長さ(これより細かい波は消す)
    fres = (1 - np.maximum(-row, 1e-4)) ** 6
    sea = rgb(.25, 1.75, 4.4) * (1 - fres[..., None]) + rgb(1.9, 4.2, 6.6) * fres[..., None]
    # 海の地は、画面の高さだけで決まる止まった階調にする(カメラの首振りでも前進でも変わらないので、前の絵を使い回せる。
    # 前は波の模様を全面に流していて、映像データの 77% が海だった)。流れるのは大きな白波だけ
    vis = np.clip(1.5 - fp / 6, 0, 1)
    w1 = (fbm(sx * .10, sz * .16 + 9, 2) - .37) * vis
    crest = sm(.185, .215, w1) * np.exp(-dist / 60) * (not plain)
    sea = sea * (1 - .8 * crest[..., None]) + rgb(6, 6.8, 7) * .8 * crest[..., None]
    hz = np.exp(-cam[1] / np.maximum(-row, 1e-4) / 260)[..., None]
    sea = sea * hz + (HORIZ * .85 + rgb(1, 3, 6) * .15) * (1 - hz)
    img = np.where((el < 0)[..., None], sea, sky)
    z = np.where(el < 0, dist * (d @ R[2]), 1e9)
    return img, z

SKYLINE = ((-1.25, .16, .085), (-.93, .10, .13), (-.70, .05, .075), (-.33, .035, .10), (-.22, .09, .055), (.06, .05, .05), (.34, .13, .10), (.50, .05, .135), (.80, .12, .07), (1.10, .14, .12))
MESAS = ((-14, 250, 8, 6), (12, 262, 8, 6), (-4, 290, 8, 6), (34, 205, 11, 8), (-38, 190, 12, 9), (-62, 300, 18, 12), (56, 330, 16, 12))   # x, z, 半幅
def desert(R, cam, t, plain=False):
    """夕方の荒れ地。空・日・遠くの台地の影絵・地面の階調は止まっていて、流れるのは地面の明るい岩場と台地の影だけ"""
    d = RAY @ R
    d = d / np.linalg.norm(d, axis=2, keepdims=True)
    el = d[..., 1]; az = np.arctan2(d[..., 0], d[..., 2])
    row = np.repeat(el[:, W // 2:W // 2 + 1], W, 1)
    st = [(0, rgb(7, 5.4, 2)), (.09, rgb(7, 4.2, 1.3)), (.20, rgb(6.4, 2.6, 1.7)), (.33, rgb(4.6, 1.6, 3.1)), (.48, rgb(3.6, 1.6, 4.6)), (.6, rgb(2.9, 1.5, 4.9))]
    sky = np.stack([np.interp(row, [a for a, _ in st], [c[i] for _, c in st]) for i in range(3)], -1)
    def over(img, k, c): return img * (1 - k[..., None]) + np.asarray(c) * k[..., None]
    q = np.hypot(az + .50, (el - .085) * 1.0)
    sky = over(sky, .55 * np.exp(-(q / .16) ** 2), rgb(7, 6.4, 3))
    sky = over(sky, sm(.088, .080, q), rgb(7, 7, 5))
    cu = fbm(az * 3.2 + 5, el * 34 + 11, 4)                                    # 横に流れた雲
    a = sm(.50, .57, cu) * sm(.10, .16, el) * sm(.52, .40, el)
    sky = over(sky, a * .9, rgb(6.9, 3.6, 2.6)); sky = over(sky, a * sm(.57, .66, cu) * .9, rgb(7, 5.6, 3.4))
    for (sc, off, c) in ((.62, .23, rgb(5.6, 2.9, 2.3)), (1., 0, rgb(3.6, 1.5, 2.1))):       # 遠い影絵を 2 重に
        hh = np.full_like(az, .008)
        for x, w, h in SKYLINE:
            x = x + off
            hh = np.maximum(hh, h * sc * sm(w * 1.35, w, abs(az - x)))
        sky = over(sky, sm(.003, -.003, el - hh), c)
    dn = np.maximum(-el, 1e-4); dist = cam[1] / dn
    sx, sz = cam[0] + d[..., 0] * dist, cam[2] + d[..., 2] * dist
    fp = dist * dist / cam[1] / F * SS
    rn = np.maximum(-row, 1e-4); f = (1 - rn) ** 5
    land = rgb(2.5, .9, .7) * (1 - f[..., None]) + rgb(5.2, 2.5, 1.3) * f[..., None]
    if not plain:
        vis = np.clip(1.5 - fp / 9, 0, 1)
        w1 = (fbm(sx * .075, sz * .10 + 4, 2) - .37) * vis
        land = over(land, .9 * sm(.17, .20, w1) * np.exp(-dist / 110), rgb(6.2, 3.3, 1.5))
        sh = np.zeros_like(el)
        for x, z, wx, wz in MESAS:                                             # 日は左から: 影は右へ長く
            u, v = (sx - x) / wx, (sz - z) / wz
            sh = np.maximum(sh, sm(1.25, 1.1, abs(v)) * (u > 0) * sm(2.9, 2.5, u))
        land = over(land, .7 * sh, rgb(1.5, .5, .9))
    hz = np.exp(-cam[1] / rn / 260)[..., None]
    land = land * hz + rgb(6.2, 3.6, 1.8) * (1 - hz)
    return np.where((el < 0)[..., None], land, sky), np.where(el < 0, dist * (d @ R[2]), 1e9)

def draw(img, zb, mdl, M, pos, R, cam, haze=300):
    """mdl を世界の pos に行列 M で置いて描く(z バッファ、画素ごとの陰影)"""
    wv = mdl.v @ M.T + pos - cam
    c = wv @ R.T
    if (c[:, 2] < .5).all(): return
    nw = mdl.n @ M.T
    sx, sy = W / 2 + F * c[:, 0] / np.maximum(c[:, 2], .5), H / 2 - F * c[:, 1] / np.maximum(c[:, 2], .5)
    pid = np.full((H, W), -1, int); b1 = np.zeros((H, W)); b2 = np.zeros((H, W))
    for i, (a, b, e) in enumerate(mdl.t):
        if min(c[a, 2], c[b, 2], c[e, 2]) < .5: continue
        X, Y = sx[[a, b, e]], sy[[a, b, e]]
        x0, x1 = max(0, int(X.min())), min(W, int(X.max()) + 2)
        y0, y1 = max(0, int(Y.min())), min(H, int(Y.max()) + 2)
        if x0 >= x1 or y0 >= y1: continue
        ar = (X[1] - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (Y[1] - Y[0])
        if abs(ar) < 1e-9: continue
        px, py = gx[y0:y1, x0:x1] + .5, gy[y0:y1, x0:x1] + .5
        u = ((px - X[0]) * (Y[2] - Y[0]) - (X[2] - X[0]) * (py - Y[0])) / ar
        v = ((X[1] - X[0]) * (py - Y[0]) - (px - X[0]) * (Y[1] - Y[0])) / ar
        iz = (1 - u - v) / c[a, 2] + u / c[b, 2] + v / c[e, 2]
        z = 1 / np.maximum(iz, 1e-6)
        ok = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (z < zb[y0:y1, x0:x1])
        zb[y0:y1, x0:x1][ok] = z[ok]
        pid[y0:y1, x0:x1][ok] = i
        b1[y0:y1, x0:x1][ok] = (u * z / c[b, 2])[ok]; b2[y0:y1, x0:x1][ok] = (v * z / c[e, 2])[ok]
    ys, xs = np.nonzero(pid >= 0)
    if not len(ys): return
    T = mdl.t[pid[ys, xs]]; u, v = b1[ys, xs][:, None], b2[ys, xs][:, None]
    mixv = lambda A: A[T[:, 0]] * (1 - u - v) + A[T[:, 1]] * u + A[T[:, 2]] * v
    lp, n, wp = mixv(mdl.v), mixv(nw), mixv(wv)
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    view = -wp / np.linalg.norm(wp, axis=1, keepdims=True)
    fl = np.sign((n * view).sum(1))[:, None]; fl[fl == 0] = 1
    n = n * fl                                          # 裏向きは表に返す(面の並びの向きを気にしない)
    ln = n @ M                                          # ローカルの法線(上面・下面の塗り分け)
    diff = np.clip(n @ SUN, 0, 1); sky = .5 + .5 * n[:, 1]
    h = SUN + view; h /= np.linalg.norm(h, axis=1, keepdims=True)
    spec = np.clip((n * h).sum(1), 0, 1) ** 40
    col = np.zeros((len(ys), 3)); far = np.ones(len(ys)); mm = mdl.m[pid[ys, xs]]
    for mid in np.unique(mm):
        k = mm == mid
        c0, g = material(mid, lp[k], ln[k])
        a, ti = (CHAR_AMB, char_tint()) if mid in CHAR else (AMB, TINT)
        col[k] = (c0 * (a[0] + a[1] * sky[k] + a[2] * diff[k])[:, None] + g * spec[k][:, None]) * ti
        far[k] = 3 if mid in CHAR else 1                    # かすみも弱く
    hz = np.exp(-np.linalg.norm(wp, axis=1) / haze / far)[:, None]
    img[ys, xs] = col * hz + HAZE * (1 - hz)

def disc(img, zb, R, cam, c, r, col, a, soft=.25, add=False):
    """奥行きのある丸(プロペラ・噴射の光)"""
    p = R @ (np.asarray(c, float) - cam)
    if p[2] < .5: return
    x, y, rr = W / 2 + F * p[0] / p[2], H / 2 - F * p[1] / p[2], F * r / p[2]
    x0, x1, y0, y1 = max(0, int(x - rr)), min(W, int(x + rr) + 2), max(0, int(y - rr)), min(H, int(y + rr) + 2)
    if x0 >= x1 or y0 >= y1: return
    q = np.hypot(gx[y0:y1, x0:x1] + .5 - x, gy[y0:y1, x0:x1] + .5 - y) / rr
    k = (a * sm(1, 1 - soft, q) * (zb[y0:y1, x0:x1] > p[2]))[..., None]
    s = img[y0:y1, x0:x1]
    s[:] = np.minimum(1, s + col * k) if add else s * (1 - k) + col * k

def cloud(img, zb, R, cam, c, seed, size=1.0):
    """そばを流れる雲: 丸い塊を重ね、上を白く、下を青い陰に"""
    rg = np.random.default_rng(seed)
    puffs = []
    for _ in range(26):
        x = rg.uniform(-1, 1); top = (1 - x * x)
        puffs.append((np.array([x * 5.2, rg.uniform(-.2, 1.9) * top, rg.uniform(-2, 2)]) * size + c, (rg.uniform(.7, 1.35) * (.55 + .6 * top)) * size))
    puffs.sort(key=lambda p: -(R[2] @ (p[0] - cam)))
    for p, r in puffs:
        q = R @ (p - cam)
        if q[2] < 1.5: continue
        x, y, rr = W / 2 + F * q[0] / q[2], H / 2 - F * q[1] / q[2], F * r / q[2]
        x0, x1, y0, y1 = max(0, int(x - rr)), min(W, int(x + rr) + 2), max(0, int(y - rr)), min(H, int(y + rr) + 2)
        if x0 >= x1 or y0 >= y1: continue
        dx, dy = (gx[y0:y1, x0:x1] + .5 - x) / rr, (y - gy[y0:y1, x0:x1] - .5) / rr
        d2 = dx * dx + dy * dy
        nz = np.sqrt(np.maximum(0, 1 - d2))
        lit = np.clip(.58 + .5 * dy + .15 * dx + .1 * (p[1] - c[1]) / size, 0, 1)[..., None]
        col = CLD[0] * (1 - lit) + CLD[1] * lit
        fade = sm(1.5, 6, q[2]) * math.exp(-q[2] / 220)
        k = (sm(1, .72, np.sqrt(d2)) * fade * (zb[y0:y1, x0:x1] > q[2]))[..., None]
        s = img[y0:y1, x0:x1]
        s[:] = s * (1 - k) + col * k

def beam(img, zb, R, cam, a, b, w):
    p, q = R @ (np.asarray(a, float) - cam), R @ (np.asarray(b, float) - cam)
    if min(p[2], q[2]) < 1: return
    P = np.array([W / 2 + F * p[0] / p[2], H / 2 - F * p[1] / p[2]]); Q = np.array([W / 2 + F * q[0] / q[2], H / 2 - F * q[1] / q[2]])
    D = Q - P; L = D @ D
    s = np.clip(((gx - P[0]) * D[0] + (gy - P[1]) * D[1]) / L, 0, 1)
    d = np.hypot(gx - P[0] - s * D[0], gy - P[1] - s * D[1]) / SS
    k = np.exp(-(d / (w * 2.0)) ** 2)[..., None] * .75
    img[:] = img * (1 - k) + rgb(7, .9, .6) * k
    k = sm(w * .75, w * .3, d)[..., None]
    img[:] = img * (1 - k) + rgb(7, 6, 5.6) * k

FILM = None
CUTS = (0, 225)                                       # 場面の切り替わり(ティック)
MODEL = {}
NAME = 'seam1'
def scene():
    global FILM, CUTS, SUN, AMB, HAZE, TINT, CLD, LEVEL, background
    FILM = getattr(stage_data, NAME)().film
    if NAME == 'seam1':
        MODEL.update(ZEROF=zero(), RAIDER=raider(), CRANE=crane(), DEPOT=depot(), SHORE=shore())
    else:
        CUTS = (0,)
        SUN = np.array([-.85, .42, -.22]); SUN = SUN / np.linalg.norm(SUN)
        HAZE, TINT, CLD = rgb(6.2, 3.6, 1.8), np.array([1.12, .96, .84]), (rgb(4.6, 2, 3.2), rgb(7, 5.4, 3.6))
        AMB = (.26, .18, .95); LEVEL = .9
        background = desert
        MODEL.update(RAIDER=raider(), MUSTANGF=mustang())
        for i, (x, z, wx, wz) in enumerate(MESAS):
            h = (8, 8, 8, 10, 11, 14, 13)[i]
            MODEL['MESA%d' % i] = mesa(i + 3, [(0, 0, wx, wz, 0, h), (wx * .25, 1, wx * .45, wz * .5, h, h + 2.6)])

def shrink(img):
    lin = np.clip(img, 0, 1) ** 2.2
    lin = lin.reshape(CH, SS, CW, SS, 3).mean((1, 3))
    return (lin ** (1 / 2.2) * 255).round().astype(np.uint8)

def frame(t, plain=False):
    if FILM is None: scene()
    c = film_spr.key_at(FILM.cam, t, 3)
    cam = np.array(c[1], float)
    R = np.array(film_spr.cam_matrix(c[2], c[3], c[4]))
    img, zb = background(R, cam, t, plain)
    if plain: return shrink(img)
    I = np.eye(3)
    late = []
    if NAME == 'seam2':
        for i, (x, z, _, _) in enumerate(MESAS):
            draw(img, zb, MODEL['MESA%d' % i], I, np.array([x, 0., z]), R, cam, 230)
    elif t >= 225:
        draw(img, zb, MODEL['SHORE'], I, np.array([0, 0, 300.]), R, cam, 150)
        draw(img, zb, MODEL['DEPOT'], I, np.array([-2, 1, 302.]), R, cam, 150)
        for x, z, yaw in ((-14, 300, 90), (10, 306, 270), (29, 303, 90)):
            draw(img, zb, MODEL['CRANE'], I if yaw == 90 else np.diag([-1., 1, 1]), np.array([x, .8, z]), R, cam, 150)
    for i, keys in enumerate(FILM.acts):
        k = film_spr.key_at(keys, t, 2)
        if not k[4] or k[4] == 'MESA': continue
        pos = np.array(k[1], float); roll = k[3]
        if k[4] == 'RAIDER': roll = (roll + 11 * math.sin((t - 225) * .0145)) % 256        # ゆっくり左右に傾けて翼の面を見せる
        if k[4] == 'ZEROF': roll = (roll + 2 * math.sin(t * .03)) % 256
        M = np.array(film_spr.actor_matrix(k[2], roll))
        if NAME == 'seam2' and k[4] == 'RAIDER':                          # 谷へ降りる間は機首を下げる
            p = math.radians(26) * sm(590, 625, t) * sm(720, 680, t) + math.radians(3)
            M = M @ np.array([[1, 0, 0], [0, math.cos(p), math.sin(p)], [0, -math.sin(p), math.cos(p)]])
        if k[4] in ('ZEROF', 'MUSTANGF'):
            draw(img, zb, MODEL[k[4]], M, pos, R, cam)
            hub = pos + M @ np.array([0, 0, Z(.2) if k[4] == 'ZEROF' else -3.9])
            ax = R @ (M @ np.array([0, 0, -1.])); q = R @ (hub - cam)          # 回るプロペラ: 薄い円盤を傾けて
            ang = np.linspace(0, 2 * math.pi, 40, endpoint=False)
            for rr in (1.5,):
                pts = np.array([hub + M @ np.array([rr * math.cos(a), rr * math.sin(a), 0]) for a in ang]) - cam
                pc = pts @ R.T
                X, Y = W / 2 + F * pc[:, 0] / pc[:, 2], H / 2 - F * pc[:, 1] / pc[:, 2]
                from PIL import ImageDraw
                im = Image.new('L', (W, H), 0); ImageDraw.Draw(im).polygon(list(zip(X, Y)), fill=255)
                kk = (np.asarray(im) / 255. * (.28 if k[4] == 'ZEROF' else .18) * (zb > q[2] - .2))[..., None]
                img[:] = img * (1 - kk) + rgb(6, 6, 5.5) * kk
        elif k[4] == 'RAIDER':
            draw(img, zb, MODEL['RAIDER'], M, pos + M @ np.array([0, -2.6, 0]) + (0, 2.6, 0), R, cam)
            off = pos + (0, 2.6, 0)
            for s in (-1, 1):
                p = off + M @ np.array([s * .47, .2, 5.05])
                fl = 1 + .12 * math.sin(t * 1.3 + s)
                disc(img, zb + .4, R, cam, p, .62 * fl, rgb(7, 3, .4), .95, .5)
                disc(img, zb + .4, R, cam, p, .32 * fl, rgb(7, 6.6, 4.5), 1, .5)
        elif k[4] == 'CLOUDP':
            cloud(img, zb, R, cam, pos, i, 1.25)
        elif k[4] == 'BEAM':
            t0 = max(q[0] for q in keys if q[0] <= t)
            u = (t - t0) / 40
            x = pos[0]
            beam(img, zb, R, cam, (x, 5, 303), (x + 6 * (u - .5) + x * 1.5, 75, 290), 1.0 * math.sin(math.pi * min(1, u * 1.15 + .15)) + .15)
    return shrink(img)

def job(a):
    i, t, out = a
    Image.fromarray(frame(t)).save('%s/%03d.png' % (out, i))

if __name__ == '__main__':
    NAME = sys.argv.pop(1)
    out, tpf = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 4
    scene()
    os.makedirs(out, exist_ok=True)
    ts = [(i, t, out) for i, t in enumerate(range(0, 900, tpf))]
    if len(sys.argv) > 4: ts = [a for a in ts if int(sys.argv[3]) <= a[1] <= int(sys.argv[4])]
    if len(sys.argv) == 4: ts = ts[::int(sys.argv[3])]
    for t in CUTS: Image.fromarray(frame(t, True)).save('%s/bg%04d.png' % (out, t))   # カットごとの背景だけの絵(film_vid.py が、物が通った跡を戻すのに使う)
    with mp.get_context('fork').Pool() as p: p.map(job, ts, 1)
