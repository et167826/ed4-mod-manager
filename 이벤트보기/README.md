# 이벤트 보기 표 만들기

Lantern 의 이벤트 보기(`구4_엔진/lua/eventview.lua`)가 읽는 `구4_엔진/data/events/restore.tsv`·`original.tsv` 를 자동 진행에서 뽑는다.
장면 스크립트가 바뀌어 첫 대사나 플래그가 달라지면 다시 뽑는다(대사 글만 고친 것은 표가 글 키로 가리키므로 그대로 둠).

1. 엔진 `lua` 폴더 사본에 `capture.lua` 를 넣고 `main.lua` 끝에 한 줄을 더한다.
   `if engine.arg("bot-events") then require("capture").attach(G, engine.arg("bot-events")) end`
2. 자동 진행을 그 lua 로 돌린다(`임시/lantern/자동진행/run.py --lua 사본 --opt bot-events=events.txt`, 모드 켬·끔).
   엔딩은 `--from 35` 로 한 번 더 뽑아 대사 없는 장면까지 받는다. 의뢰는 의뢰마다 따로 돌린 `ev_<의뢰>_<장 1~3>.txt` 를 한 폴더에 모은다.
   자동 진행은 엔딩까지 꼭 거치는 곳만 지나므로, 안 들러도 되는 곳의 이벤트(명부의 영굴, 가든힐 촌장 등)는 빠진다.
   이런 것은 `explore.lua` 로 그때의 단계 세이브(`step_*.DAT`)에서 장면에 들어가 말을 걸거나 칸을 밟아 뽑는다(작업 줄 형식은 파일 머리).
3. `python -X utf8 gen.py restore 켬.txt 켬_엔딩.txt 켬_따로.txt --jobs 의뢰폴더`, `python -X utf8 gen.py original 끔.txt 끔_엔딩.txt 끔_따로.txt`.
   장은 게임의 플래그대로: 0x54 가 켜지면 중장, 0x53 이 켜지면 종장.
   메인 이벤트의 차례는 `main.tsv`(장, 장면, 첫 대사의 글 키). 제목은 따로 붙이지 않고 보기 화면이 장-장소 번호로 만든다.
4. `python -X utf8 check.py 시험폴더` 로 모든 이벤트를 창 없이 끝까지 돌려 본다. `--off` 모드 끔, `--party "1,5,-"` 일행 바꿈, `--only N` 하나의 대사까지.
   재현되지 않는 이벤트(다른 때의 우연에 달린 것)는 `skip.tsv` 에 적으면 gen.py 가 표에서 뺀다.
