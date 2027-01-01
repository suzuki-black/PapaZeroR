#!/bin/sh
# 作り置きの映像(data/film/*.vid・*.h)を作り直す。numpy と Pillow の入った Python が要る。リポジトリの一番上で動かす。
#   PYTHON=python3 sh tools/film_make.sh <作業用のフォルダ> [場面…]      場面 = opening seam1〜seam6 ending(省くと全部)
# 絵を描く(film_hd.py・film_scenes.py) → 16 色・15fps の SCREEN 3 の映像にする(film_vid.py)。1 場面に 1〜2 分
# 数字は順に lam(大きいほど小さく粗い)・ちらつきの重さ・動く物の重さ。「カット:番号=RGB」は、そのカットで必ず持つ色(機体の色など)
set -e
PY=${PYTHON:-python3}; W=$1; shift
[ $# -gt 0 ] || set -- opening seam1 seam2 seam3 seam4 seam5 seam6 ending
for k in "$@"; do
	t=film_scenes
	case $k in
	opening) a="0.018 1 4 6=367 3=711 cut ord 2:7=314 2:8=223 2:9=111 3:7=314 3:8=223 3:9=111 4:9=554 4:10=443 4:11=111 5:5=162 5:7=333 5:8=111 6:9=443 6:10=554" ;;
	seam1) t=film_hd; a="0.03 0.7 4 3=711 cut ord 0:9=554 0:10=443 0:11=544 1:7=314 1:8=223" ;;
	seam2) t=film_hd; a="0.03 0.7 4 5=251 3=711 cut ord 7=314 8=223" ;;
	seam3) a="0.025 0.9 4 5=251 3=711 cut ord 0:7=314 0:8=223" ;;
	seam4) a="0.02 0.9 4 6=367 3=711 cut ord 0:7=314 0:8=223 1:9=555 2:9=555" ;;
	seam5 | seam6) a="0.05 1.2 4 3=711 cut ord 9=555" ;;
	ending) a="0.02 0.9 4 3=711 cut ord 1:9=554 1:10=433 1:11=544" ;;
	*) echo "場面の名前が違う: $k"; exit 1 ;;
	esac
	mkdir -p "$W/$k"
	"$PY" tools/$t.py $k "$W/$k" 4
	"$PY" tools/film_vid.py "$W/$k" 4 data/film/$k.vid data/film/$k.h $a
done
