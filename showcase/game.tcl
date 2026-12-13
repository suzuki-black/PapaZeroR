# PAPA ZERO の TurboRShowcase アダプタ(docs/録画ツール対応の依頼.md)。bin/trshow が trs_game の行を読む。
#   trshow run <このリポジトリ> fullplay --out <作業の場所>
trs_game name     PapaZero
trs_game machine  My_FS-A1ST_512K
trs_game rom      build/PapaZero.rom
trs_game romtype  ASCII8
trs_game build    make PYTHON=python3.14
trs_game syms     noi:build/engine.noi
trs_game frame    htimi

# 毎ティック(60 回 / 秒)に必ず通る割込みの入口 htimi は、名前に _ が無いので番地の表(syms.py)に載らない。ここで .noi から足す
apply {{} {
    set fh [open [file join $::TRS(game) build engine.noi] r]
    foreach line [split [read $fh] "\n"] { if {[regexp {^DEF htimi (0x[0-9A-Fa-f]+)} $line -> a]} { set ::SYM(htimi) $a } }
    close $fh
}}
