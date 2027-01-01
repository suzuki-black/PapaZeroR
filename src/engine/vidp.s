; vidp.s — 映像の場面の再生(半ドットずらしの SCREEN 3)
;
; SCREEN 3 の絵 2 枚(相 A・相 B)を垂直帰線ごとに交互に出し、相 B は R#23 = 2(上へ 2 ドット)・R#27 = 2(右へ 2 ドット)でずらす。
; データの形は tools/film_vid.py の冒頭。1 枚(2,592 バイト)を RAM に広げてから、映していない組へ全部送り、次の帰線で切り替える。
;
;   VRAM: 組 0 = 2000h(相 A)・2800h(相 B)、組 1 = 3000h・3800h。ゲームの 3D の絵(0000h・0800h)には触らない
;   RAM: 使っていないほうのモジュールのセグメントをページ2に出す。8000h〜9FFFh = ROM から読むデータの輪(1KB × 8)、
;        A000h〜A0FFh = 輪の頭の写し(命令が輪の終わりをまたいでもよいように)、A100h〜 = 広げた絵
;   このコードは C800h(ゲームの転送のコードの置き場。映像の間は使わない)に写して動かす
;
; ■ 上下の分割: R#23 をずらすと走査線割込みの行もずれる(行 + R#23 と R#19 を比べる)。そこで相 B の間は R#19 に 2 を足し、
;   分割線で下のモードへ移るときに R#23・R#27 を 0 に戻す。常駐部の空きが無いので、映像の間だけ、割込みの処理(sys.s・pcm.s)の
;   決まった所(_sp_top・_sp_bot・_pcm_p1・_pcm_p2)をここへの飛び先に書き換え、終わったら戻す

	.module	vidp
	.globl	_g_r2_bot, _g_seg2, _sys_seg2, _rom_chunk, _pcm_mode, _g_r18_top, _xf_busy
	.globl	_snd_hush, _pause_beep, _f1_until, _g_paused
	.globl	_sp_top, _sp_bot, _pcm_p1, _pcm_p2, _pcm_sl, _pcm_armv, _xf_dl

BUF	= 0xA100
WAIT1	= 110			; 約 1 ライン(64us)待つ数
ROWX	= 0xAC00		; 相 B の 41 行目を、組ごとの 1 バイト目に置いたもの

	.macro	VREG val, reg
	ld	a, val
	out	(0x99), a
	ld	a, #0x80 + reg
	out	(0x99), a
	.endm

	.area	_VIDP
; 頭の 4 バイトは、場面ごとの映像データの場所(1KB 単位)を tools/mkrom.py が書き込む
v_bank:	.db	64		; データの頭がある ROM のバンク
v_wr:	.db	0		; 読み込んだ数(1KB ごと)。始めはバンクの中の位置(0〜7)
v_rd:	.dw	0x8000		; 次に読む命令。始めは 8000h + v_wr × 400h
v_seg:	.db	0		; データの輪のセグメント
v_mod:	.db	0		; 場面のコードのセグメント
v_ph:	.db	0		; いまの相
v_ofs:	.db	0		; いまの R#23(0 か 2。分割線より下では 0)
v_base:	.db	4		; 映している組の R#4
v_page:	.db	4
_v_req::	.db	0	; 1 = 次の帰線で v_page の組を映す

; void vp_start(void) — RAM を用意し、割込みの処理を書き換える
_vp_start::
	ld	a, (_g_seg2)
	ld	(v_mod), a
	xor	a, #4			; セグメント 1 ⇔ 5
	ld	(v_seg), a
	call	_sys_seg2
	ld	hl, #0xA000
	ld	de, #0xA001
	ld	bc, #0x0FFF
	ld	(hl), #0
	ldir
	ld	b, #7
1$:
	push	bc
	call	load
	pop	bc
	djnz	1$
	call	back
	di
	ld	hl, #_sp_top
	ld	de, #vid_top
	call	put_jp
	ld	hl, #_sp_bot
	ld	de, #vid_bot
	call	put_jp
	ld	a, #0xCD		; call vid_arm
	ld	hl, #_pcm_p1
	ld	de, #vid_arm
	call	put
	ld	hl, #_pcm_p2
	call	put
	ei
	ret
put_jp:
	ld	a, #0xC3
put:
	ld	(hl), a
	inc	hl
	ld	(hl), e
	inc	hl
	ld	(hl), d
	ret

