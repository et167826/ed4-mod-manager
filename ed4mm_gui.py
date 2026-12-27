#!/usr/bin/env python3
"""구4 모드 매니저 (창). 핵심 동작은 ed4mm.py.

- 왼쪽: 모드 목록 (☑ 사용 / 순서). 클릭하면 오른쪽에 설명·내용·형식 검사.
- 검사: 켜 둔 모드를 실제로 빌드해 보고 충돌·오류만 보여 줌 (게임 폴더는 안 건드림).
- 적용: 게임 폴더에 설치. 처음엔 바뀌는 DAT 의 바닐라 원본을 백업 폴더에 보관.
- 원래대로: 매니저가 바꾼 DAT 를 백업에서 되돌림.
- 화면 언어: 한국어 / English (설정 lang). 빌드 보고의 세부 메시지는 한국어 그대로.
설정은 이 파일 옆 ed4mm_설정.json.
"""
import os, sys, json, subprocess, threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ed4mm

HERE = os.path.dirname(os.path.abspath(__file__))
CONF = os.path.join(HERE, 'ed4mm_설정.json')
LEVEL_COLOR = {'오류': '#c62828', '충돌': '#d84315', '경고': '#9a6700', '알림': '#1565c0', '정보': '#555555', '완료': '#2e7d32'}
LANGS = (('ko', '한국어'), ('en', 'English'))

# 화면 글귀: 한국어 → 영어
EN = {
    '구4 모드 매니저': 'ED4 Mod Manager',
    '게임 폴더 (ED4)': 'Game folder (ED4)', '모드 폴더': 'Mods folder', '원본 백업 폴더': 'Backup folder', '찾기': 'Browse',
    '사용': 'Use', '모드': 'Mod', '버전': 'Version', '내용': 'Contents',
    '▲ 위로': '▲ Up', '▼ 아래로': '▼ Down', '새로 읽기': 'Reload', '아래쪽 모드가 나중에 적용됩니다': 'Mods lower in the list are applied later',
    '검사': 'Check', '게임에 적용': 'Apply to game', '원래대로': 'Restore',
    '자세히 (정보 줄도 보기)': 'Verbose (show info lines)', '대사 충돌 선택…': 'Dialogue conflicts…',
    '결과': 'Results', '문제 없이 넘어간 것': 'Notes (no action needed)',
    '오류': 'Error', '충돌': 'Conflict', '경고': 'Warning', '알림': 'Note', '정보': 'Info', '완료': 'Done',
    '%s: mod.toml 읽기 실패 — %s': '%s: could not read mod.toml — %s',
    '폴더': 'Folder', '만든 이': 'Author', '필요한 모드': 'Requires', '같이 못 쓰는 모드': 'Conflicts with',
    '• NPC %s — %s (%s)%s\n': '• NPC %s — %s (%s)%s\n',
    '두 번째부터 대신': 'replaces from the 2nd time', '조건이 맞으면 대신': 'replaces when the condition is met', '뒤': 'appended',
    ', 두 번째부터 다른 대사': ', different line from the 2nd time',
    '• 대사 덧붙이기 %s %s번 — "%s" %s%s\n': '• Line added %s #%s — "%s" %s%s\n',
    '• 대사 고침 %s — "%s"\n': '• Line edited %s — "%s"\n', '• 타일 %s\n': '• Tile %s\n', '형식 검사': 'Format check',
    '게임 폴더를 지정하세요 (DATA_A.DAT 가 있는 ED4 폴더)': 'Set the game folder (the ED4 folder that contains DATA_A.DAT)',
    '⚠ 바닐라 원본을 못 구한 파일: ': '⚠ No vanilla copy found for: ', '⚠ 설치 뒤 다른 것이 바꾼 파일: ': '⚠ Changed by something else after install: ',
    '게임 폴더를 먼저 지정하세요.': 'Set the game folder first.',
    'DOSBox가 실행 중입니다.\n게임이 켜진 채로 파일을 바꾸면 제대로 반영되지 않을 수 있습니다.\n그래도 적용할까요?':
        'DOSBox is running.\nChanging files while the game is running may not take effect properly.\nApply anyway?',
    '바닐라 원본이 없으면 빌드할 수 없습니다. 원본 DAT 를 백업 폴더에 넣거나 게임을 다시 설치하세요.':
        'Cannot build without the vanilla files. Put the original DATs in the backup folder or reinstall the game.',
    '적용': 'Applying', '%s 중… (모드 %d개)': '%s… (%d mods)', '검사 중': 'Checking',
    '빌드 중 예외: %r': 'Exception during build: %r', '없음': 'none',
    '오류가 있어 게임에 적용하지 않았습니다.': 'Not applied to the game because of errors.',
    '검사 실패: 위 오류를 고쳐야 적용할 수 있습니다.': 'Check failed: fix the errors above before applying.',
    '같은 대사를 여러 모드가 고쳤습니다 — 대사마다 어느 모드 것을 쓸지 고른 뒤 다시 검사·적용하세요.':
        'Several mods edit the same line — choose which mod to use for each line, then check or apply again.',
    '검사 통과. 바뀌는 파일: ': 'Check passed. Files to change: ', '설치 실패: %r': 'Install failed: %r',
    '게임에 적용했습니다. 바뀐 파일: %s': 'Applied to the game. Changed files: %s',
    '대사 충돌 — %s': 'Dialogue conflict — %s',
    '%s 의 같은 대사를 여러 모드가 고쳤습니다. 어느 모드 것을 쓸까요?': 'Several mods edit the same line in %s. Which one should be used?',
    '이 모드 것을 씀': 'Use this one', '나중에 (고르지 않음)': 'Later (do not choose)',
    '%s: %s 것을 쓰기로 저장': '%s: saved — using %s',
    '대사 충돌 선택': 'Dialogue conflicts',
    '저장된 선택이 없습니다. 검사에서 대사 충돌이 나오면 그때 고릅니다.': 'No saved choices. You will be asked when a check finds a dialogue conflict.',
    '다시 고르기': 'Choose again', '닫기': 'Close',
    '매니저가 바꾼 파일이 없습니다.': 'The manager has not changed any files.',
    'DOSBox가 실행 중입니다. 그래도 되돌릴까요?': 'DOSBox is running. Restore anyway?',
    '원래대로 되돌림: ': 'Restored: ', '언어': 'Language',
}


