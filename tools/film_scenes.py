#!/usr/bin/env python3
"""継ぎ目 3〜6・エンディング・オープニングの細かい絵(tools/film_hd.py の続き。部品と 1 枚の描き方は film_hd を使う)。

台本(カメラと役者のキー)は 3D の場面と同じ。データを小さくするため、次の 2 つだけ 3D と変えている:
  ・カットごとに、空や地面の背景を止めた絵にする(FREEZE。カメラがゆっくり動くカット。物はそのまま動く)
  ・ゆっくりした首振りや前進を止めたカットがある(cam の中)
  film_scenes.py <場面> <出力ディレクトリ> [1 枚あたりのティック数] [間引き]
"""
import math
import multiprocessing as mp
import os
import sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import film_hd as H
import film_spr
import gen_data
import stage_data

rgb, sm, fbm, Model, F, W, HH = H.rgb, H.sm, H.fbm, H.Model, H.F, H.W, H.H
I = np.eye(3)
V = lambda *a: np.array(a, float)
norm = lambda v: np.asarray(v, float) / np.linalg.norm(v)

# ---------------------------------------------------------------- 材質(50 番から)
MAT = {}
def mat(c, g=.1, f=None):
    MAT[50 + len(MAT)] = (rgb(*c), g, f); return 49 + len(MAT)
_old = H.material
def material(mid, p, n):
    if mid not in MAT: return _old(mid, p, n)
    c, g, f = MAT[mid]
    o = np.repeat(c[None], len(p), 0).copy()
    if f: f(o, *p.T, n)
    return o, g
H.material = material

WHITE, RED, DARK, GREY, SKIN = mat((6.6, 6.6, 6.5), .3), mat((6.6, .8, .6), .2), mat((.9, .9, 1.1), .1), mat((3.6, 3.7, 3.9), .2), mat((6.6, 4.9, 3.6))
HAIR, GUN, VEST, ORANGE, CYAN = mat((.8, .5, .5), .3), mat((.4, .4, .5), .5), mat((2.3, 2.4, 2.7)), mat((7, 3.6, .6)), mat((1.6, 5.4, 6.6), .6)
def _rocket(o, x, y, z, n):
    a = np.arctan2(x, z)
    o[(y > 2.9)] = rgb(6.8, .8, .5)
    o[(y > 1.6) & (y < 2.1) & (np.sin(a * 2) > 0)] = rgb(1, 1, 1.2)
    o[(y > -3.4) & (y < -2.7)] = rgb(1, 1, 1.2)
    o[abs(y - .2) < .14] = rgb(6.8, .8, .5)
    o[y < -4.6] = rgb(1.6, 1.6, 1.8)
ROCK = mat((6.7, 6.7, 6.7), .3, _rocket)
def _pad(o, x, y, z, n):
    top = n[:, 1] > .5
    o[top & ((abs(x) > 8.1) | (abs(z) > 6.1)) & (((x + z) % 1.6) < .8)] = rgb(7, 5.4, .8)
    o[top & (abs(np.hypot(x - 5, z - 3) - 3) < .22)] = rgb(6.6, 1, .6)
PAD = mat((3.9, 4, 4.4), 0, _pad)
def _hull(o, x, y, z, n):
    o[(abs(z % 4) < .18)] = rgb(2.1, 2.2, 2.6)
    o[(abs(y) < .5) & ((z * 1.2 % 1.6) < .7)] = rgb(7, 6.2, 3.2)          # 窓の明かり
HULL = mat((4.3, 4.4, 4.8), .2, _hull)
def _panel(o, x, y, z, n):
    o[((abs(x) * 1.0 % 2.1) < .22) | (abs(y) < .12)] = rgb(5.6, 5.8, 6)
PANEL = mat((1.0, 2.6, 5.8), .7, _panel)
def _ark(o, x, y, z, n):
    o[(z < -8.6)] = rgb(6.8, .9, .5)
    o[abs(z + 4) < .5] = rgb(1, 1.1, 1.4)
    o[abs(z - 5) < .5] = rgb(6.8, .9, .5)
    o[(abs(z + 1) < 3) & (abs(y - .6) < .35) & ((z % 1.5) < .8)] = rgb(1.4, 4.6, 6.4)
ARK = mat((6.3, 6.4, 6.6), .3, _ark)
def _cap(o, x, y, z, n):
    r = np.hypot(x, y)
    w = (z < -.9) & (r < 1.05)
    o[w] = rgb(1.6, 5, 6.6)
    o[w & ((abs(x) < .1) | (abs(y) < .1))] = rgb(5.6, 5.8, 6)
    o[(abs(r - 1.12) < .1) & (z < -.8)] = rgb(2.6, 2.7, 3)
    o[abs(z - .5) < .2] = rgb(6.8, 3.4, .6)
CAP = mat((6.7, 6.7, 6.7), .4, _cap)
def _wall(o, x, y, z, n):
    o[(y % .9) < .12] = rgb(5, 4.8, 4.5)
    for s in (-1, 1):
        w = (abs(x - s * 2) < .7) & (abs(y - 2.3) < .8) & (z < -2.9)
        o[w] = rgb(1.7, 3.4, 4.8); o[w & ((abs(x - s * 2) < .08) | (abs(y - 2.3) < .08))] = rgb(6.8, 6.8, 6.6)
    o[(abs(x) < .65) & (y < 2.6) & (z < -2.9)] = rgb(3, 1.6, .9)
WALL = mat((6.7, 6.5, 6.1), 0, _wall)
def _roof(o, x, y, z, n): o[(y * 2.4 % 1) < .22] = rgb(3.6, .7, .6)
ROOF = mat((5.6, 1.3, .9), 0, _roof)
def _barn(o, x, y, z, n): o[((x + z) % 1.1) < .14] = rgb(3.8, .7, .5)
BARN, BARNIN = mat((5.6, 1.1, .8), 0, _barn), mat((3, 1.9, 1.1))
LEAF, TRUNK = mat((1.7, 4.6, 1.3)), mat((3, 1.9, 1.1))
def _tank(o, x, y, z, n): o[(y < .55) & (abs(x) > .75)] = rgb(1, 1, 1)
TANK = mat((3.1, 3.3, 2.7), .1, _tank)
def _ship(o, x, y, z, n):
    o[abs(np.arctan2(y - 1, x) % .785 - .39) < .05] = rgb(3.4, 3.7, 4.2)
    o[(abs(z) < 1.6) & (abs(y - 1) < .9) & (abs(abs(z) - .8) > .3)] = rgb(6.6, .9, .6)
SHIP = mat((5, 5.3, 5.8), .2, _ship)
def _house(o, x, y, z, n):
    w = (abs((x + 50) % 1.7 - .85) < .35) & (abs(y - 1.6) < .5) & (abs(n[:, 2]) > .5)
    o[w] = rgb(1.2, 1.2, 1.5)