; void vp_stop(void) — 割込みの処理を元に戻し、ずらしをやめる
_vp_stop::
	di
	ld	hl, #_sp_top		; ld a, (_g_r18_top)
	ld	de, #_g_r18_top
	ld	a, #0x3A
	call	put
	ld	hl, #_sp_bot		; ld a, #0x16 / out (0x99), a の頭の 3 バイト
	ld	de, #0xD316
	ld	a, #0x3E
	call	put
	ld	hl, #_pcm_p1		; ld (pcm_arm), a
	ld	de, #_pcm_armv
	ld	a, #0x32
	call	put
	ld	hl, #_pcm_p2
	call	put
	ld	a, #159
	ld	(_pcm_sl + 1), a
	VREG	#0, 23
	VREG	#0, 27
	VREG	#0, 25
	ld	a, (_pcm_mode)
	or	a, a
	jr	nz, 1$
	VREG	#159, 19
1$:
	ei
	ret

back:
	ld	a, (v_mod)
	jp	_sys_seg2

; ---- 割込みの中(止まっている)。上のモードへ戻るとき: 相を替える。A・HL だけ壊す
vid_top:
	ld	a, (_v_req)
	or	a, a
	jr	z, 1$
	xor	a, a
	ld	(_v_req), a
	ld	a, (v_page)
	ld	(v_base), a
1$:
	ld	a, (v_ph)
	xor	a, #1
	ld	(v_ph), a
	ld	h, a
	ld	a, (v_base)
	add	a, h
	out	(0x99), a
	ld	a, #0x84
	out	(0x99), a
	ld	a, h
	add	a, a
	ld	(v_ofs), a
	ld	h, a
	out	(0x99), a
	ld	a, #0x80 + 23
	out	(0x99), a
	ld	a, h
	out	(0x99), a
	ld	a, #0x80 + 27
	out	(0x99), a
	srl	h			; 相 B の割込みは 1 ライン早く(158 行目の終わり)。表示を止めるのは次のラインから効くので、
	ld	a, #159			;   159 行目の終わりに止めると、41 行目の続き(160 ライン目)が 1 ライン覗いた
	add	a, h
	ld	(_pcm_sl + 1), a	; 声が終わってふだんの割込みに戻るときの分割線
	ld	h, a
	ld	a, (_pcm_mode)
	or	a, a
	jr	nz, 2$			; 声の間は pcm.s が行を張る(vid_arm)
	ld	a, h
	out	(0x99), a
	ld	a, #0x80 + 19
	out	(0x99), a
2$:
	ld	a, (_g_r18_top)
	jp	_sp_top + 3

; 下のモードへ移るとき(表示を止めた直後): R#0 を書いてから、ずらしを戻す。A だけ壊す。
;   R#19 を先に 159 に戻す(160 のまま R#23 を 0 にすると、160 行目でもう一度割込みの旗が立つ)
vid_bot:
	ld	a, (v_ofs)
	or	a, a
	jr	z, 1$
	ld	a, (_pcm_mode)		; 声の間は pcm.s が 159 行目で切り替えるので待たない
	or	a, a
	jr	nz, 1$
	ld	a, #WAIT1		; 早めた 1 ラインぶん待つ(159 行目が映っている間は、モードを変えない)
2$:
	dec	a
	jr	nz, 2$
