/* vid.c — 作り置きの映像の場面(Makefile の VIDS のモジュールに入る。make VIDEO=0 なら、代わりに op.c がその場で描く)
 *
 * 絵は tools/film_hd.py・film_scenes.py(前もって描く)→ tools/film_vid.py(半ドットずらしの映像データ)。再生は vidp.s。
 * 声・字幕・効果音の出来事は op.c と同じ台本(filmN.h)を、曲と同じ 60Hz の時計で進める。最後まで見せてから戻る。変数を持たない。 */
#include "game_int.h"
#include <string.h>

typedef struct { u16 t; i16 x, y, z; u8 a, b, c, fl; } Key;
typedef struct { u16 t; u8 kind, arg; const char *s; } FilmEv;
enum { FE_SUB = 1, FE_CAP, FE_VOICE, FE_SE, FE_COCKPIT, FE_END };
#define FILM_EV_ONLY
#include FILM_H
#include VID_H

void vp_start(void);
void vp_stop(void);
void vp_load(void);
void vp_frame(void);
void vp_blit(u8 p);
void vp_pause(void);
void lb_at(u8 x, u8 y);           /* stg.c */
#include "roll.h"                 /* エンディングだけ。lb_at を飛び先の表のものに替えるので、宣言の後に取り込む */
extern volatile u8 v_req, g_f1_req;
extern u8 pcm_mode, pcm_req, g_clock;
#define VP_ADDR 0xC800           /* vidp.s を動かす所 */
#define VP_SRC  0xA000           /* モジュールの中の置き場(tools/mkrom.py の VIDP_OFS) */
#define VP_LEN  0x0300

/* ---- 字幕。op.c の場面と同じ字・同じ並びを、1 枚の余り時間(約 40ms)で書く。
 * 面のコードの film_say は字の形を 1 バイトずつ VRAM から読み、帯の全部を消すので 0.1〜0.2 秒かかり、その間映像が止まった。
 * ここでは字体を始めに RAM へ写しておき、消すのも字のあった行だけにする */
#define FONT ((u8 *)0x9B80)      /* モジュールのセグメントの空き(演出のコードの後ろ。mkrom.py が確かめる)。段 0〜10 × 96 字、続けて送り幅 */
#define BAND 160
__sfr __at 0x98 VD;
__sfr __at 0x99 VC;
typedef struct { const char *tag; u8 col, ital; } Who;
static const Who who[] = {       /* stgb.c の who と同じ */
    { 0, C_CYAN, 1 }, { "PAPA: ", C_WHITE, 0 }, { "HINA (radio): ", C_ORANGE, 1 },
    { "HINA: ", C_ORANGE, 0 }, { "ALERT: ", C_GREEN, 0 }, { "KIDNAPPER: ", C_RED, 0 },
};

static void font_load(void)
{
    u8 r, i, *d = FONT;
    for (r = 0; r < 12; r++) {
        u16 a = 0x2A00 + r * 96;
        __asm__("di");
        VC = 3; VC = 0x8E; VC = (u8)a; VC = (u8)(a >> 8);
        __asm__("nop");
        for (i = 96; i; i--) *d++ = VD;
        __asm__("ei");
    }
}

static void clear(u8 y, u8 n)
{
    for (; n; n--, y++) { lb_at(0, y); vdp_fill(0x11, 128); }
}

/* stg.c の lb_line と同じ描き方(字の形は RAM から) */
static const char *line(const char *s, u8 x0, u8 y, u8 c, u8 ital)
{
    const char *q;
    const u8 *f = FONT;
    u8 r, x, g, n, k, pend, h;
    for (r = 0; r < 11; r++, f += 96) {
        x = x0 + (ital && r < 5);
        h = x & 1;
        pend = 0x10;
        for (q = s; (u8)*q >= 0x20; q++) {
            k = (u8)(*q - 0x20);
            g = f[k];
            n = FONT[11 * 96 + k];
            lb_at(x >> 1, (u8)(y + r));
            x += n;
            for (; n; n--, g <<= 1) {
                u8 b = (g & 0x80) ? c : 1;
                if (h) VD = pend | b; else pend = (u8)(b << 4);
                h ^= 1;
            }
        }
        if (h) VD = pend | 1;
    }
    return q;
}