HOUSES = [mat(c, 0, _house) for c in ((6.3, 5.6, 4.5), (5.2, 4.6, 4.2), (6.4, 6, 5.6))]
ROOFS = [mat(c) for c in ((5.4, 1.5, 1), (3, 2.3, 2.4), (5.8, 3, 1.2))]
BLACK = mat((0, 0, 0), 0)
ROCKETW = mat((6.4, 6.4, 6.4), .2)

# ---------------------------------------------------------------- 部品
def tube(m, p, q, r0, r1, mt, n=10, cap=True):
    """p → q の丸い棒(両端を丸める)"""
    p, q = V(*p), V(*q); d = norm(q - p)
    u = norm(np.cross(d, (0, 0, 1) if abs(d[2]) < .9 else (1, 0, 0))); v = np.cross(d, u)
    L = np.linalg.norm(q - p); a = np.arange(n) * 2 * math.pi / n
    st = [(-r0 * .9, .05), (-r0 * .6, .75), (0, 1)] if cap else [(0, 1)]
    rows = [(s, r0 * k) for s, k in st] + [(L + r1 * (-s / r0), r1 * k) for s, k in st[::-1]]
    m.grid([[p + d * s + (u * math.cos(t) + v * math.sin(t)) * r for t in a] for s, r in rows], mt, True)

def ball(m, c, r, mt, n=12):
    c = V(*c); r = V(*(r if hasattr(r, '__len__') else (r, r, r)))
    m.grid([[c + r * (math.sin(b) * math.cos(a), math.cos(b), math.sin(b) * math.sin(a)) for a in np.arange(n) * 2 * math.pi / n] for b in np.linspace(.02, math.pi - .02, 9)], mt, True)

def upright(m):
    """機首 -z の部品を、上(+y)向きに立てる"""
    f = lambda a: np.stack([a[:, 0], -a[:, 2], a[:, 1]], 1)
    m.v = [f(a) for a in m.v]; m.n = [f(a) for a in m.n]
    return m

def rocket():
    m = Model()
    m.loft([(-6.6, 0, .02, .02), (-6.2, 0, .25, .25), (-5, 0, .85, .85), (-3.4, 0, 1.25, 1.25), (4.2, 0, 1.3, 1.3), (4.8, 0, 1.05, 1.05), (5.4, 0, 1.2, 1.2)], ROCK, 24)
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2; c, s = math.cos(a), math.sin(a)
        for side in (-.07, .07):
            m.grid([[(c * r - s * side, s * r + c * side, z) for r, z in row] for row in (((1.2, 1.6), (1.2, 5.2)), ((2.9, 4.4), (2.9, 6.2)))], RED)
    return upright(m).done()

def pad():
    m = Model()
    m.grid([[(x, 0, z) for x in np.linspace(-9, 9, 25)] for z in np.linspace(-7, 7, 21)], PAD)       # 細かく割る(カメラのすぐ前の面は、1 枚だと丸ごと欠ける)
    for x in (-9, 9): m.grid([[(x, y, z) for y in (0, -1)] for z in np.linspace(-7, 7, 15)], PAD)
    for z in (-7, 7): m.grid([[(x, y, z) for y in (0, -1)] for x in np.linspace(-9, 9, 19)], PAD)
    m.box((0, -4, 0), (9, 6, 7), GREY)
    for x in (7.3, 8.7):
        for z in (3.3, 4.7): m.box((x, 7, z), (.25, 14, .25), RED)
    for k in range(7): m.box((8, .6 + k * 2.2, 4), (1.8, .22, 1.8), RED)
    for y in (4, 9): m.box((7, y + .6, 3.6), (2.2, .3, .6), ORANGE)
    return m.done()

def keyhole(broken=False):
    m = Model(); n = 6
    R = lambda r, z, k: (r * math.cos(k * math.pi / 3), r * math.sin(k * math.pi / 3), z)
    for k in range(n):                                     # 6 角の胴(角を立てるので面ごとに)
        m.grid([[R(5, z, k), R(5, z, k + 1)] for z in (-10, -3, 3, 10)], HULL)
        m.grid([[R(5, -10, k), R(5, -10, k + 1)], [R(2.2, -10.6, k), R(2.2, -10.6, k + 1)]], WHITE)
        m.grid([[R(2.2, -10.6, k), R(2.2, -10.6, k + 1)], [R(2, -8, k), R(2, -8, k + 1)]], GUN)
        m.grid([[R(5, 10, k), R(5, 10, k + 1)], [(0, 0, 11), (0, 0, 11)]], GREY)
        m.grid([[R(5.5, z, k), R(5.5, z, k + 1)] for z in (-7.6, -6.6)], RED if broken else WHITE)
    for s in (-1, 1):
        L = 12 if broken and s > 0 else 22
        m.box((s * 7, 0, 0), (4, .5, .5), GREY)
        m.grid([[(s * 8, -2.3, 0), (s * 8, 2.3, 0)], [(s * L, -3, 0), (s * L, 3, 0)]], PANEL)
    tube(m, (0, 5, 4), (0, 9, 4), .15, .1, GREY); ball(m, (0, 9, 4), .5, RED)
    return m.done()

def ark():
    m = Model()
    m.loft([(-13.4, 0, .05, .05), (-12.6, 0, .9, .9), (-10.6, 0, 2.2, 2.2), (-8.4, 0, 3.2, 3.2), (-6, 0, 3.5, 3.5), (8, 0, 3.5, 3.5), (9, 0, 2.9, 2.9)], ARK, 28)
    m.loft([(9, 0, 2.9, 2.9), (9.3, 0, 2.2, 2.2), (9.1, 0, .05, .05)], GUN, 20)
    for k in range(4):
        a = k * math.pi / 2; c, s = math.cos(a), math.sin(a)
        for d in (-.15, .15):
            m.grid([[(c * r - s * d, s * r + c * d, z) for r, z in row] for row in (((3.3, 3.6), (3.3, 9.6)), ((8, 9), (8, 11)))], RED)
    return m.done()

def capsule():
    m = Model()
    m.loft([(-1.7, 0, .9, .9), (-1.5, 0, 1.2, 1.2), (-.9, 0, 1.55, 1.55), (.6, 0, 1.65, 1.65), (1.4, 0, 1.3, 1.3), (1.75, 0, .6, .6), (1.8, 0, .02, .02)], CAP, 24)
    m.loft([(-1.7, 0, .9, .9), (-1.72, 0, .02, .02)], CAP, 24)
    return m.done()

def hangar():
    m = Model(); w, h, d = 7.5, 5.5, 7.
    m.box((0, h / 2, -d), (2 * w, h, .2), BARN); m.box((0, .02, 0), (2 * w, .05, 2 * d), GREY)
    for s in (-1, 1):
        m.box((s * w, h / 2, 0), (.25, h, 2 * d), BARN)
        m.grid([[(s * (w + .5), h - .3, z), (0, h + 2.6, z)] for z in (-d - .4, d + .4)], ROOF)
        for z in (-d, d): m.grid([[(s * w, h, z), (0, h + 2.5, z)], [(0, h, z), (0, h, z)]], BARN)
        m.box((s * (w - 2.2), h / 2, d + .3), (3.4, h, .15), WHITE)
    m.box((0, h / 2, -d + .3), (2 * w - .4, h, .1), BARNIN)
    return m.done()

