# ED4 Mod Manager

[English](#english) · [한국어](#한국어)

---

## English

A mod manager for **The Legend of Heroes IV: A Tear of Vermillion** (Korean DOS release, 영웅전설 4 주홍물방울).

Mods do not ship modified game files. Each mod is a folder with a `mod.toml` that says *what* to change and *where*. The manager reads your own vanilla game files, applies every enabled mod in order, and writes only the DAT files that change. **No game data is included in this repository.**

### Requirements

- Windows (the window uses tkinter; the command line works anywhere)
- Python **3.11 or later** (uses `tomllib`), with tkinter (included in the standard Windows installer)
- The game, unmodified: the Korean DOS version, in its most widely circulated release. The manager checks every DAT against built-in SHA-1 hashes and refuses to build from files that are not vanilla.

### Files

| File | Role |
|---|---|
| `ed4mm_gui.py` | The manager window |
| `ed4mm.py` | Core: reads mods, builds, installs, restores (also a command-line tool) |
| `ed4lib.py`, `ed4pack.py`, `ed4scene.py` | DAT archive, compression and scene-script libraries |

Created on first run, next to the scripts:

- `ed4mm_설정.json` — settings (folders, mod order, enabled mods, dialogue conflict choices)
- `ed4mm_원본백업\` — backup of your vanilla DAT files, plus `설치기록.json` (install log)

### Getting started

1. Put the five `.py` files in one folder.
2. Start the window:
   ```
   pythonw -X utf8 ed4mm_gui.py
   ```
   (`python -X utf8 ed4mm_gui.py` also works and shows a console.)
3. To switch the window to English, choose **English** in the **언어 / Language** box at the top right. The choice is saved.
4. Set three folders at the top:
   - **Game folder (ED4)** — the one that contains `DATA_A.DAT`
   - **Mods folder** — every subfolder with a `mod.toml` (or with modified DAT files) is one mod
   - **Backup folder** — default `ed4mm_원본백업` next to the scripts

The window itself is translated. Mod names and descriptions come from each mod, and detailed build messages from the core are still in Korean.

### Using it

- **Enable a mod**: click the ☐/☑ box in the **Use** column, or select the row and press Space.
- **Order**: **▲ Up** / **▼ Down** move the selected mod. Mods lower in the list are applied later.
- **Details**: click a mod to see its contents, required/conflicting mods, format check results and its README.
- **Check**: builds all enabled mods in memory and reports errors and conflicts. The game folder is not touched.
- **Apply to game**: builds and installs. Before the first install, the vanilla DAT files are copied to the backup folder; every later build starts from that backup, so you can change the mod list and apply again at any time. Close DOSBox first.
- **Restore**: copies the vanilla DAT files back from the backup.

Result tabs: **Results** shows errors, conflicts, warnings and completion. **Notes (no action needed)** lists notes that needed no action. Tick **Verbose** to also see info lines.

### When two mods change the same line

If two enabled mods rewrite the same line of dialogue, the build stops and a window asks which mod's version to use, one line at a time. The choice is saved in the settings file. Open **Dialogue conflicts…** to review or redo a choice.

Other overlaps (the same bytes patched differently, the same tile replaced twice, mods marked as conflicting, a missing required mod) are reported as errors, and nothing is installed.

### Mods made as modified DAT files

A mod folder may contain modified `DATA_*.DAT` files instead of (or alongside) a `mod.toml`. The manager compares them with vanilla, record by record, and turns the differences into patches, so DAT mods can be combined with each other and with `mod.toml` mods. Two DAT mods that change the same bytes in different ways are reported as a conflict.

### Saves

Mods that need their own story flags get them from a reserved range that the vanilla game never uses. The assignment is stored in `설치기록.json` and kept when a mod is turned off and on again, so the same mod always gets the same flags.

### Command line

```
python -X utf8 ed4mm.py check   <vanilla ED4 folder> <mod folder> [<mod folder>...]
python -X utf8 ed4mm.py build   <vanilla ED4 folder> <output folder> <mod folder>...
python -X utf8 ed4mm.py install    # apply using the folders, enabled mods and order in ed4mm_설정.json
python -X utf8 ed4mm.py restore    # put the vanilla DAT files back
```

### Planned

- **Engine patch compatibility**: the manager currently targets the vanilla game only. Support for patches that change the game engine, such as the Izuren patch, is planned for a later version.
- **Job Agency (알선소) requests**: restoring Job Agency requests from the original scenario is planned.

### Problems and feedback

If something goes wrong or you have a suggestion, any of these is fine:

- Open an issue or a pull request in this repository
- Post on the 영가트 갤러리 (the Korean Gagharv Trilogy community board)
- Leave a comment on the Nexus Mods page


---

## 한국어

**영웅전설 4 주홍물방울** (DOS 한국판) 모드 매니저입니다.

모드에는 고친 게임 파일이 들어 있지 않습니다. 모드는 폴더 하나와 `mod.toml` 하나로, 어디를 어떻게 바꾸는지만 적혀 있습니다. 매니저가 내 컴퓨터의 원본 게임 파일을 읽어 켜 둔 모드를 순서대로 적용하고, 바뀌는 DAT 파일만 씁니다. **이 저장소에는 게임 데이터가 없습니다.**

### 필요한 것

- Windows (창은 tkinter, 명령줄은 다른 OS에서도 됨)
- Python **3.11 이상** (`tomllib` 사용), tkinter (Windows 기본 설치에 들어 있음)
- 고치지 않은 게임: DOS 한국판 중 가장 널리 퍼진 판. DAT마다 SHA-1을 확인하고, 원본이 아니면 빌드하지 않습니다.

### 파일

| 파일 | 역할 |
|---|---|
| `ed4mm_gui.py` | 매니저 창 |
| `ed4mm.py` | 핵심: 모드 읽기·빌드·설치·되돌리기 (명령줄로도 씀) |
| `ed4lib.py`, `ed4pack.py`, `ed4scene.py` | DAT 묶음·압축·장면 스크립트 라이브러리 |

처음 실행하면 스크립트 옆에 생기는 것:

- `ed4mm_설정.json` — 설정 (폴더, 모드 순서, 켜 둔 모드, 대사 충돌 선택)
- `ed4mm_원본백업\` — 원본 DAT 백업과 `설치기록.json`

### 시작하기

1. `.py` 파일 다섯 개를 한 폴더에 둡니다.
2. 창을 엽니다.
   ```
   pythonw -X utf8 ed4mm_gui.py
   ```
   (`python -X utf8 ed4mm_gui.py`로 열면 콘솔 창도 같이 뜹니다.)
3. 화면 언어는 오른쪽 위 **언어 / Language**에서 한국어·English 중에 고릅니다. 고른 것은 저장됩니다.
4. 위쪽에서 폴더 세 개를 정합니다.
   - **게임 폴더 (ED4)** — `DATA_A.DAT`가 있는 폴더
   - **모드 폴더** — 이 아래에서 `mod.toml`(또는 고친 DAT 파일)이 있는 폴더 하나하나가 모드
   - **원본 백업 폴더** — 기본값은 스크립트 옆 `ed4mm_원본백업`

### 쓰는 법

- **모드 켜기**: **사용** 칸의 ☐/☑를 누르거나, 줄을 고르고 스페이스.
- **순서**: **▲ 위로** / **▼ 아래로**로 고른 모드를 옮깁니다. 아래쪽 모드가 나중에 적용됩니다.
- **자세히 보기**: 모드를 누르면 오른쪽에 내용, 필요한 모드·같이 못 쓰는 모드, 형식 검사 결과, README가 나옵니다.
- **검사**: 켜 둔 모드를 메모리에서 빌드해 오류·충돌만 보여 줍니다. 게임 폴더는 건드리지 않습니다.
- **게임에 적용**: 빌드해서 설치합니다. 처음 설치할 때 원본 DAT를 백업 폴더에 복사해 두고, 그 뒤 빌드는 늘 백업에서 시작하므로 모드 목록을 바꿔 언제든 다시 적용할 수 있습니다. DOSBox는 먼저 끄세요.
- **원래대로**: 백업해 둔 원본 DAT를 게임 폴더로 되돌립니다.

아래 탭: **결과**에는 오류·충돌·경고·완료가, **문제 없이 넘어간 것**에는 따로 손댈 필요 없는 알림이 나옵니다. **자세히**를 켜면 정보 줄도 보입니다.

### 두 모드가 같은 대사를 고칠 때

켜 둔 모드 둘이 같은 대사를 고치면 빌드를 멈추고, 대사마다 어느 모드 것을 쓸지 고르는 창이 뜹니다. 고른 것은 설정 파일에 저장됩니다. **대사 충돌 선택…**에서 저장된 선택을 보고 다시 고를 수 있습니다.

그 밖에 겹치는 경우(같은 바이트를 다르게 패치, 같은 타일을 두 번 교체, 같이 못 쓰는 모드, 필요한 모드 없음)는 오류로 알리고 설치하지 않습니다.

### 고친 DAT로 만든 모드

모드 폴더에 `mod.toml` 대신(또는 함께) 고친 `DATA_*.DAT`를 넣어도 됩니다. 매니저가 원본과 레코드별로 비교해 바뀐 부분을 패치로 바꾸므로, DAT 모드끼리도, `mod.toml` 모드와도 함께 쓸 수 있습니다. 두 DAT 모드가 같은 바이트를 다르게 고쳤으면 충돌로 알립니다.

### 세이브

자기 플래그가 필요한 모드에는 원본 게임이 쓰지 않는 구간의 플래그를 배정합니다. 배정 결과는 `설치기록.json`에 남고, 모드를 껐다 켜도 지우지 않으므로 같은 모드는 늘 같은 플래그를 받습니다.

### 명령줄

```
python -X utf8 ed4mm.py check   <원본 ED4 폴더> <모드 폴더> [<모드 폴더>...]
python -X utf8 ed4mm.py build   <원본 ED4 폴더> <출력 폴더> <모드 폴더>...
python -X utf8 ed4mm.py install    # ed4mm_설정.json의 폴더·켜 둔 모드·순서대로 게임에 적용
python -X utf8 ed4mm.py restore    # 원본 DAT로 되돌림
```

### 앞으로 넣을 것

- **엔진 패치와의 호환**: 지금은 원본 게임만 대상으로 합니다. 이즈렌 패치처럼 게임 엔진을 바꾸는 패치와의 호환은 나중에 넣을 예정입니다.
- **알선소 의뢰**: 원작 시나리오의 알선소 의뢰 복원을 넣을 예정입니다.

### 문제·건의

문제가 생기거나 건의할 것이 있으면 아래 중 편한 곳에 남겨 주세요.

- 이 저장소에 이슈(Issue)나 풀 리퀘스트(Pull Request)
- 영가트 갤러리에 글
- 넥서스 모드(Nexus Mods) 페이지에 댓글
