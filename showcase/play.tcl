# 遊び方: tools/record_flow.tcl の「魅せる自動プレイ」を移したもの。ROM には何も足さず、人と同じくキーボードを押す。
#   plan: 1 枚ごと(転送 vdp_xfer の入口のブレークポイント)に、狙う相手・撃ってよいか・誘導弾・機動を決める。
#   on_frame: 毎ティック(htimi)に、照準を狙う所へ動かすキーと、撃つキーを返す。
# 巻き戻しの後に同じ動きをくり返さないよう、狙いを替えるときの間(人の反応)と狙う所を乱数で少し揺らす(on_fail で種が変わる)。
proc m8 {n {o 0}} { debug read memory [expr {[sym $n] + $o}] }
proc m16 {n {o 0}} { expr {[m8 $n $o] | ([m8 $n [expr {$o + 1}]] << 8)} }
proc s16 {v} { expr {$v >= 0x8000 ? $v - 0x10000 : $v} }
proc tdiff {a b} { expr {($a - $b) & 0xFFFF} }
proc ldef_stop {kind} { expr {$kind == 0 || $kind == 2 || $kind == 3} }

proc play_reset {} {
    array unset ::seen; array set ::seen {}
    array set ::P {on 0 blt 0 tid -1 tx 128 ty 84 t0 0 fire 0 rects {} wait 0 bon 0 wp 0 jx 0 jy 0}
    set ::cool 0; set ::vt -1; set ::vnext 0; set ::mq 0; set ::mt 0; set ::man 0; set ::prdone 0; set ::lastprt 0; set ::hold 0
}
play_reset
proc on_start {} {
    if {$::TRS(mode) eq "search"} { debug set_bp [sym vdp_xfer] {} plan_bp }
    # 録画の間、作者のスピーカーに鳴らさない(音のドライバを null にしても録画には音が入る。設定は写しにだけ残る)
    if {$::TRS(mode) eq "record"} { set ::sound_driver null }
}
proc on_fail {t retry} { play_reset }
proc plan_bp {} { if {$::TRS(autoplay) && !$::TRS(done)} { if {[catch plan e]} { trs_log "PLAN ERR $e" } } }