def farmhouse():
    m = Model()
    m.box((0, 2, 0), (8, 4, 6), WALL)
    for s in (-1, 1):
        m.grid([[(s * 4.5, 3.8, z), (0, 6.3, z)] for z in (-3.5, 3.5)], ROOF)
    for z in (-3, 3): m.grid([[(-4, 4, z), (0, 6.1, z)], [(4, 4, z), (0, 6.1, z)]], WALL)
    m.box((2.4, 6.2, 1), (.8, 2, .8), BARN)
    m.box((0, 2.9, -3.7), (3, .15, 1.6), ROOF)
    for s in (-1, 1): m.box((s * 1.35, 1.4, -4.3), (.15, 2.9, .15), WHITE)
    return m.done()

def tree():
    m = Model(); rg = np.random.default_rng(5)
    tube(m, (0, 0, 0), (0, 3.2, 0), .3, .2, TRUNK)
    for _ in range(9):
        a = rg.uniform(0, 6.3); r = rg.uniform(0, 1.5)
        ball(m, (r * math.cos(a), rg.uniform(3.4, 5.6), r * math.sin(a)), rg.uniform(1, 1.5), LEAF, 10)
    return m.done()

def tank():
    m = Model()
    m.box((0, .55, 0), (1.9, .7, 3.2), TANK); m.box((0, 1.0, .1), (1.5, .3, 2.6), TANK)
    m.loft([(-.8, 1.4, .3, .25), (-.5, 1.4, .65, .32), (.6, 1.4, .65, .3), (.9, 1.4, .4, .2)], TANK, 12, 3)
    tube(m, (0, 1.42, -.7), (0, 1.5, -2.6), .1, .09, GUN)
    m.v = [v * 1.5 for v in m.v]
    return m.done()

def ship():
    m = Model()
    m.loft([(-5.6, 1, .05, .05), (-5, 1, .9, .9), (-3, 1, 1.9, 1.9), (-.5, 1, 2.2, 2.2), (2.5, 1, 1.8, 1.8), (5, 1, .7, .7), (5.7, 1, .1, .1)], SHIP, 24)
    m.box((0, -1.4, -.6), (1, .7, 2.8), GREY)
    for a in range(4):
        c, s = math.cos(a * math.pi / 2), math.sin(a * math.pi / 2)
        m.grid([[(c * .6, 1 + s * .6, 3.4), (c * .4, 1 + s * .4, 5.6)], [(c * 2.3, 1 + s * 2.3, 4.6), (c * 2.3, 1 + s * 2.3, 5.9)]], RED)
    return m.done()

def houses():
    """制圧された町: 道の両側の家並み(z 90〜190)"""
    m = Model(); rg = np.random.default_rng(11)
    for s in (-1, 1):
        z = 96
        while z < 200:
            w, d, h = rg.uniform(4.5, 7), rg.uniform(4, 6), rg.uniform(2.8, 4.6)
            x = s * (rg.uniform(6.5, 8.5) + w / 2); k = rg.integers(0, 3)
            m.box((x, h / 2, z), (w, h, d), HOUSES[k])
            for e in (-1, 1): m.grid([[(xx, h - .1, z + e * (d / 2 + .3)), (xx, h + 1.8, z)] for xx in (x - w / 2 - .3, x + w / 2 + .3)], ROOFS[(k + rg.integers(0, 2)) % 3])
            for xx in (x - w / 2, x + w / 2): m.grid([[(xx, h, z - d / 2), (xx, h + 1.7, z)], [(xx, h, z + d / 2), (xx, h + 1.7, z)]], HOUSES[k])
            z += d + rg.uniform(2, 5)
    return m.done()

def man(ph, walk, carry=False, gun=False):
    """黒ずくめの男。ph = 足の位相"""
    m = Model(); s = math.sin(ph) * (.55 if walk else 0); up = .05 * abs(math.cos(ph)) if walk else 0
    for e, k in ((-1, s), (1, -s)):
        hip = V(e * .13, .95 + up, 0); kn = hip + (e * .02, -.45, -.45 * math.sin(k)); ft = kn + (0, -.46, .46 * max(0, math.sin(k + .5)) * (1 if walk else 0))
        tube(m, hip, kn, .13, .1, DARK); tube(m, kn, ft, .1, .08, DARK); ball(m, ft + (0, 0, -.06), (.1, .07, .18), GUN)
    tube(m, (0, .98 + up, 0), (0, 1.42 + up, 0), .2, .25, VEST)
    ball(m, (0, 1.76 + up, 0), (.15, .17, .16), DARK); ball(m, (0, 1.79 + up, -.1), (.1, .045, .08), SKIN)
    if gun:
        for e in (-1, 1): tube(m, (e * .28, 1.45, 0), (e * .1, 1.3, -.42), .085, .07, DARK)
        tube(m, (.02, 1.32, -.1), (.02, 1.36, -1.05), .05, .035, GUN)
    elif carry:
        tube(m, (.28, 1.45 + up, 0), (.34, 1.85 + up, -.2), .085, .07, DARK); tube(m, (-.28, 1.45 + up, 0), (-.34, 1.1, -s * .3), .085, .07, DARK)
    else:
        for e in (-1, 1): tube(m, (e * .28, 1.45 + up, 0), (e * .32, .98, e * s * .5), .085, .07, DARK)
    return m.done()

def girl(ph, pose):
    """ヒナ: 赤いワンピース、黒い髪、白い飾り。pose = 'wave'・'carry'(横たえて担がれ、手足をばたつかせる)・'swim'"""
    m = Model(); w = math.sin(ph)
    for e in (-1, 1):
        k = (.25 * w * e) if pose != 'wave' else 0
        tube(m, (e * .08, .45, 0), (e * .09, .05, -k), .06, .05, SKIN); ball(m, (e * .09, .03, -k - .03), (.06, .05, .1), RED)
    m.loft([(-.92, 0, .1, .09), (-.8, 0, .14, .12), (-.62, 0, .14, .12), (-.36, 0, .3, .28), (-.34, 0, .02, .02)], RED, 16)
    a = m.v[-1]; a[:] = np.stack([a[:, 0], -a[:, 2], a[:, 1]], 1); b = m.n[-1]; b[:] = np.stack([b[:, 0], -b[:, 2], b[:, 1]], 1)
    for e in (-1, 1):
        if pose == 'wave': tip = (e * .36, 1.12 + .1 * w * e, -.05)
        else: tip = (e * .3, 1.2 + .12 * w * e, -.1)
        tube(m, (e * .14, .86, 0), tip, .05, .045, SKIN)
    ball(m, (0, 1.08, 0), (.15, .16, .15), SKIN); ball(m, (0, 1.13, .04), (.175, .17, .16), HAIR); ball(m, (0, .98, .1), (.15, .2, .08), HAIR)
    ball(m, (.13, 1.25, 0), (.07, .05, .05), WHITE)
    return m.done()