def load_conf():
    if os.path.exists(CONF):
        return json.load(open(CONF, encoding='utf-8'))
    return {}


def dosbox_running():
    try:
        out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq DOSBox.exe', '/NH'], capture_output=True, text=True,
                             creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
        return 'DOSBox.exe' in out
    except Exception:
        return False


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.conf = load_conf()
        self.lang = self.conf.get('lang', 'ko')
        self.geometry('1100x720')
        self.mods = []          # [Mod] 표시 순서
        self.enabled = set()    # mod.id
        self.busy = False
        self._ui()
        self.reload()

    def T(self, s):
        return EN.get(s, s) if self.lang == 'en' else s

    # ------------------------------------------------------------ 화면
    def _ui(self):
        T = self.T
        self.title(T('구4 모드 매니저'))
        top = ttk.Frame(self, padding=6)
        top.pack(fill='x')
        self.var_game = tk.StringVar(value=self.conf.get('game', ''))
        self.var_mods = tk.StringVar(value=self.conf.get('mods', ''))
        self.var_backup = tk.StringVar(value=self.conf.get('backup', os.path.join(HERE, 'ed4mm_원본백업')))
        for r, (label, var, cmd) in enumerate([('게임 폴더 (ED4)', self.var_game, self.pick_game),
                                               ('모드 폴더', self.var_mods, self.pick_mods),
                                               ('원본 백업 폴더', self.var_backup, self.pick_backup)]):
            ttk.Label(top, text=T(label), width=18).grid(row=r, column=0, sticky='w')
            ttk.Entry(top, textvariable=var).grid(row=r, column=1, sticky='ew', padx=4)
            ttk.Button(top, text=T('찾기'), command=cmd, width=8).grid(row=r, column=2)
        lang_box = ttk.Frame(top)
        lang_box.grid(row=0, column=3, sticky='e', padx=(12, 0))
        ttk.Label(lang_box, text='언어 / Language').pack(side='left')
        self.var_lang = tk.StringVar(value=dict(LANGS)[self.lang])
        cb = ttk.Combobox(lang_box, textvariable=self.var_lang, values=[n for _, n in LANGS], state='readonly', width=9)
        cb.pack(side='left', padx=4)
        cb.bind('<<ComboboxSelected>>', lambda e: self.set_lang(next(k for k, n in LANGS if n == self.var_lang.get())))
        top.columnconfigure(1, weight=1)
        self.var_status = tk.StringVar()
        ttk.Label(top, textvariable=self.var_status, foreground='#c62828').grid(row=3, column=0, columnspan=4, sticky='w', pady=(4, 0))

        mid = ttk.PanedWindow(self, orient='horizontal')
        mid.pack(fill='both', expand=True, padx=6)
        left = ttk.Frame(mid)
        mid.add(left, weight=3)
        self.tree = ttk.Treeview(left, columns=('use', 'name', 'ver', 'what'), show='headings', selectmode='browse')
        for c, t, w in (('use', '사용', 44), ('name', '모드', 220), ('ver', '버전', 60), ('what', '내용', 300)):
            self.tree.heading(c, text=T(t))
            self.tree.column(c, width=w, anchor='center' if c in ('use', 'ver') else 'w', stretch=(c == 'what'))
        self.tree.pack(fill='both', expand=True)
        self.tree.bind('<<TreeviewSelect>>', lambda e: self.show_detail())
        self.tree.bind('<Button-1>', self.on_click)
        self.tree.bind('<space>', lambda e: self.toggle(self.selected()))
        btns = ttk.Frame(left)
        btns.pack(fill='x', pady=4)
        ttk.Button(btns, text=T('▲ 위로'), command=lambda: self.move(-1)).pack(side='left')
        ttk.Button(btns, text=T('▼ 아래로'), command=lambda: self.move(1)).pack(side='left', padx=4)
        ttk.Button(btns, text=T('새로 읽기'), command=self.reload).pack(side='left')
        ttk.Label(btns, text=T('아래쪽 모드가 나중에 적용됩니다'), foreground='#777').pack(side='left', padx=8)

        right = ttk.Frame(mid)
        mid.add(right, weight=2)
        self.detail = tk.Text(right, wrap='word', height=10, font=('맑은 고딕', 10))
        self.detail.pack(fill='both', expand=True)
        self.detail.tag_config('h', font=('맑은 고딕', 12, 'bold'))
        for lv, col in LEVEL_COLOR.items():
            self.detail.tag_config(lv, foreground=col)

        bottom = ttk.Frame(self, padding=6)
        bottom.pack(fill='both')
        bar = ttk.Frame(bottom)
        bar.pack(fill='x')
        self.btn_check = ttk.Button(bar, text=T('검사'), command=lambda: self.run(install=False))
        self.btn_apply = ttk.Button(bar, text=T('게임에 적용'), command=lambda: self.run(install=True))
        self.btn_restore = ttk.Button(bar, text=T('원래대로'), command=self.restore)
        for b in (self.btn_check, self.btn_apply, self.btn_restore):
            b.pack(side='left', padx=(0, 6))
        self.var_info = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text=T('자세히 (정보 줄도 보기)'), variable=self.var_info).pack(side='left', padx=12)
        ttk.Button(bar, text=T('대사 충돌 선택…'), command=self.show_choices).pack(side='left', padx=12)
        # 결과 탭: 오류·충돌·경고·완료만 / 참고 탭: 문제 없이 넘어간 알림(·자세히면 정보) — 많이 보이면 불안해하므로 따로
        self.tabs = ttk.Notebook(bottom)
        self.tabs.pack(fill='both', expand=True, pady=(4, 0))
        self.log = tk.Text(self.tabs, height=12, wrap='word', font=('맑은 고딕', 9))
        self.log2 = tk.Text(self.tabs, height=12, wrap='word', font=('맑은 고딕', 9))
        self.tabs.add(self.log, text=T('결과'))
        self.tabs.add(self.log2, text=T('문제 없이 넘어간 것'))
        self.n_ref = 0
        for w in (self.log, self.log2):
            for lv, col in LEVEL_COLOR.items():
                w.tag_config(lv, foreground=col)

    def set_lang(self, lang):
        if lang == self.lang:
            return
        self.lang = lang
        self.conf['lang'] = lang
        self.save_conf()
        sel = self.selected()
        for w in self.winfo_children():
            w.destroy()
        self._ui()
        self.reload()
        if sel:
            self.refresh_tree(sel)

    # ------------------------------------------------------------ 설정
    def save_conf(self):
        self.conf.update(game=self.var_game.get(), mods=self.var_mods.get(), backup=self.var_backup.get(),
                         order=[m.id for m in self.mods], enabled=sorted(self.enabled), lang=self.lang)
        self.conf.pop('text_first', None)     # 옛 설정 (대사 충돌은 이제 대사마다 고름: text_choice)
        json.dump(self.conf, open(CONF, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)

    def pick(self, var):
        d = filedialog.askdirectory(initialdir=var.get() or None)
        if d:
            var.set(os.path.normpath(d))
            self.reload()

    def pick_game(self):
        self.pick(self.var_game)

    def pick_mods(self):
        self.pick(self.var_mods)

    def pick_backup(self):
        self.pick(self.var_backup)

    # ------------------------------------------------------------ 모드 목록
    def reload(self):
        found, bad = ed4mm.find_mods(self.var_mods.get())
        order = self.conf.get('order', [])
        rank = {i: n for n, i in enumerate(order)}
        found.sort(key=lambda m: (rank.get(m.id, len(order)), m.name))
        self.mods = found
        self.enabled = set(self.conf.get('enabled', [])) & {m.id for m in found}
        self.refresh_tree()
        self.clear_log()
        for d, e in bad:
            self.say('오류', '', self.T('%s: mod.toml 읽기 실패 — %s') % (d, e))
        self.update_status()
        self.save_conf()

    def refresh_tree(self, sel=None):
        self.tree.delete(*self.tree.get_children())
        for m in self.mods:
            self.tree.insert('', 'end', iid=m.id, values=('☑' if m.id in self.enabled else '☐', m.name, m.version, m.summary(self.lang)))
        if sel and self.tree.exists(sel):
            self.tree.selection_set(sel)
            self.tree.see(sel)

    def selected(self):
        s = self.tree.selection()
        return s[0] if s else None

    def on_click(self, e):
        if self.tree.identify_column(e.x) == '#1' and self.tree.identify_region(e.x, e.y) == 'cell':
            self.toggle(self.tree.identify_row(e.y))

    def toggle(self, mid):
        if not mid:
            return
        self.enabled ^= {mid}
        self.refresh_tree(mid)
        self.save_conf()

    def move(self, d):
        mid = self.selected()
        if not mid:
            return
        i = next(n for n, m in enumerate(self.mods) if m.id == mid)
        j = i + d
        if 0 <= j < len(self.mods):
            self.mods[i], self.mods[j] = self.mods[j], self.mods[i]
            self.refresh_tree(mid)
            self.save_conf()

    def show_detail(self):
        T = self.T
        mid = self.selected()
        m = next((m for m in self.mods if m.id == mid), None)
        self.detail.delete('1.0', 'end')
        if not m:
            return
        self.detail.insert('end', '%s  %s\n' % (m.name, m.version), 'h')
        self.detail.insert('end', 'id: %s%s\n%s: %s\n' % (m.id, ('   %s: %s' % (T('만든 이'), m.author)) if m.author else '', T('폴더'), m.folder))
        if m.requires:
            self.detail.insert('end', '%s: %s\n' % (T('필요한 모드'), ', '.join(m.requires)))
        if m.conflicts:
            self.detail.insert('end', '%s: %s\n' % (T('같이 못 쓰는 모드'), ', '.join(m.conflicts)))
        self.detail.insert('end', '\n')
        for n in m.npcs:
            cond = ' [%s]' % n['when'] if n.get('when') else ''
            self.detail.insert('end', T('• NPC %s — %s (%s)%s\n') % (n.get('name'), n.get('scene'), ','.join(map(str, n.get('pos', []))), cond))
        for n in m.talks:
            cs = n.get('when', '')
            cond = ' [%s]' % cs if cs else ''
            how = T({'repeat': '두 번째부터 대신', 'replace': '조건이 맞으면 대신'}.get(n.get('mode'), '뒤'))
            if n.get('pages_repeat'):
                how += T(', 두 번째부터 다른 대사')
            self.detail.insert('end', T('• 대사 덧붙이기 %s %s번 — "%s" %s%s\n') % (n.get('scene'), n.get('obj'), n.get('expect'), how, cond))
        for x in getattr(m, 'texts', []):
            sc = ', '.join(x.get('scenes', [x.get('scene', '?')]))
            self.detail.insert('end', T('• 대사 고침 %s — "%s"\n') % (sc, x.get('expect')))
        for t in m.tiles:
            self.detail.insert('end', T('• 타일 %s\n') % t.get('name'))
        msgs = m.validate()
        if msgs:
            self.detail.insert('end', '\n%s\n' % T('형식 검사'))
            for lv, msg in msgs:
                self.detail.insert('end', '[%s] %s\n' % (T(lv), msg), lv)
        if m.readme:
            self.detail.insert('end', '\n─── README ───\n' + m.readme)

    # ------------------------------------------------------------ 상태·로그
    def installer(self):
        return ed4mm.Installer(self.var_game.get(), self.var_backup.get())

    def update_status(self):
        g = self.var_game.get()
        if not g or not os.path.isfile(os.path.join(g, 'DATA_A.DAT')):
            self.var_status.set(self.T('게임 폴더를 지정하세요 (DATA_A.DAT 가 있는 ED4 폴더)'))
            return
        ins = self.installer()
        vs = ins.vanilla_status()
        bad = [ed4mm.dat_name(f) for f, s in vs.items() if s in ('modded', 'missing')]
        parts = []      # 문제가 있을 때만 보임 (설치된 모드 목록은 왼쪽 목록과 같아 뺌)
        if bad:
            parts.append(self.T('⚠ 바닐라 원본을 못 구한 파일: ') + ', '.join(bad))
        drift = ins.drift()
        if drift:
            parts.append(self.T('⚠ 설치 뒤 다른 것이 바꾼 파일: ') + ', '.join(drift))
        self.var_status.set('   '.join(parts))

    def say(self, lv, mod, msg):
        w = self.log2 if lv in ('알림', '정보') else self.log
        w.insert('end', '[%s] %s%s\n' % (self.T(lv), (mod + ': ') if mod else '', msg), lv)
        w.see('end')
        if w is self.log2:
            self.n_ref += 1
            self.tabs.tab(self.log2, text='%s (%d)' % (self.T('문제 없이 넘어간 것'), self.n_ref))

    def clear_log(self):
        for w in (self.log, self.log2):
            w.delete('1.0', 'end')
        self.n_ref = 0
        self.tabs.tab(self.log2, text=self.T('문제 없이 넘어간 것'))
        self.tabs.select(self.log)

    # ------------------------------------------------------------ 동작
    def active_mods(self):
        return [m for m in self.mods if m.id in self.enabled]

    def run(self, install):
        T = self.T
        if self.busy:
            return
        g = self.var_game.get()
        if not os.path.isfile(os.path.join(g, 'DATA_A.DAT')):
            messagebox.showerror(T('구4 모드 매니저'), T('게임 폴더를 먼저 지정하세요.'))
            return
        mods = self.active_mods()
        if install and dosbox_running():
            if not messagebox.askyesno(T('구4 모드 매니저'), T('DOSBox가 실행 중입니다.\n게임이 켜진 채로 파일을 바꾸면 제대로 반영되지 않을 수 있습니다.\n그래도 적용할까요?')):
                return
        ins = self.installer()
        src, problems = ins.prepare_vanilla(ed4mm.needed_files(mods))
        self.clear_log()
        if problems:
            for p in problems:
                self.say('오류', '', p)
            self.say('오류', '', T('바닐라 원본이 없으면 빌드할 수 없습니다. 원본 DAT 를 백업 폴더에 넣거나 게임을 다시 설치하세요.'))
            return
        self.busy = True
        for b in (self.btn_check, self.btn_apply, self.btn_restore):
            b.state(['disabled'])
        if self.lang == 'en':
            self.say('정보', '', T('%s 중… (모드 %d개)') % ('Applying' if install else 'Checking', len(mods)))
        else:
            self.say('정보', '', '%s 중… (모드 %d개)' % ('적용' if install else '검사', len(mods)))

        box = []

        def work():
            try:
                box.append((ed4mm.build(src, mods, self.conf.get('text_choice', {})), None))
            except Exception as e:
                box.append((None, e))

        def poll():   # tkinter 는 작업 스레드에서 부를 수 없으므로 주 스레드에서 끝났는지 확인
            if box:
                res, err = box[0]
                self.done(install, mods, res, err)
            else:
                self.after(100, poll)
        threading.Thread(target=work, daemon=True).start()
        self.after(100, poll)

    def done(self, install, mods, res, err):
        T = self.T
        self.busy = False
        for b in (self.btn_check, self.btn_apply, self.btn_restore):
            b.state(['!disabled'])
        if err:
            self.say('오류', '', T('빌드 중 예외: %r') % err)
            return
        dats, report, ok = res
        show_info = self.var_info.get()
        for lv, m, msg in report:
            if lv != '정보' or show_info:
                self.say(lv, m, msg)
        files = ', '.join(ed4mm.dat_name(f) for f in sorted(dats)) or T('없음')
        if not ok:
            self.say('오류', '', T('오류가 있어 게임에 적용하지 않았습니다.') if install else T('검사 실패: 위 오류를 고쳐야 적용할 수 있습니다.'))
            if ed4mm.LAST_TEXT_CONFLICTS:
                self.say('경고', '', T('같은 대사를 여러 모드가 고쳤습니다 — 대사마다 어느 모드 것을 쓸지 고른 뒤 다시 검사·적용하세요.'))
                self.ask_conflicts(list(ed4mm.LAST_TEXT_CONFLICTS))
            return
        if not install:
            self.say('완료', '', T('검사 통과. 바뀌는 파일: ') + files)
            return
        try:
            self.installer().install(dats, mods)
        except Exception as e:
            self.say('오류', '', T('설치 실패: %r') % e)
            return
        self.say('완료', '', T('게임에 적용했습니다. 바뀐 파일: %s') % files)
        self.update_status()

    # ------------------------------------------------------------ 대사 충돌 선택 (설정 text_choice = {"A#27@0x1a7": 모드 id})
    @staticmethod
    def _plain(t):
        """대사 바이트 글 → 읽기 좋게 (0f 시작·00 끝 빼고, 01 줄바꿈 / 02 쪽바꿈)."""
        return t.replace('\x0f', '').replace('\x00', '').replace('\x01', ' / ').replace('\x02', '  //  ').strip()

    def ask_conflicts(self, conflicts):
        """충돌마다 창을 띄워 어느 모드 대사를 쓸지 고르게 함. 고르면 설정에 저장."""
        T = self.T
        for c in conflicts:
            win = tk.Toplevel(self)
            win.title(T('대사 충돌 — %s') % c['cid'])
            win.transient(self)
            win.grab_set()
            ttk.Label(win, text=T('%s 의 같은 대사를 여러 모드가 고쳤습니다. 어느 모드 것을 쓸까요?') % c['scene'],
                      padding=8, font=('맑은 고딕', 10, 'bold')).pack(anchor='w')
            picked = {}
            for mid, name, txt in c['mods']:
                fr = ttk.LabelFrame(win, text=name, padding=6)
                fr.pack(fill='x', padx=8, pady=4)
                ttk.Label(fr, text=self._plain(txt), wraplength=640, justify='left').pack(anchor='w')
                ttk.Button(fr, text=T('이 모드 것을 씀'), command=lambda mid=mid: (picked.update(v=mid), win.destroy())).pack(anchor='e')
            ttk.Button(win, text=T('나중에 (고르지 않음)'), command=win.destroy).pack(pady=8)
            self.wait_window(win)
            if picked.get('v'):
                self.conf.setdefault('text_choice', {})[c['cid']] = picked['v']
                self.save_conf()
                self.say('완료', '', T('%s: %s 것을 쓰기로 저장') % (c['cid'], next(n for i, n, _ in c['mods'] if i == picked['v'])))

    def show_choices(self):
        """저장된 대사 충돌 선택 보기·지우기."""
        T = self.T
        ch = self.conf.get('text_choice', {})
        win = tk.Toplevel(self)
        win.title(T('대사 충돌 선택'))
        win.transient(self)
        if not ch:
            ttk.Label(win, text=T('저장된 선택이 없습니다. 검사에서 대사 충돌이 나오면 그때 고릅니다.'), padding=12).pack()
        names = {m.id: m.name for m in self.mods}
        for cid, mid in sorted(ch.items()):
            fr = ttk.Frame(win, padding=4)
            fr.pack(fill='x', padx=8)
            ttk.Label(fr, text='%s  →  %s' % (cid, names.get(mid, mid)), width=60).pack(side='left')

            def again(cid=cid):
                self.conf.get('text_choice', {}).pop(cid, None)
                self.save_conf()
                win.destroy()
                self.run(install=False)      # 바로 검사 → 충돌 창이 떠서 다시 고름
            ttk.Button(fr, text=T('다시 고르기'), command=again).pack(side='left')
        ttk.Button(win, text=T('닫기'), command=win.destroy).pack(pady=8)

    def restore(self):
        T = self.T
        if self.busy:
            return
        ins = self.installer()
        if not ins.state()['installed']:
            messagebox.showinfo(T('구4 모드 매니저'), T('매니저가 바꾼 파일이 없습니다.'))
            return
        if dosbox_running() and not messagebox.askyesno(T('구4 모드 매니저'), T('DOSBox가 실행 중입니다. 그래도 되돌릴까요?')):
            return
        done = ins.restore()
        self.clear_log()
        self.say('완료', '', T('원래대로 되돌림: ') + ', '.join(done))
        self.update_status()


if __name__ == '__main__':
    App().mainloop()