proc plan {} {
    set now [m16 g_tick]
    if {[m8 g_scene] != 1} { set ::P(on) 0; array unset ::seen; set ::P(tid) -1; return }
    set ::P(on) 1
    set obj [sym obj]
    set ot {}
    for {set i 0} {$i < 30} {incr i} {
        set t [debug read memory [expr {$obj + $i*28}]]
        lappend ot $t
        if {$t == 0 || ([info exists ::seen($i)] && [lindex $::seen($i) 1] != $t)} { unset -nocomplain ::seen($i) }
    }
    set n [m8 n_hits]
    array set R {}
    set hb [sym hits]
    for {set i 0} {$i < $n} {incr i} {
        set b [expr {$hb + $i*7}]
        set x0 [debug read memory $b]; set y0 [debug read memory [expr {$b+1}]]
        set x1 [debug read memory [expr {$b+2}]]; set y1 [debug read memory [expr {$b+3}]]
        set z [s16 [expr {[debug read memory [expr {$b+4}]] | ([debug read memory [expr {$b+5}]] << 8)}]]
        set id [debug read memory [expr {$b+6}]]
        if {[info exists R($id)]} {
            lassign $R($id) a0 b0 a1 b1 zz
            set R($id) [list [expr {min($a0,$x0)}] [expr {min($b0,$y0)}] [expr {max($a1,$x1)}] [expr {max($b1,$y1)}] [expr {min($zz,$z)}]]
        } else { set R($id) [list $x0 $y0 $x1 $y1 $z] }
        if {![info exists ::seen($id)]} { set ::seen($id) [list $now [lindex $ot $id]] }
    }
    set bi [m8 boss_intro]; set bg [m8 boss_grp]
    set prk [m8 pr_kind]; set prt [m8 pr_t]
    set bon [m8 boss_on]
    set wp [m8 g_stg 6]               ;# ボスの秘密兵器を撃っている間は 0 以外(stg.h の ST_WP)
    # 撃ち終わっても弾は 1 秒あまり飛んでくるので、ボス戦で敵の弾(13・14)が残っている間も秘密兵器の間として扱う
    if {$bon && !$wp && ([lsearch $ot 13] >= 0 || [lsearch $ot 14] >= 0)} { set wp 1 }
    array set LZ {}
    set lb [sym laser]
    for {set i 0} {$i < 3} {incr i} {
        set b [expr {$lb + $i*5}]
        set kind [debug read memory [expr {$b+1}]]
        if {$kind == 0xFF} continue
        if {[debug read memory [expr {$b+2}]] == 0 && [ldef_stop $kind]} { set LZ([debug read memory $b]) [debug read memory [expr {$b+3}]] }
    }
    set rects {}
    set best -1; set bsc -1; set fire 0; set foes 0; set fl {}
    foreach id [array names R] {
        lassign $R($id) x0 y0 x1 y1 z
        set t [lindex $ot $id]
        set ob [expr {$obj + $id*28}]
        set age [tdiff $now [lindex $::seen($id) 0]]
        set sc -1; set ok 0; set shoot 1
        if {$t == 13 || $t == 14} {
            set tm [debug read memory [expr {$ob+4}]]
            if {$tm < 1} { set tm 1 }
            set sc [expr {2000 - $tm}]; set ok 1
            # 誘導弾(14)は 2 発で落ちる(連射は 6 ティックおき)。落とせない近さになったら次へ
            if {$wp && $tm < ($t == 14 ? 12 : 6)} { set sc 1000 }
        } elseif {$t == 18} {
            set fg [debug read memory [expr {$ob+11}]]
            if {$fg & 1} { set shoot 0 }
            if {!$wp && !$bi && !($fg & 13) && [debug read memory [expr {$ob+10}]] == $bg} {
                set sc [expr {600 + (($fg & 2) ? 200 : 0) - ($z >> 8)}]; set ok 1
                incr foes; lappend fl $id
                if {[info exists LZ($id)] && $LZ($id) <= 40} { set sc [expr {1500 - $LZ($id)}] }
            }
        } elseif {($t >= 1 && $t <= 12) || $t == 15} {
            if {$t <= 10} { incr foes; lappend fl $id }
            if {!$wp} {
                set ptn [debug read memory [expr {$ob+2}]]
                set need [expr {$ptn == 1 ? 130 : $ptn == 5 ? 110 : 80}]
                if {[info exists LZ($id)]} {
                    if {$LZ($id) <= 40} { set sc [expr {1500 - $LZ($id)}]; set ok 1 } else { set sc [expr {100 + $age}] }
                } elseif {$age >= $need || $z < 0x0E00} { set sc [expr {500 + $age - ($z >> 9)}]; set ok 1 } else { set sc [expr {50 + $age}] }
            }
        } else { set shoot 0 }
        if {$wp && $t != 13 && $t != 14} { set shoot 0 }
        lappend rects [list $id $x0 $y0 $x1 $y1 $z $shoot]
        if {$sc > $bsc} { set bsc $sc; set best $id; set fire $ok }
    }
    # 誘導弾: ロックがあれば連射する(作者の遊び方。500 発あり補給もある)。倒すのが遅いとボスの秘密兵器を何度も受ける
    set ln [m8 lock_n]
    if {!$::mq && !$prk && !$wp && $bsc < 1500 && $foes >= 1 && [tdiff $now $::vnext] < 0x8000} {
        if {$::vt < 0} { set ::vt $now }
        set vol [tdiff $now $::vt]
        set lk {}
        for {set i 0} {$i < $ln} {incr i} { lappend lk [m8 lock_id $i] }
        set nb -1; set nd 99999
        foreach id $fl {
            if {[lsearch $lk $id] >= 0} continue
            lassign $R($id) x0 y0 x1 y1
            set d [expr {abs(($x0+$x1)*2 - [m16 aim_x]) + abs(($y0+$y1)*2 - [m16 aim_y])}]
            if {$d < $nd} { set nd $d; set nb $id }
        }
        if {$ln >= 1 && ($bon || $nb < 0 || $ln >= 3 || $vol > 40)} {
            set ::mq $ln; set ::mt 0; set ::vt -1
            set ::vnext [expr {($now + 20) & 0xFFFF}]
        } elseif {$nb >= 0} { set best $nb; set fire 0 }
    } else { set ::vt -1 }
    if {$best != $::P(tid)} {
        # 狙う相手を替えたら少し間を置く(人の反応。巻き戻しのたびに揺らす)。急ぎ(敵弾・撃たれる直前のレーザー)は待たない
        set ::P(wait) [expr {$bsc >= 1500 ? int([trs_rnd] * 3) : 4 + int([trs_rnd] * 9)}]
        set ::P(jx) [expr {int([trs_rnd] * 5) - 2}]; set ::P(jy) [expr {int([trs_rnd] * 5) - 2}]
    }
    set ::P(tid) $best
    set ::P(blt) [expr {$best >= 0 && ([lindex $ot $best] == 13 || [lindex $ot $best] == 14)}]
    if {$wp} { set fire 1 }
    if {$wp && $best < 0} {
        # ボスの秘密兵器の爆弾・弾幕(1 発で落ちる): 弾はどれも最後に自機の少し前(game.c の shot_tx)へ集まり、画面のほぼ真ん中
        # (ブロック 32, 21 あたり)に来る。一番近い弾を追うと次々に振り回されて落とせないので、集まる所で待ち、重なった弾を撃つ。
        # 2 面の誘導弾(2 発で落ちる)は、集まってからでは間に合わないので追う
        set ::P(tx) [expr {128 + $::P(jx)}]; set ::P(ty) [expr {84 + $::P(jy)}]
    } elseif {$best >= 0} {
        lassign $R($best) x0 y0 x1 y1
        set ::P(tx) [expr {($x0+$x1)*2+2+$::P(jx)}]; set ::P(ty) [expr {($y0+$y1)*2+2+$::P(jy)}]
    } else {
        set ::P(tx) 128; set ::P(ty) 84; set fire 0
    }
    set ::P(fire) $fire
    set ::P(rects) $rects
    set ::P(t0) $now
    set ::P(bon) $bon; set ::P(wp) $wp
    # 機動の指示: 受付の残りが少なくなってから M(ぎりぎりで避ける)
    # 受付が続けて出たら(3 面の入りのレーザー 2 本など、ROLL! が切れずに出直す)、残りが増えたところで次の受付とみる
    if {$prk} {
        if {$prt > $::lastprt} { set ::prdone 0 }
        # ROLL!(1)はレーザーの直前に押す。LOOP!(2)は後ろの敵が受付の間も撃ってくるので、気づいたらすぐ押す(人の反応で 0.2〜0.3 秒)
        if {!$::prdone && ($prk == 2 ? $prt <= 106 : $prt < 20)} { set ::man 4; set ::mq 0; set ::prdone 1 }
    } else { set ::prdone 0 }
    set ::lastprt [expr {$prk ? $prt : 0}]
}