def gear():
    """止まっている零戦の脚"""
    m = Model()
    for s in (-1, 1):
        tube(m, (s * 1.6, -.3, -1.6), (s * 1.6, -1.5, -1.9), .1, .08, GREY); ball(m, (s * 1.6, -1.55, -1.9), (.14, .36, .36), GUN)
    tube(m, (0, 0, 3.6), (0, -.5, 3.9), .07, .05, GREY)
    return m.done()

def rockets2():
    m = Model()
    for s in (-1, 1):
        m.loft([(-1.8, -.75, .03, .03), (-1.3, -.75, .26, .26), (1.3, -.75, .26, .26), (1.5, -.75, .05, .05)], ROCKETW, 12)
        q = m.v[-1]; q[:, 0] += s * 2.9
    return m.done()

_C = {}
def get(name, *a):
    k = (name,) + a
    if k not in _C: _C[k] = globals()[name](*a) if name in globals() else getattr(H, name)(*a)
    return _C[k]

# ---------------------------------------------------------------- 背景の道具
class BG:
    def __init__(s, R, cam):
        d = H.RAY @ R; s.d = d = d / np.linalg.norm(d, axis=2, keepdims=True); s.R = R
        s.el = d[..., 1]; s.az = np.arctan2(d[..., 0], d[..., 2]); s.row = np.repeat(s.el[:, W // 2:W // 2 + 1], W, 1)
        s.cam = cam; s.dist = cam[1] / np.maximum(-s.el, 1e-4)
        s.x, s.z = cam[0] + d[..., 0] * s.dist, cam[2] + d[..., 2] * s.dist
    def grad(s, st, v=None): return np.stack([np.interp(s.row if v is None else v, [a for a, _ in st], [rgb(*c)[i] for _, c in st]) for i in range(3)], -1)
    def zb(s): return np.where(s.el < 0, s.dist * (s.d @ s.R[2]), 1e9)
def over(img, k, c): return img * (1 - k[..., None]) + np.asarray(c) * k[..., None]

def stars(img, R, n, seed, lo=-1., mask=None, cols=((7, 7, 7), (4.6, 4.8, 5.6), (3.4, 3.4, 4.2))):
    """星: 1 つを半ドットの格子の 1〜2 点に(明るい星だけ 2 × 2)。細かすぎる点は色の数に負けて消える"""
    rg = np.random.default_rng(seed); S = H.SS
    for k in range(n):
        a, y = rg.uniform(-math.pi, math.pi), rg.uniform(lo, .85)
        p = R @ V(math.sin(a) * math.sqrt(1 - y * y), y, math.cos(a) * math.sqrt(1 - y * y))
        c = rgb(*cols[0 if k % 5 == 0 else 1 + k % 2])
        if p[2] < .1: continue
        x, yy = int((W / 2 + F * p[0] / p[2]) // S), int((HH / 2 - F * p[1] / p[2]) // S)
        if not (0 <= x < H.CW and 0 <= yy < H.CH): continue
        b = 2 if k % 5 == 0 else 1
        q = img[yy * S:(yy + b) * S, x * S:(x + b) * S]
        if mask is None or mask[yy * S, x * S]: q[:] = np.maximum(q, c)

ENV = {PAD, LEAF, TRUNK, WALL, ROOF, BARN, BARNIN, BLACK, *HOUSES, *ROOFS}               # 景色。残りは全場面で共通の色に見せるもの
H.CHAR |= set(MAT) - ENV

def light(sun, amb, tint, haze, cld=None, level=1.):
    H.LEVEL = level; H.SUN = norm(sun); H.AMB = amb; H.TINT = np.array(tint, float); H.HAZE = rgb(*haze)
    if cld: H.CLD = (rgb(*cld[0]), rgb(*cld[1]))

def flame(img, zb, R, cam, p, d, L, r, t, hot=(7, 6.8, 5), cool=(7, 3, .5)):
    """噴射の炎: p から d の向きへ長さ L"""
    for k in range(9, -1, -1):
        f = k / 9; fl = 1 + .1 * math.sin(t * 1.1 + k * 2)
        H.disc(img, zb, R, cam, V(*p) + V(*d) * L * f * fl, r * (1 - .5 * f) * fl, rgb(*hot) * (1 - f) + rgb(*cool) * f, .95, .35)

def smoke(img, zb, R, cam, p, r, c0, c1, seed, n=7):
    """まるい煙の塊"""
    o = H.CLD; H.CLD = (rgb(*c0), rgb(*c1)); H.cloud(img, zb, R, cam, V(*p), seed, r / 3.2); H.CLD = o

def put(img, zb, R, cam, mdl, pos, yaw=0, roll=0, pitch=0, haze=400):
    M = np.array(film_spr.actor_matrix(yaw, roll))
    if pitch:
        p = math.radians(pitch); M = M @ np.array([[1, 0, 0], [0, math.cos(p), math.sin(p)], [0, -math.sin(p), math.cos(p)]])
    H.draw(img, zb, mdl, M, V(*pos), R, cam, haze); return M

def raider_at(img, zb, R, cam, pos, yaw, roll, t, pitch=0, jet=True, haze=300):
    M = np.array(film_spr.actor_matrix(yaw, roll)); off = V(*pos) + (0, 2.6, 0)
    put(img, zb, R, cam, get('raider'), off + M @ V(0, -2.6, 0), yaw, roll, pitch, haze)
    if jet:
        for s in (-1, 1):
            fl = 1 + .12 * math.sin(t * 1.3 + s)
            p = off + M @ V(s * .47, .2, 5.05)
            H.disc(img, zb + .4, R, cam, p, .62 * fl, rgb(7, 3, .4), .95, .5); H.disc(img, zb + .4, R, cam, p, .32 * fl, rgb(7, 6.6, 4.5), 1, .5)

def prop(img, zb, R, cam, pos, M, z, r=1.5, a=.22):
    hub = V(*pos) + M @ V(0, 0, z); q = R @ (hub - cam)
    pc = np.array([hub + M @ V(r * math.cos(t), r * math.sin(t), 0) for t in np.linspace(0, 2 * math.pi, 40, endpoint=False)]) - cam
    pc = pc @ R.T
    if pc[:, 2].min() < .5: return
    im = Image.new('L', (W, HH), 0); ImageDraw.Draw(im).polygon(list(zip(W / 2 + F * pc[:, 0] / pc[:, 2], HH / 2 - F * pc[:, 1] / pc[:, 2])), fill=255)
    k = np.asarray(im) / 255. * a * (zb > q[2] - .2); img[:] = over(img, k, rgb(6, 6, 5.5))

def heading(keys, t, yaw):
    """歩いている人の向き: 進む向き(台本の向きはスプライト用で、絵の向きと合わない所がある)"""
    a, b = V(*film_spr.key_at(keys, t, 2)[1]), V(*film_spr.key_at(keys, t + 4, 2)[1]); d = b - a
    return yaw if np.hypot(d[0], d[2]) < 1e-3 else (math.degrees(math.atan2(d[0], d[2])) + 180) * 256 / 360

def carried(img, zb, R, cam, p, yaw, t):
    """肩に担がれたヒナ(頭が後ろ)"""
    up = np.array(film_spr.actor_matrix(yaw, 0)); M = up @ np.array([[1, 0, 0], [0, 0, 1.], [0, -1, 0]])
    H.draw(img, zb, get('girl', round(t // 8 * 1.7 % 6.283, 2), 'carry'), M, p + up @ V(.1, 1.72, 0) - M @ V(0, .6, 0), R, cam, 400)

def zero_at(img, zb, R, cam, pos, yaw, roll, spin=True, pitch=0):
    M = put(img, zb, R, cam, get('zero'), pos, yaw, roll, pitch)
    if spin: prop(img, zb, R, cam, pos, M, H.Z(.2))

# ---------------------------------------------------------------- 場面
class Scene:
    """CUTS = カットの始まり(ティック)、FREEZE = 背景を始めの向きで止めるカット。cam(t) を替えると台本のカメラを直せる"""
    CUTS, FREEZE, PALS = (0,), (), ()                       # PALS = カットの途中で色の表だけ替える所
    STILL, only = {}, None                                 # STILL = カットの間じゅう動かない役者。背景だけの絵に含める(動く物として扱うと、背景と色の近い所に線が残る)
    def __init__(s, name): s.film = getattr(stage_data, name)().film; s.end = max(k[0] for k in s.film.cam); s._bg = {}
    def cut(s, t): return max(c for c in s.CUTS if c <= t)
    def cam(s, t): return film_spr.key_at(s.film.cam, t, 3)
    def view(s, t):
        c = s.cam(t); return V(*c[1]), np.array(film_spr.cam_matrix(c[2], c[3], c[4]))
    def acts(s, t):
        for i, k in enumerate(s.film.acts):
            a = film_spr.key_at(k, t, 2)
            if a[4] and (s.only is None or a[4] in s.only): yield i, a[4], V(*a[1]), a[2], a[3], a[5]
    def frame(s, t, plain=False):
        c = s.cut(t); s.light(c); cam, R = s.view(t)
        if c in s.FREEZE:
            if c not in s._bg: s._bg[c] = s.back(c, *s.view(c), c)
            img, zb = (a.copy() for a in s._bg[c]); zb = np.full_like(zb, 1e9) if s.FAR else zb
        else: img, zb = s.back(c, cam, R, t, plain)
        if plain: s.only = s.STILL.get(c)
        s.plain = plain
        if not plain or c in s.STILL: s.draw(img, zb, R, cam, t, c)
        s.only = None
        return H.shrink(img)
    FAR = True                                             # 止めた背景は、いちばん奥にあるものとして扱う

def cloudsea(b, t, near, far, top, horizon, scale=.05, plain=False, h=3.):
    """雲海: 止まった階調の上を、月や朝日に照らされた雲の頭が流れる"""
    rn = np.maximum(-b.row, 1e-4); f = (1 - rn) ** 6
    img = rgb(*near) * (1 - f[..., None]) + rgb(*far) * f[..., None]
    fp = b.dist ** 2 / b.cam[1] / F * H.SS
    if not plain:
        w = (fbm(b.x * scale, b.z * scale * 1.3 + 3, 2) - .37) * np.clip(1.5 - fp / 14, 0, 1)
        img = over(img, .85 * sm(.10, .15, w) * np.exp(-b.dist / 160), rgb(*top))
    hz = np.exp(-b.cam[1] / rn / 300)[..., None]
    return img * hz + rgb(*horizon) * (1 - hz)

def bank(b, seed, lo, hi, freq=5.):
    """水平線の上にもくもくと立つ雲の峰(止まっている)。戻り値 = 濃さと明るさ"""
    h = lo + (hi - lo) * fbm(b.az * freq + seed, np.full_like(b.az, seed * 3.1), 4)
    e = b.el - h
    return sm(.006, -.006, e), np.clip(1 + e / .09, 0, 1)

class Seam3(Scene):
    CUTS = (0, 450)
    def light(s, c): light((-.6, .6, .5) if c == 0 else (.5, .7, -.3), (.5, .4, .8), (1.25, 1.45, 1.9) if c == 0 else (.95, .9, 1.35), (1.1, 1.4, 3.2), ((1.3, 1.6, 3.4), (4.2, 4.8, 6.4)), .85)
    def back(s, c, cam, R, t, plain=False):
        b = BG(R, cam)
        sky = b.grad([(0, (1.5, 2.1, 4.6)), (.12, (.9, 1.3, 3.6)), (.35, (.4, .6, 2.3)), (.7, (.1, .2, 1.3))])
        stars(sky, R, 260, 4, .06)
        q = np.hypot((b.az + .62) * np.cos(b.el), b.el - .40)              # 月
        sky = over(sky, .5 * np.exp(-(q / .17) ** 2), rgb(2.6, 3.4, 5.6)); sky = over(sky, sm(.083, .075, q), rgb(6.8, 6.8, 6.2))
        sky = over(sky, sm(.083, .075, q) * sm(.045, .03, np.hypot((b.az + .65) * np.cos(b.el), b.el - .42)) * .5, rgb(5, 5, 4.8))
        a, l = bank(b, 2, -.02, .13, 3.5); sky = sky * (1 - a[..., None]) + (rgb(1.0, 1.3, 3.2) * (1 - l[..., None]) + rgb(3.2, 3.8, 5.8) * l[..., None]) * a[..., None]
        sea = cloudsea(b, t, (.5, .7, 2), (1.5, 2, 4.4), (3.6, 4.2, 6), (1.6, 2.2, 4.8), plain=plain)
        return np.where((b.el < 0)[..., None], sea, sky), b.zb()
    def draw(s, img, zb, R, cam, t, c):
        for i, m, p, y, r, fl in s.acts(t):
            if m == 'RAIDERN': raider_at(img, zb, R, cam, p, y, r + 11 * math.sin(t * .0145), t)
            elif m == 'CLOUDP': H.cloud(img, zb, R, cam, p, i, 1.3)
            elif m == 'RMUSTANGF':
                M = put(img, zb, R, cam, get('mustang'), p, y, r); put(img, zb, R, cam, get('rockets2'), p, y, r)
                prop(img, zb, R, cam, p, M, -3.9, 1.5, .18)

class Seam4(Scene):
    CUTS, FREEZE = (0, 340, 600), (0,)
    STILL = {0: ('PAD', 'ROCKETL', 'RAIDER')}
    def light(s, c): light((-.35, .5, -.5) if c == 0 else (.7, .4, -.45), (.42, .3, .75), (1.12, 1., 1.02), (4.6, 2.6, 4.2), ((3.2, 2.2, 4.4), (6.9, 5.2, 5)), .95)
    def cam(s, t):
        if t < 340: return (t, (-1.5, 21.8, 4.2), 5, 254, 0, 0)            # 発射台のカットは止めたカメラ
        return film_spr.key_at(s.film.cam, t, 3)
    def back(s, c, cam, R, t, plain=False):
        b = BG(R, cam)
        sky = b.grad([(0, (7, 4.4, 2.8)), (.07, (6.4, 3, 3.6)), (.18, (4.2, 2, 4.8)), (.36, (2, 1.3, 4.2)), (.62, (.7, .7, 2.9)), (.95, (.1, .2, 1.4))])
        stars(sky, R, 200, 9, .42)
        a, l = bank(b, 5, -.03, .14, 3.); sky = sky * (1 - a[..., None]) + (rgb(3, 1.9, 4) * (1 - l[..., None]) + rgb(6.9, 4.6, 4.2) * l[..., None]) * a[..., None]
        sea = cloudsea(b, t, (2, 1.3, 3.5), (4.6, 2.6, 4.2), (6.6, 4.5, 4.6), (6.2, 3.5, 3.8), .035, plain)
        return np.where((b.el < 0)[..., None], sea, sky), b.zb()
    def draw(s, img, zb, R, cam, t, c):
        fire = t >= 420
        for i, m, p, y, r, fl in s.acts(t):
            if m == 'PAD': put(img, zb, R, cam, get('pad'), p, haze=4000)
            elif m == 'ROCKETL':
                if fire: flame(img, zb, R, cam, p + (0, -5.6, 0), (0, -1, 0), 4.5 + 2 * min(1, (t - 420) / 60), 1.15, t)
                put(img, zb, R, cam, get('rocket'), p, 20)
            elif m == 'RAIDER': raider_at(img, zb, R, cam, p, y, r, t, jet=False)
            elif m == 'TERROR':
                walk = bool(fl & 2); ph = t // 4 * .9 if walk else 0
                if walk: y = heading(s.film.acts[i], t, y)
                else: p, y = V(.3, 20, 9.2), 150            # 見張り: 空を背にして形が見える所(台本の位置だとカメラのすぐ前で、戦闘機に重なる)
                put(img, zb, R, cam, get('man', round(ph % 6.283, 2), walk, walk, not walk), p, y)
                if walk: carried(img, zb, R, cam, p, y, t)
        # 煙: 通った跡に残る塊(点火の前は無し)
        if fire:
            f = s.film; rk = f.acts[0]
            for k in range(14):
                te = 424 + k * 22
                if te > t or (c == 600 and te < 500): continue
                q = V(*film_spr.key_at(rk, te, 2)[1]); g = min(1, (t - te) / 70)
                smoke(img, zb, R, cam, q + ((k % 3 - 1) * .9, -9.5, (k % 2 - .5) * 1.2), 1.5 + 2.1 * g, (4.2, 3.2, 4.8), (7, 6, 5.6), 20 + k)

def earth(b, drop, img):
    """宇宙から見た地球の縁: 向きだけで決まる(止まった絵)。drop = 縁の高さ(正面の仰角)"""
    e = b.el - (drop - .10 * b.az ** 2)
    u = np.maximum(-e, 0)
    c = over(np.ones_like(img) * rgb(.5, 1.9, 5.6), sm(.0, .5, u), rgb(.1, .7, 3.4))
    n = fbm(b.az * 5 + 9, 3 / (u + .12), 4); c = over(c, sm(.5, .6, n) * .9, rgb(6.2, 6.5, 6.9))
    n = fbm(b.az * 3 + 40, 2 / (u + .15) + 7, 3); c = over(c, sm(.57, .62, n) * .6, rgb(1.6, 3.6, 2))
    img = over(img, np.exp(-np.maximum(e, 0) / .035) * .9, rgb(1.6, 4.2, 7)); img = over(img, sm(.004, -.004, e), c)
    return over(img, np.exp(-(e / .009) ** 2) * .9, rgb(5.6, 6.8, 7))

class Seam5(Scene):
    CUTS, FREEZE = (0, 300), (0, 300)
    def light(s, c): light((-.5, .55, -.55), (.3, .18, .95), (1.05, 1.05, 1.1), (0, 0, 0))
    def back(s, c, cam, R, t, plain=False):
        b = BG(R, cam); img = b.grad([(-1, (.1, .1, .6)), (1, (0, 0, .3))])
        stars(img, R, 420, 21); img = earth(b, -.10 if c == 0 else -.06, img)
        return img, b.zb()
    def draw(s, img, zb, R, cam, t, c):
        for i, m, p, y, r, fl in s.acts(t):
            if m == 'B_KEYHOLE': put(img, zb, R, cam, get('keyhole'), p, y, r, haze=4000)
            else:
                flame(img, zb, R, cam, p + (0, -5.6, 0), (0, -1, 0), 5, 1.1, t, cool=(2, 3, 7))
                put(img, zb, R, cam, get('rocket'), p, 20, haze=4000)

def nebula(b, img):
    n = fbm(b.az * 1.6 + 3, b.el * 2.6 + 8, 4); k = sm(.44, .72, n)
    img = over(img, k * .8, rgb(2.2, .6, 3.2)); m = fbm(b.az * 2.4 + 30, b.el * 3 + 2, 4)
    return over(img, sm(.5, .75, m) * k * .8, rgb(4.4, 1.2, 3.4))

class Seam6(Scene):
    CUTS, FREEZE = (0, 420), (0, 420)
    def light(s, c): light((.5, .6, -.6), (.3, .18, .95), (1.05, 1.05, 1.1), (0, 0, 0))
    def back(s, c, cam, R, t, plain=False):
        b = BG(R, cam); img = nebula(b, b.grad([(-1, (.1, 0, .5)), (1, (.1, .1, .6))]))
        stars(img, R, 520, 33 + (c > 0)); return img, b.zb()
    def draw(s, img, zb, R, cam, t, c):
        for i, m, p, y, r, fl in s.acts(t):
            if m == 'B_KEYHOLE':
                M = put(img, zb, R, cam, get('keyhole', True), p, y, 20, haze=4000)
                for k, (x, yy, z) in enumerate(((3, 3.8, -3), (-4.2, 2.4, 5), (11.5, 0, 0))):      # 壊れた所の火
                    f = .8 + .3 * math.sin(t // 8 * 1.9 + k * 2)
                    H.disc(img, zb + 3, R, cam, p + M @ V(x, yy, z), 1.7 * f, rgb(7, 3, .5), .9, .7); H.disc(img, zb + 3, R, cam, p + M @ V(x, yy, z), .8 * f, rgb(7, 6.6, 4), 1, .6)
            else:
                M = np.array(film_spr.actor_matrix(y, r))
                flame(img, zb, R, cam, p + M @ V(0, 0, 9.4), M @ V(0, 0, 1), 6, 2.3, t, cool=(2, 3, 7))
                put(img, zb, R, cam, get('ark'), p, y, r, haze=4000)

class Ending(Scene):
    CUTS, FREEZE = (0, 300, 740), (0, 300, 740)
    def light(s, c):
        if c < 740: light((.4, .6, -.6), (.34, .2, .9), (1.05, 1.05, 1.1), (0, 0, 0))
        else: light((0, .3, 1), (.3, .2, .3), (.9, .5, .6), (3, .8, 1.4))
    def cam(s, t):
        if 300 <= t < 740: return (t, (1.6, 43.2, 66.6), 0, 246, 0, 0)     # ヒナがカプセルから操縦席へ泳ぐのを横から(台本の向きだとカプセルの陰になる)
        return film_spr.key_at(s.film.cam, t, 3)
    def back(s, c, cam, R, t, plain=False):
        b = BG(R, cam)
        if c < 740:
            img = nebula(b, b.grad([(-1, (.1, 0, .5)), (1, (.1, .1, .6))])); stars(img, R, 520, 51 + c)
            if c == 0: img = earth(b, -.32, img)
            return img, b.zb()
        sky = b.grad([(0, (7, 5, 1.8)), (.08, (7, 3.8, 1.2)), (.22, (6.4, 2.2, 1.6)), (.40, (4.4, 1.4, 2.8)), (.6, (2.6, 1, 3.4))])
        q = np.hypot((b.az + .05) * np.cos(b.el), b.el - .24)
        sky = over(sky, .7 * np.exp(-(q / .36) ** 2), rgb(7, 5, 1.6)); sky = over(sky, sm(.245, .235, q), rgb(7, 6.6, 3.8))
        cu = fbm(b.az * 2.6 + 15, b.el * 30 + 3, 4); a = sm(.50, .57, cu) * sm(.04, .10, b.el) * sm(.62, .45, b.el)
        sky = over(sky, a * .85, rgb(4.6, 1.4, 2)); sky = over(sky, a * sm(.57, .64, cu) * .8, rgb(7, 4.2, 1.8))
        h = .012 + .05 * fbm(b.az * 3 + 2, np.full_like(b.az, 7.), 4); sky = over(sky, sm(.003, -.003, b.el - h), rgb(2.4, .7, 1.5))
        rn = np.maximum(-b.row, 1e-4); f = (1 - rn) ** 5
        sea = rgb(1.2, .4, 1.5) * (1 - f[..., None]) + rgb(5, 2, 1.6) * f[..., None]               # 夕日を映す海
        g = fbm(b.az * 9 + 4, 2.2 / (rn + .02), 3)
        sea = over(sea, sm(.36, .46, g) * np.exp(-((b.az + .05) / (.10 + .35 * rn)) ** 2) * .95, rgb(7, 4.6, 1.4))
        return np.where((b.el < 0)[..., None], sea, sky), b.zb()
    def draw(s, img, zb, R, cam, t, c):
        for i, m, p, y, r, fl in s.acts(t):
            if c == 300 and m == 'CAPSULE': p = V(6.3, 41.4, 75)
            if c == 300 and m == 'HINA': u = sm(380, 540, t); p = V(4.6, 41.2, 73.6) * (1 - u) + V(-1.4, 41.2, 75.6) * u
            if m == 'CAPSULE': put(img, zb, R, cam, get('capsule'), p, y if c == 0 else 28, 4 * math.sin(t * .01), haze=4000)
            elif m == 'ZEROF': zero_at(img, zb, R, cam, p, y, 3 * math.sin(t * .012))
            elif m == 'HINA': put(img, zb, R, cam, get('girl', round(t // 8 * .8 % 6.283, 2), 'swim'), p, 30, 26, haze=4000)
            elif m == 'ZEROS':
                M = put(img, zb, R, cam, shadow(), p, y, r, haze=4000); prop(img, zb, R, cam, p, M, H.Z(.2), 1.5, .25)
def shadow():
    """影になった零戦"""
    if 'shadow' not in _C:
        import copy
        m = copy.copy(get('zero')); m.m = np.full_like(m.m, BLACK); _C['shadow'] = m
    return _C['shadow']

class Opening(Scene):
    CUTS, FREEZE, PALS = (0, 320, 1600, 1860), (0,), (504, 636, 1300)
    STILL = {0: ()}                                        # 町の家並み
    def light(s, c): light((.6, .55, .35) if c == 0 else (.55, .6, -.5), (.40, .28, .68), (1.1, 1.02, .92), (6.2, 4.6, 3.8), ((5.4, 4.2, 4.6), (7, 6.4, 5.6)))
    def cam(s, t):
        if t < 320: return (t, (0, 9, 92), 0, 249, 0, 0)                   # 町は止めたカメラ。戦車・飛行船・煙が動く
        k = film_spr.key_at(s.film.cam, t, 3)
        return k
    def back(s, c, cam, R, t, plain=False):
        b = BG(R, cam)
        sky = b.grad([(0, (7, 5.6, 3.8)), (.10, (7, 5, 4)), (.26, (5.6, 4.9, 5.6)), (.5, (3.4, 4.3, 6.6)), (.9, (2, 3.2, 6.2))])
        for sc, off, col in ((.10, 3, (4.6, 4.4, 4.6)), (.055, 8, (2.6, 3.8, 2.9))):        # 遠い山と近い丘
            h = .012 + sc * fbm(b.az * 2.2 + off, np.full_like(b.az, off * 1.7), 3); sky = over(sky, sm(.003, -.003, b.el - h), rgb(*col))
        rn = np.maximum(-b.row, 1e-4); f = (1 - rn) ** 5
        land = rgb(1.3, 3.5, 1.1) * (1 - f[..., None]) + rgb(4, 5.2, 2) * f[..., None]
        fp = b.dist ** 2 / cam[1] / F * H.SS
        g = (fbm(b.x * .35, b.z * .4 + 3, 2) - .37) * np.clip(1.5 - fp / 2.5, 0, 1)
        if c != 1600: land = over(land, .7 * sm(.12, .16, g), rgb(2.2, 4.6, 1.3))           # 草の濃淡
        road = sm(2.7, 2.5, abs(b.x + .3 * np.sin(b.z * .2)))
        land = over(land, road, rgb(4.4, 3, 1.8)); 
        if c: land = over(land, road * sm(.35, .2, abs(abs(b.x) - 1.1)) * (fp < 1.5), rgb(3.4, 2.1, 1.2))
        hz = np.exp(-b.dist / 260)[..., None]; land = land * hz + rgb(5.6, 5, 3.4) * (1 - hz)
        return np.where((b.el < 0)[..., None], land, sky), b.zb()
    FAR = False
    def draw(s, img, zb, R, cam, t, c):
        if c == 0: put(img, zb, R, cam, get('houses'), (0, 0, 0), haze=170)
        for i, m, p, y, r, fl in s.acts(t):
            if m in ('ZERO', 'ZEROF'):
                if m == 'ZERO': p = p + (0, 1.95, 0); put(img, zb, R, cam, get('gear'), p, y)
                zero_at(img, zb, R, cam, p, y, r, m == 'ZEROF')
            elif m == 'ZEROHANGAR': put(img, zb, R, cam, get('hangar'), p, y + 128)
            elif m == 'FARMHOUSE': put(img, zb, R, cam, get('farmhouse'), p, y)
            elif m == 'TREE': put(img, zb, R, cam, get('tree'), p)
            elif m == 'SHIP': put(img, zb, R, cam, get('ship'), p, y, haze=260)
            elif m == 'TANK': put(img, zb, R, cam, get('tank'), p, y)
            elif m == 'RAIDERM':
                # 道に止まっている間は噴射しない
                raider_at(img, zb, R, cam, p, y, r, t, jet=t < 640 or t >= 950)
            elif m == 'SMOKE':
                for k in range(7):
                    q = k + (t / 150 % 1)
                    smoke(img, zb, R, cam, p + (.12 * q * q, 1.5 + 3.1 * q, 0), 1.3 + .42 * q, (1, .9, 1.1), (2.4, 2.1, 2.3), 40 + k)
                H.disc(img, zb + 2, R, cam, p + (0, 1.2, -1), 1.5 + .3 * math.sin(t // 8 * 2.1), rgb(7, 3.2, .5), .9, .6)
            elif m == 'TERROR':
                walk = bool(fl & 2); ph = t // 4 * .9 if walk else 0
                hina = i == 1 and walk and t < 870
                if walk: y = heading(s.film.acts[i], t, y)
                put(img, zb, R, cam, get('man', round(ph % 6.283, 2), walk, hina, i == 2), p, y)
                if hina: carried(img, zb, R, cam, p, y, t)
            elif m == 'HINA':
                if not r: put(img, zb, R, cam, get('girl', round(t // 8 * 1.1 % 6.283, 2), 'wave'), p + (0, .22 * abs(math.sin(t * .11)), 0), y)
        if c == 1600: cockpit(img, t, s.plain)

def cockpit(img, t, plain=False):
    """零戦の操縦席(画面の手前に重ねる止まった絵)。魔改造の機体なので計器はデジタルで、各ステージの下側の計器盤(tools/gen_cockpit.py)をまねる:
    左から速度・HP と熱(1 つの窓に)・残り時間・レーダー・ヒナの写真。1 マス = 2 ドットの升目(偶数の位置)に置くと、ずらした 2 枚の絵でも字がつぶれない"""
    x, y = H.gx / H.SS, H.gy / H.SS
    CY, GR, RE, WH, OR, BK, ST = (3, 6, 7), (1, 6, 2), (7, 1, 1), (7, 7, 7), (7, 4, 1), (0, 0, 0), (3, 3, 3)
    def p(k, c): img[:] = over(img, np.clip(k, 0, 1), rgb(*c))
    def box(x0, y0, x1, y1, c): p((x >= x0) & (x < x1) & (y >= y0) & (y < y1), c)
    def win(x0, y0, x1, y1, c): box(x0, y0, x1, y1, c); box(x0 + 1, y0 + 1, x1 - 1, y1 - 1, BK)
    def text(x0, y0, s, c, w=2):
        if plain: return                                                                          # 変わる数字は、背景だけの絵に入れない
        for ch in s:
            if ch == ':': box(x0, y0 + 2, x0 + 2, y0 + 4, c); box(x0, y0 + 8, x0 + 2, y0 + 10, c); x0 += 4; continue
            for j, r in enumerate(gen_data.FONT[ch]):
                for i, q in enumerate(r):
                    if q == '#': box(x0 + w * i, y0 + 2.4 * j, x0 + w * i + w, y0 + 2.4 * j + 2.4, c)
            x0 += 3 * w + 2
    a = lambda d, w: sm(w + .4, w - .4, abs(d))
    for s in (-1, 1): p(a((x - 64) * s - 30 - y * .32, 1.4), ST)                                  # 風防の枠
    p(a(y - 2, 1.4) * (abs(x - 64) < 31), ST)
    p(sm(53, 54, y - ((x - 64) / 22) ** 2 * 2.4) * (abs(x - 64) < 46), (.9, .9, 1.1))             # カウリングの上
    for sx in (-1, 1):                                                                            # 照準の枠
        for sy in (-1, 1):
            cx, cy = 64 + sx * 8, 42 + sy * 6
            box(min(cx, cx - sx * 6), min(cy, cy - sy * 2), max(cx, cx - sx * 6), max(cy, cy - sy * 2), CY); box(min(cx, cx - sx * 2), min(cy, cy - sy * 4), max(cx, cx - sx * 2), max(cy, cy - sy * 4), CY)
    box(63, 41, 65, 43, WH)
    box(0, 57, 128, 80, ST); box(0, 57, 128, 59, WH)                                              # 計器盤
    v = int(min(1, max(0, (t // 8 * 8 - 1660) / 240)) ** 1.3 * 190)
    win(4, 61, 42, 79, CY); text(6, 64, '%03d' % v, CY, 3)                                        # 速度
    win(44, 61, 70, 79, CY)
    for k in range(4): box(46 + 6 * k, 64, 50 + 6 * k, 71, GR)                                    # HP
    box(46, 74, 52, 77, OR)                                                                       # 熱
    win(72, 61, 102, 79, RE); text(74, 64, '-:--', RE)                                            # 残り時間(電話が来るまでは空)
    win(104, 61, 115, 79, GR); box(108, 72, 112, 75, GR)                                          # レーダー
    if t // 16 % 2: box(108, 64, 112, 67, GR)
    box(116, 60, 128, 80, WH); box(118, 62, 126, 78, CY); box(118, 62, 126, 70, BK); box(120, 64, 124, 70, OR); box(118, 70, 126, 76, RE); box(120, 76, 124, 78, OR)      # ヒナの写真

SCENES = {'seam3': Seam3, 'seam4': Seam4, 'seam5': Seam5, 'seam6': Seam6, 'ending': Ending, 'opening': Opening}
SC = None
def job(a):
    i, t, out = a; Image.fromarray(SC.frame(t)).save('%s/%03d.png' % (out, i))

if __name__ == '__main__':
    name, out = sys.argv[1:3]; tpf = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    SC = SCENES[name](name); os.makedirs(out, exist_ok=True)
    ts = [(i, t, out) for i, t in enumerate(range(0, SC.end, tpf))]
    if len(sys.argv) > 4: ts = ts[::int(sys.argv[4])]
    for c in SC.CUTS + SC.PALS: Image.fromarray(SC.frame(c, True)).save('%s/bg%04d.png' % (out, c))
    with mp.get_context('fork').Pool(8) as p: p.map(job, ts, 1)