1$:
	xor	a, a
	ld	(v_ofs), a
	VREG	#159, 19
	ld	a, (_g_r2_bot)		; 先に下の名前表とモードへ(R#23 を先に戻すと、上の絵の下の端が 1 ライン覗いた)
	out	(0x99), a
	ld	a, #0x80 + 2
	out	(0x99), a
	VREG	#0x16, 0
	VREG	#0, 23
	VREG	#0, 27
	jp	_sp_bot + 8

; 声の割込みが行を張るとき: ずらしている間は R#23 の分を足した値を R#19 に書かせる
vid_arm:
	ld	(_pcm_armv), a
	push	hl
	ld	hl, #v_ofs
	add	a, (hl)
	pop	hl
	ret

; void vp_pause(void) — F1 を離して、押して、離すまで止める(g_paused の間は g_tick が進まない。相の交代は割込みなので続く)
_vp_pause::
	ld	a, #1
	ld	(_g_paused), a
	call	_snd_hush
	call	_pause_beep
	ld	b, #0
	call	_f1_until
	inc	b
	call	_f1_until
	dec	b
	call	_f1_until
	call	_pause_beep
	xor	a, a
	ld	(_g_paused), a
	ret

; ---- データの輪
; void vp_load(void) — 空いていれば 1KB 読む(割込みを止めるので、帰線の直後に呼ぶ)
_vp_load::
	ld	a, (v_seg)
	call	_sys_seg2
	call	load
	jp	back
load:
	ld	a, (v_rd + 1)
	rrca
	rrca
	and	a, #7			; 読んでいる所
	ld	c, a
	ld	a, (v_wr)
	ld	b, a
	sub	a, c
	and	a, #7
	cp	a, #7
	ret	z			; いっぱい
	ld	a, b
	inc	a
	ld	(v_wr), a
	ld	a, b
	and	a, #7
	push	af
	add	a, a
	add	a, a
	ld	d, a
	ld	e, #0
	ld	a, b
	rrca
	rrca
	rrca
	and	a, #0x1F
	ld	hl, #v_bank
	add	a, (hl)
	call	_rom_chunk
	pop	af
	ret	nz
	ld	hl, #0x8000		; 輪の頭を読んだら、終わりの後ろにも写す
	ld	de, #0xA000
	ld	bc, #0x0100
	ldir
	ret

; ---- void vp_frame(void) — 1 枚を広げる
_vp_frame::
	ld	a, (v_seg)
	call	_sys_seg2
	ld	de, #BUF
	ld	hl, (v_rd)
1$:
	ld	a, h
	cp	a, #0xA0
	jr	c, 2$
	sub	a, #0x20
	ld	h, a
2$:
	ld	a, (hl)
	inc	hl
	cp	a, #0x40
	jr	c, 3$
	cp	a, #0x80
	jr	c, 4$
	cp	a, #0xC0
	jr	c, 6$
	sub	a, #0xBC		; 写す
	ld	c, a
	ld	a, (hl)
	inc	hl
	ld	b, (hl)
	inc	hl
	push	hl
	ld	l, a
	ld	a, b
	add	a, #>BUF
	ld	h, a
	ld	b, #0
	ldir
	pop	hl
	jr	1$
3$:
	inc	a			; そのまま
	ld	c, a
	ld	b, #0
	ldir
	jr	1$
4$:
	cp	a, #0x7E		; 前の絵のまま
	jr	z, 5$
	jr	nc, 8$
	sub	a, #0x3F
	add	a, e
	ld	e, a
	jr	nc, 2$
	inc	d
	jr	2$
5$:
	ld	a, #63
	add	a, e
	ld	e, a
	jr	nc, 51$
	inc	d
51$:
	ld	a, (hl)
	inc	hl
	add	a, e
	ld	e, a
	jr	nc, 1$
	inc	d
	jr	1$
6$:
	sub	a, #0x7E		; 同じ値
	ld	b, a
	ld	a, (hl)
	inc	hl
7$:
	ld	(de), a
	inc	de
	djnz	7$
	jr	1$
8$:
	ld	a, h			; 終わり
	cp	a, #0xA0
	jr	c, 81$
	sub	a, #0x20
	ld	h, a
81$:
	ld	(v_rd), hl
	ld	hl, #BUF + 2560
	ld	de, #ROWX
	ld	b, #32
9$:
	ld	a, (hl)
	inc	hl
	ld	(de), a
	ld	a, e
	add	a, #8
	ld	e, a
	djnz	9$
	jp	back

; ---- void vp_blit(u8 p) — A = 組(0/1)へ全部送り、次の帰線で映すよう用意する(映すのは v_req を立ててから)
_vp_blit::
	add	a, a
	add	a, #4
	ld	(v_page), a
	add	a, a
	add	a, a
	add	a, a
	add	a, #0x40
	ld	e, a			; 相 A の書き込み先の上位(60h か 70h)
	ld	a, (v_seg)
	call	_sys_seg2
	ld	hl, #BUF
	ld	d, #5
	call	send
	ld	a, e
	add	a, #8
	ld	e, a
	ld	d, #5
	call	send			; HL は続き(相 B)
	ld	a, e
	add	a, #5
	ld	e, a
	ld	hl, #ROWX
	ld	d, #1
	call	send
	jp	back

; HL から D × 256 バイトを、VRAM の E × 256(書き込みの旗つき)へ。送っている間に分割線の割込みが入ったら、
;   出口の xf_fixup(vdp.s)が書き込み先を付け直す(実機では切り替えの後の書き込みが残らないことがあるため)
send:
	di
	xor	a, a
	out	(0x99), a
	ld	a, #0x8E
	out	(0x99), a
	ld	a, l
	out	(0x99), a
	ld	a, e
	out	(0x99), a
	sub	a, h
	ld	(_xf_dl), a
	ld	a, #1
	ld	(_xf_busy), a
	ei
	ld	bc, #0x0098
1$:
	otir
	dec	d
	jr	nz, 1$
	xor	a, a
	ld	(_xf_busy), a
	ret