# 毎ティック: 押すキーの名前の並びを返す
proc on_frame {} {
    if {!$::P(on) || $::scene != 1} { set ::hold 0; set ::mq 0; set ::man 0; return {} }
    set ax [m16 aim_x]; set ay [m16 aim_y]
    set k8 0
    set tx [expr {min(max($::P(tx), 12), 244)}]; set ty [expr {min(max($::P(ty), 12), 148)}]
    if {$::P(wait)} { incr ::P(wait) -1 } else {
        set dx [expr {$tx - $ax}]; set dy [expr {$ty - $ay}]
        set md [expr {max(abs($dx), abs($dy))}]
        set dz [expr {$::P(tid) >= 0 || $::P(wp) ? 2 : 20}]
        set s [expr {$::hold + 1 >= 18 ? 6 : $::hold + 1 >= 6 ? 4 : 2}]
        if {$md > $dz} {
            if {$s > 2 && $md < $s * ($::P(blt) ? 1 : 4)} {
                set ::hold 0
            } else {
                set h [expr {max(3, $s / 2)}]
                if {$dx <= -$h} { set k8 [expr {$k8 | 0x10}] } elseif {$dx >= $h} { set k8 [expr {$k8 | 0x80}] }
                if {$dy <= -$h} { set k8 [expr {$k8 | 0x20}] } elseif {$dy >= $h} { set k8 [expr {$k8 | 0x40}] }
                if {$k8} { incr ::hold } else { set ::hold 0 }
            }
        } else { set ::hold 0 }
    }
    # バルカン: 照準の下の一番手前が撃ってよいもので、熱が上がりきっていないときだけ
    set heat [m8 g_heat]
    # ボス戦は秘密兵器に熱を残しておく(撃ち続けて冷ましている間に 13 発の爆弾が来ると、7 面ではライフ 7 が尽きた)。
    #   秘密兵器の間は過熱(22)の手前まで撃つ。誘導弾の連射(M)もやめて、バルカンに回す
    set hot [expr {$::P(wp) ? 21 : $::P(bon) ? 12 : 17}]
    if {$::P(wp)} { set ::mq 0 }
    if {$::cool} { if {$heat <= 3 || ($::P(wp) && $heat <= 12)} { set ::cool 0 } } elseif {$heat >= $hot} { set ::cool 1 }
    if {$::P(fire) && !$::cool && !$::mq} {
        set bx [expr {$ax >> 2}]; set by [expr {$ay >> 2}]
        set under {}; set uz 99999
        foreach r $::P(rects) {
            lassign $r id x0 y0 x1 y1 z shoot
            if {$bx + 1 >= $x0 && $bx < $x1 + 1 && $by + 1 >= $y0 && $by < $y1 + 1 && $z < $uz} { set uz $z; set under $r }
        }
        if {[llength $under] && [lindex $under 6]} { set k8 [expr {$k8 | 1}] }
        # 秘密兵器の弾は小さく速いので、重なるのを待たずに撃ち続ける(熱は hot で抑える)
        if {$::P(wp)} { set k8 [expr {$k8 | 1}] }
    }
    # M: 機動の指示に応える / 誘導弾を続けて撃つ(押して 2 ティック、離して 2 ティック)
    set m 0
    # 機動は M の押し始めで効くので、誘導弾の連射で押している途中なら 1 ティック離してから押す
    if {$::man} { set m [expr {$::man <= 3}]; incr ::man -1 } elseif {$::mq} {
        set m [expr {($::mt % 4) < 2}]
        if {($::mt % 4) == 3} { incr ::mq -1 }
        incr ::mt
    }
    set keys {}
    foreach {bit name} {0x01 SPACE 0x10 LEFT 0x20 UP 0x40 DOWN 0x80 RIGHT} { if {$k8 & $bit} { lappend keys $name } }
    if {$m} { lappend keys M }
    return $keys
}
