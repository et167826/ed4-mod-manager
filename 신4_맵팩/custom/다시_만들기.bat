@echo off
chcp 65001 >nul
rem 그림판으로 고친 D_6.png 를 팩에 넣는다. 결과는 D:\영웅전설 관련\임시\lantern\custom_build 에 생긴다.
rem 다 되면 그 폴더의 deco\D_6_192.bin 과 tiles\t013.png 를 게임 maps4 폴더의 같은 자리에 덮어쓴다.
cd /d "%~dp0.."
python -X utf8 make_map_pack.py "D:\영웅전설 관련\게임\백업\ED4_230725_원본_20261205\ED4" "D:\두기런처\Games\ED4_XP\LIB" "D:\영웅전설 관련\임시\lantern\custom_build" --exclude C#0,C#1,C#2
python -X utf8 custom_template.py "D:\영웅전설 관련\게임\백업\ED4_230725_원본_20261205\ED4" "D:\두기런처\Games\ED4_XP\LIB" "D:\영웅전설 관련\임시\lantern\custom_build" D#0 62 24 72 40
echo.
echo 끝. D:\영웅전설 관련\임시\lantern\custom_build 의 deco\D_6_192.bin, tiles\t013.png 를 maps4 에 복사하세요.
pause