/* 前の字幕(was = y << 8 | 行の数)を消して、s を書く。書いた所を返す */
static u16 say(const char *s, u8 w, u16 was)
{
    const Who *p = &who[w];
    u8 y, y0;
    clear((u8)(was >> 8), (u8)was);
    if (!*s) return 0;
    y = y0 = (u8)(s[1] + BAND);
    if (p->tag) line(p->tag, s[0], y, p->col, 0);
    for (s += 2;; y += 14) {
        s = line(s + 1, (u8)*s, y, p->col, p->ital);
        if (!*s++) break;
    }
    return ((u16)y0 << 8) | (u8)(y + 11 - y0);
}

static u16 events(u16 t, u16 sub)
{
    while (ev_i < N_FEV && film_ev[ev_i].t <= t) {
        const FilmEv *e = &film_ev[ev_i++];
        switch (e->kind) {
        case FE_SUB: {                     /* arg の下 2 ビット: 1 = 間に合った、2 = 遅れた(op.c と同じ) */
            u8 m = e->arg & 3;
            if (!m || (m == 1) == (g_clock >= 0x10)) sub = say(e->s, e->arg >> 2, sub);
            break;
        }
        case FE_VOICE: pcm_say(e->arg); break;
        case FE_SE: se_play(e->arg); break;
        case FE_END: scr_end = 1; break;
        }
    }
    /* F1 の一時停止。止めない場面・声の途中の扱いは sys.s の pause_check と同じ。PAUSE は字幕の下の空きに出す */
    if (g_f1_req) {
        if (g_scene && !g_auto && life) {
            if (pcm_mode | pcm_req) return sub;
            while (v_req) ;
            line("PAUSE", 110, BAND + 40, C_WHITE, 0);
            vp_pause();
            clear(BAND + 40, 11);
        }
        g_f1_req = 0;
    }
    return sub;
}

void op_hook(u16 t)
{
    u16 ts = g_tick - t, at = 0, sub = 0;
    u16 i;
    u8 p = 0, np = 0, key = IN_A;
    static const u8 black[14] = { 0 };
#ifdef ENDING_ROLL
    if (t == 0xFFFF) { ending_roll(); return; }
#endif
    while (g_flip_req) wait_tick();
    g_spr_live = 0;
    memcpy((void *)VP_ADDR, (const void *)VP_SRC, VP_LEN);
    font_load();
    clear(BAND + 4, 48);               /* 帯の下の端(211)まで。飛ばしたオープニングの「SPACE: SKIP」の下の段が 208 に残る */
    if (!g_mod) line("SPACE: SKIP", 92, BAND + 40, C_WHITE, 0);
    vp_start();
    for (i = 0; i < VID_FRAMES; i++, at += VID_TPF, p ^= 1) {
        wait_tick();
        vp_load();
        vp_frame();
        while (v_req) ;                    /* 前の組に切り替わるまで、裏の組に書かない */
        vp_blit(p);
        while ((u16)(g_tick - ts) < at) wait_tick();
        if (!i) vdp_wreg(25, 2);           /* 左 8 ドットは隠す(ずらした分が見えないように) */
        v_req = 1;
        if (np < VID_NPAL && i == vid_palf[np]) {      /* カットごとの色の表: 絵が切り替わる帰線のうちに替える */
            while (v_req) ;
            vdp_set_palette(0, vid_pal + np++ * 32);
        }
        sub = events(g_tick - ts, sub);
        if (!g_mod) {                      /* オープニングはスペースで飛ばせる */
            u8 k = input_raw() & IN_A;
            if (k && !key) { bgm_stop(); pcm_stop(); scr_end = 1; break; }
            key = k;
            if (i == 150) clear(BAND + 40, 11);
        }
    }
    while (!scr_end) { wait_tick(); sub = events(g_tick - ts, sub); }
    /* 3D の黒い画面に戻す。この後ゲームの本体が 1 枚だけ 3D の空を描くので、その色も黒にしておく(次の場面が色を入れ直す) */
    vp_stop();
    vdp_wreg(4, g_flip_page);
    vdp_set_palette(0, pal_fixed);
    vdp_set_palette(9, black);
    g_f1_req = 0;
}
