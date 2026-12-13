# 通し: MSX の起動画面 → タイトル → オープニング → 1〜7 面と間の映像 → エンディング → エンドロール → タイトルへ戻る。
# 無敵にしない。被弾してライフが少なくなったら巻き戻す(scenes.tcl の trs_failed)。
proc script_main {} {
    trs_chapter "MSX turbo R"
    trs_wait_until {[machine_info time] > 7 && $::mod == 0 && $::scene == 0} 30
    trs_chapter Title
    trs_hold_for 12                     ;# 曲を少し聴かせる。デモ(30 秒放置)と計器盤の説明には入らない
    trs_press SPACE 12
    trs_wait_until {$::scene != 0} 10
    trs_autoplay 1
    set cur ""
    set r23 -1; set r23t 0; set roll 0
    while 1 {
        set sc [scene_now]
        if {$sc ne $cur} {
            set cur $sc
            set nm [scene_name $sc]
            if {$nm ne $sc && $nm ne "Title"} { trs_chapter $nm }
            trs_log [format "STATE %s clock=%02X life=%d score=%d" $sc [rd8 [sym g_clock]] $::life [rd16 [sym g_score]]]
        }
        # エンドロール: 縦スクロール(R#23)が動き出したら始まり、3 秒止まったら終わり
        if {$::mod == 7} {
            set r [debug read {VDP regs} 23]
            if {$r != $r23} {
                if {!$roll && $r23 >= 0} { set roll 1; trs_autoplay 0; trs_chapter "Staff Roll" }
                set r23 $r; set r23t [machine_info time]
            } elseif {$roll && [machine_info time] - $r23t > 3} break
        }
        yield
    }
    trs_press SPACE 12                  ;# タイトルへ戻る
    trs_chapter "Back to Title"
    trs_hold_for 8
}
