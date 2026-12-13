# 毎フレームの読み出し・場面・失敗の条件
#   場面は「モジュールの番号/場面」(g_mod / g_scene)。g_scene: 0 = タイトル 1 = ゲーム 2 = 継ぎ目 3 = 場面(映像)
set ::mod 0; set ::scene 0; set ::life 0; set ::was_life 0; set ::was_mod -1; set ::hits 0
proc on_read {} {
    set ::was_life $::life; set ::was_mod $::mod
    set ::mod   [rd8 [sym g_mod]]
    set ::scene [rd8 [sym g_scene]]
    set ::life  [rd8 [sym life]]
}
proc scene_now {} { return "$::mod/$::scene" }
array set ::STAGE_NAME {1 {The Town} 2 {The Harbor} 3 {The Canyon} 4 {The Cloud Sea} 5 {The Stratosphere} 6 {The Orbit} 21 {Deep Space}}
proc scene_name {sc} {
    lassign [split $sc /] m s
    if {$m == 0 && $s == 3} { return Opening }
    if {$m == 0} { return Title }
    if {$s == 1 && [info exists ::STAGE_NAME($m)]} { return "Stage [expr {$m == 21 ? 7 : $m}] / $::STAGE_NAME($m)" }
    if {$m >= 15 && $m <= 20} { return "Intermission [expr {$m - 14}]" }
    if {$m == 7} { return Ending }
    return $sc
}
# 失敗: ベストプレイ(ノーダメージではない)。被弾は受ける。ライフが LIFE_MIN を切ったときだけ巻き戻す(力尽きないように)
set ::LIFE_MIN [expr {[info exists ::ARG(life_min)] ? $::ARG(life_min) : 2}]
proc trs_failed {} {
    if {$::scene != 1 || $::mod != $::was_mod || $::life >= $::was_life} { return "" }
    incr ::hits
    trs_log [format "HIT #%d mod=%d life=%d clock=%02X retry=%d" $::hits $::mod $::life [rd8 [sym g_clock]] $::TRS(retry)]
    # 被弾はそのまま受ける(ベストプレイ。ノーダメージではない)。巻き戻すのは、ライフが LIFE_MIN を割って力尽きそうなときだけ
    if {$::life < $::LIFE_MIN} { return "life $::life" }
    return ""
}
