"""
BMS Lamp Tracker - メインウィンドウ
起動: python main.py
exe 化: pyinstaller --onefile --windowed main.py
"""

import logging
import re
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

import db
import settings as _settings
import table_loader
from config import CLEAR_TYPES, SCORE_MODE_LABELS, OPTION_LABELS

logger = logging.getLogger(__name__)

# ---- カラーパレット（ダークテーマ）----
BG         = "#1e1e2e"
FG         = "#cdd6f4"
TREE_BG    = "#181825"
SEL_BG     = "#45475a"
SEL_FG     = "#ffffff"
HEADER_BG  = "#313244"
HEADER_FG  = "#cdd6f4"
ENTRY_BG   = "#2a2a3e"
MUTED      = "#6c7086"
ACCENT     = "#89b4fa"
SUBHDR_BG  = "#252538"


# ---- ヘルパー ----

def _clear_label(n: int) -> str:
    return CLEAR_TYPES.get(n, {}).get("label", f"clear={n}")

def _clear_short(n: int) -> str:
    return CLEAR_TYPES.get(n, {}).get("short", str(n))

def _mode_label(n: int) -> str:
    return SCORE_MODE_LABELS.get(n, f"mode{n}")

def _option_label(n: int) -> str:
    return OPTION_LABELS.get(n, f"opt{n}")

def _level_str(level) -> str:
    try:
        lv = int(level)
        return f"☆{lv}" if lv > 0 else ""
    except (TypeError, ValueError):
        return ""

def _bpm_str(minbpm, maxbpm) -> str:
    mn, mx = int(minbpm or 0), int(maxbpm or 0)
    if mn and mx and mn != mx:
        return f"BPM {mn}-{mx}"
    return f"BPM {mx}" if mx else "BPM ---"

def _fmt_dt(dt: datetime | None, fmt="%Y-%m-%d %H:%M") -> str:
    return dt.strftime(fmt) if dt else "---"


# ============================================================
#  詳細ウィンドウ
# ============================================================

class DetailWindow(tk.Toplevel):
    def __init__(self, parent: tk.Tk, song: dict):
        super().__init__(parent)
        self._song = song
        title_text = song["title"] + (f"  {song['subtitle']}" if song["subtitle"] else "")
        self.title(f"詳細: {title_text[:60]}")
        self.geometry("960x680")
        self.configure(bg=BG)
        self.resizable(True, True)
        self._build()
        self.focus_set()

    def _build(self):
        s = self._song
        title_text = s["title"] + (f"  {s['subtitle']}" if s["subtitle"] else "")

        # --- ヘッダー（曲情報）---
        hdr = tk.Frame(self, bg=HEADER_BG, padx=14, pady=10)
        hdr.pack(fill="x")

        tk.Label(hdr, text=title_text, bg=HEADER_BG, fg=FG,
                 font=("Yu Gothic UI", 13, "bold"),
                 anchor="w", wraplength=900, justify="left").pack(anchor="w")

        meta = (f"{s['artist']}   |   "
                f"{_bpm_str(s['minbpm'], s['maxbpm'])}   |   "
                f"{s['maxscore'] // 2} notes   |   "
                f"{_mode_label(s['mode'])}   "
                f"{_level_str(s.get('level', 0))}")
        tk.Label(hdr, text=meta, bg=HEADER_BG, fg=MUTED,
                 font=("Yu Gothic UI", 9), anchor="w").pack(anchor="w", pady=(3, 0))

        # --- ベスト情報ストリップ ---
        best = tk.Frame(self, bg=SUBHDR_BG, padx=14, pady=8)
        best.pack(fill="x")

        clear_n = s["clear"]
        ct = CLEAR_TYPES.get(clear_n, CLEAR_TYPES[0])
        tk.Label(best, text=f"  {_clear_label(clear_n)}  ",
                 bg=ct["badge_bg"], fg=ct["badge_fg"],
                 font=("Yu Gothic UI", 10, "bold"), padx=4, pady=2).pack(side="left", padx=(0, 12))

        score_text = f"{s['exscore']} / {s['maxscore']}"
        if s["maxscore"] > 0:
            score_text += f"   ({s['score_pct']:.2f}%)"
        tk.Label(best, text=score_text, bg=SUBHDR_BG, fg=FG,
                 font=("Yu Gothic UI", 10)).pack(side="left", padx=6)

        tk.Label(best, text=f"MinBP: {s['minbp']}", bg=SUBHDR_BG, fg=FG,
                 font=("Yu Gothic UI", 10)).pack(side="left", padx=10)

        tk.Label(best, text=f"PC: {s['playcount']}  CC: {s['clearcount']}",
                 bg=SUBHDR_BG, fg=MUTED, font=("Yu Gothic UI", 9)).pack(side="left", padx=10)

        opt_text = _option_label(s.get("option", 0))
        tk.Label(best, text=f"ベスト配置: {opt_text}", bg=SUBHDR_BG, fg=MUTED,
                 font=("Yu Gothic UI", 9)).pack(side="left", padx=10)

        # --- タブ ---
        nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        self._build_lamp_tab(nb)
        self._build_playlog_tab(nb)

    # -- ランプ取得遍歴タブ --
    def _build_lamp_tab(self, nb: ttk.Notebook):
        frame = tk.Frame(nb, bg=BG)
        nb.add(frame, text="  ランプ取得遍歴  ")

        cols    = ("date", "change", "score", "pct", "bp", "combo")
        headers = ("日時",  "ランプ変化",   "スコア", "スコア%", "MinBP", "MaxCombo")
        widths  = (170,    280,            90,       70,        65,      80)

        tv, _ = self._make_tree(frame, cols, headers, widths,
                                anchor_map={"change": "w"})

        s = self._song
        hist = db.get_lamp_history(s["sha256"], s["mode"])

        if not hist:
            tv.insert("", "end", values=("(履歴なし)", "", "", "", "", ""))
            return

        for h in hist:
            old_n, new_n = h["oldclear"], h["clear"]
            change = f"{_clear_short(old_n)}  →  {_clear_short(new_n)}"
            pct = (f"{h['score'] / s['maxscore'] * 100:.2f}%"
                   if s["maxscore"] > 0 else "---")
            tv.insert("", "end",
                      values=(_fmt_dt(h["date"]), change,
                               h["score"], pct, h["minbp"], h["combo"]),
                      tags=(f"cl{new_n}",))

    # -- プレイ詳細ログタブ --
    def _build_playlog_tab(self, nb: ttk.Notebook):
        frame = tk.Frame(nb, bg=BG)
        nb.add(frame, text="  プレイ詳細ログ  ")

        cols    = ("date",  "lamp",   "score",  "pct",    "bp",    "combo", "pg",   "gr",   "gd",   "bd",  "ms",  "option")
        headers = ("日時",   "ランプ", "スコア", "スコア%", "MinBP", "Combo","PG",   "GR",   "GD",   "BD",  "MS",  "配置")
        widths  = (160,     75,       80,       65,        55,      65,     55,     55,     55,     55,    55,    90)

        tv, _ = self._make_tree(frame, cols, headers, widths)
        tv.tag_configure("lamp_up", font=("Yu Gothic UI", 9, "bold"))

        s = self._song
        plays = db.get_play_log(s["sha256"], s["mode"])

        if not plays:
            tv.insert("", "end", values=("(ログなし)",) + ("",) * 11)
            return

        for p in plays:
            pct = (f"{p['score'] / s['maxscore'] * 100:.2f}%"
                   if s["maxscore"] > 0 and p["score"] > 0 else "---")
            d = p.get("detail")
            if d:
                pg  = d.get("epg", 0) + d.get("lpg", 0)
                gr  = d.get("egr", 0) + d.get("lgr", 0)
                gd  = d.get("egd", 0) + d.get("lgd", 0)
                bd  = d.get("ebd", 0) + d.get("lbd", 0)
                ms  = d.get("ems", 0) + d.get("lms", 0)
                opt = _option_label(d.get("option") or 0)
            else:
                pg = gr = gd = bd = ms = ""
                opt = ""

            tags = [f"cl{p['clear']}"]
            if p["is_lamp_up"]:
                tags.append("lamp_up")

            tv.insert("", "end",
                      values=(_fmt_dt(p["date"]), _clear_short(p["clear"]),
                               p["score"], pct, p["minbp"], p["combo"],
                               pg, gr, gd, bd, ms, opt),
                      tags=tuple(tags))

    # -- Treeview ユーティリティ --
    def _make_tree(self, parent, cols, headers, widths,
                   anchor_map: dict | None = None) -> tuple[ttk.Treeview, ttk.Scrollbar]:
        anchor_map = anchor_map or {}
        frame = tk.Frame(parent, bg=BG)
        frame.pack(fill="both", expand=True)

        tv = ttk.Treeview(frame, columns=cols, show="headings")
        for col, hdr, w in zip(cols, headers, widths):
            anc = anchor_map.get(col, "center")
            tv.heading(col, text=hdr)
            tv.column(col, width=w, minwidth=30, anchor=anc)

        ysb = ttk.Scrollbar(frame, orient="vertical", command=tv.yview)
        xsb = ttk.Scrollbar(frame, orient="horizontal", command=tv.xview)
        tv.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)

        ysb.pack(side="right", fill="y")
        xsb.pack(side="bottom", fill="x")
        tv.pack(side="left", fill="both", expand=True)

        for n, ct in CLEAR_TYPES.items():
            tv.tag_configure(f"cl{n}",
                              background=ct["row_bg"], foreground=ct["row_fg"])
        return tv, ysb


# ============================================================
#  メインウィンドウ
# ============================================================

class App(tk.Tk):

    # ── 列定義 ──────────────────────────────────────────────
    _COLS    = ("title", "artist", "level", "mode", "lamp",
                "score", "pct", "bp", "pc", "table", "lastplay")
    _HEADERS = ("タイトル", "アーティスト", "レベル", "モード",
                "ランプ", "スコア", "スコア%", "MinBP", "PC", "難易度表", "最終プレイ")
    _WIDTHS  = (280, 160, 55, 50, 80, 110, 65, 55, 40, 100, 130)
    _ANCHORS = ("w", "w", "c", "c", "c", "c", "c", "c", "c", "c", "c")

    def __init__(self):
        super().__init__()
        self.title("BMS Lamp Tracker")
        self.geometry("1440x840")
        self.configure(bg=BG)

        self._all_data:          list[dict] = []
        self._table_data:        dict       = {}
        self._visible_table_data: dict      = {}
        self._table_index:       dict       = {}  # {name: {symbol, levels:{level:[sha256]}}}
        self._history_data: list[dict] = []
        self._sort_col:     str        = "lamp"
        self._sort_rev:     bool       = True
        self._filter_job:   str | None = None
        self._open_details: dict[str, DetailWindow] = {}
        # グラフタブ用
        self._graph_table_var:      tk.StringVar | None     = None
        self._graph_date_var:       tk.StringVar | None     = None
        self._graph_canvas:         tk.Canvas    | None     = None
        self._graph_table_cb:       ttk.Combobox | None     = None
        self._graph_level_data:     dict         | None     = None
        self._graph_symbol:         str                     = ""
        self._graph_table_name_str: str                     = ""
        self._graph_date_str:       str                     = ""
        self._graph_lamp_map:       dict                    = {}
        self._graph_row_bounds:     list                    = []
        self._graph_configure_job:  str          | None     = None
        self._graph_detail_label:   tk.Label     | None     = None
        self._graph_detail_tree:    ttk.Treeview | None     = None

        self._apply_theme()
        self._build_ui()
        self.after(100, self._load_data)

    # ── テーマ設定 ──────────────────────────────────────────
    def _apply_theme(self):
        s = ttk.Style(self)
        s.theme_use("clam")

        s.configure(".", background=BG, foreground=FG,
                    font=("Yu Gothic UI", 9))
        s.configure("TFrame",  background=BG)
        s.configure("TLabel",  background=BG, foreground=FG)
        s.configure("TButton", background=ENTRY_BG, foreground=FG,
                    relief="flat", padding=4)
        s.map("TButton", background=[("active", SEL_BG)])

        s.configure("TEntry",
                    fieldbackground=ENTRY_BG, foreground=FG,
                    insertcolor=FG, bordercolor=MUTED, relief="flat")
        s.configure("TCombobox",
                    fieldbackground=ENTRY_BG, foreground=FG,
                    selectbackground=SEL_BG, selectforeground=FG,
                    arrowcolor=FG)
        s.map("TCombobox",
              fieldbackground=[("readonly", ENTRY_BG)],
              foreground=[("readonly", FG)])

        s.configure("Treeview",
                    background=TREE_BG, foreground=FG,
                    fieldbackground=TREE_BG, rowheight=22,
                    borderwidth=0, relief="flat")
        s.configure("Treeview.Heading",
                    background=HEADER_BG, foreground=HEADER_FG,
                    relief="flat", padding=4)
        s.map("Treeview",
              background=[("selected", SEL_BG)],
              foreground=[("selected", SEL_FG)])
        s.map("Treeview.Heading",
              background=[("active", SEL_BG)])

        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab",
                    background=ENTRY_BG, foreground=FG, padding=[10, 4])
        s.map("TNotebook.Tab",
              background=[("selected", SEL_BG), ("active", HEADER_BG)],
              foreground=[("selected", "#ffffff")])

        s.configure("TScrollbar",
                    background=ENTRY_BG, troughcolor=TREE_BG,
                    arrowcolor=MUTED, borderwidth=0)

        # Combobox ドロップダウン色
        self.option_add("*TCombobox*Listbox.background",       ENTRY_BG)
        self.option_add("*TCombobox*Listbox.foreground",       FG)
        self.option_add("*TCombobox*Listbox.selectBackground", SEL_BG)
        self.option_add("*TCombobox*Listbox.selectForeground", SEL_FG)

    # ── UI 構築 ─────────────────────────────────────────────
    def _build_ui(self):
        # ツールバー
        toolbar = tk.Frame(self, bg=HEADER_BG, pady=7)
        toolbar.pack(fill="x")

        tk.Label(toolbar, text="BMS Lamp Tracker",
                 bg=HEADER_BG, fg=ACCENT,
                 font=("Yu Gothic UI", 12, "bold")).pack(side="left", padx=12)

        # 検索
        tk.Label(toolbar, text="検索:", bg=HEADER_BG, fg=FG).pack(side="left", padx=(20, 2))
        self._search_var = tk.StringVar()
        self._search_var.trace_add("write", lambda *_: self._debounce_filter())
        ttk.Entry(toolbar, textvariable=self._search_var, width=22).pack(side="left", padx=2)

        # モードフィルタ
        tk.Label(toolbar, text="モード:", bg=HEADER_BG, fg=FG).pack(side="left", padx=(14, 2))
        self._mode_var = tk.StringVar(value="全て")
        self._mode_cb = ttk.Combobox(toolbar, textvariable=self._mode_var,
                                      width=10, state="readonly")
        self._mode_cb.pack(side="left", padx=2)
        self._mode_cb.bind("<<ComboboxSelected>>", lambda _: self._apply_filters())

        # ランプフィルタ
        tk.Label(toolbar, text="ランプ:", bg=HEADER_BG, fg=FG).pack(side="left", padx=(14, 2))
        lamp_options = ["全て"] + [f"{ct['short']}({n})" for n, ct in CLEAR_TYPES.items()]
        self._lamp_var = tk.StringVar(value="全て")
        lamp_cb = ttk.Combobox(toolbar, textvariable=self._lamp_var,
                                values=lamp_options, width=12, state="readonly")
        lamp_cb.pack(side="left", padx=2)
        lamp_cb.bind("<<ComboboxSelected>>", lambda _: self._apply_filters())

        # 再読込 / 設定 / 難易度表更新
        ttk.Button(toolbar, text="↻ 再読込",
                   command=self._load_data).pack(side="left", padx=(20, 4))
        ttk.Button(toolbar, text="⚙ 設定",
                   command=self._open_settings).pack(side="left", padx=4)
        ttk.Button(toolbar, text="難易度表更新",
                   command=self._reload_tables).pack(side="left", padx=(12, 4))
        self._table_status_var = tk.StringVar(value="難易度表: 未読込")
        tk.Label(toolbar, textvariable=self._table_status_var,
                 bg=HEADER_BG, fg=MUTED,
                 font=("Yu Gothic UI", 8)).pack(side="left", padx=2)

        # ステータスバー
        self._status_var = tk.StringVar(value="読み込み中...")
        status = tk.Frame(self, bg=HEADER_BG, pady=3)
        status.pack(fill="x", side="bottom")
        tk.Label(status, textvariable=self._status_var,
                 bg=HEADER_BG, fg=MUTED,
                 font=("Yu Gothic UI", 9), anchor="w").pack(side="left", padx=10)

        # ── メインノートブック ──
        self._nb = ttk.Notebook(self)
        self._nb.pack(fill="both", expand=True, padx=2, pady=2)
        self._nb.bind("<<NotebookTabChanged>>", lambda _: self._dispatch_filter())

        # Tab 1: 曲一覧
        tab_songs = tk.Frame(self._nb, bg=BG)
        self._nb.add(tab_songs, text="  曲一覧  ")
        tree_frame = tab_songs

        self._tree = ttk.Treeview(tree_frame, columns=self._COLS,
                                    show="headings", selectmode="browse")
        for col, hdr, w, anc in zip(self._COLS, self._HEADERS,
                                      self._WIDTHS, self._ANCHORS):
            self._tree.heading(col, text=hdr,
                               command=lambda c=col: self._sort_by(c))
            self._tree.column(col, width=w, minwidth=30, anchor=anc,
                               stretch=(col == "title"))

        ysb = ttk.Scrollbar(tree_frame, orient="vertical",   command=self._tree.yview)
        xsb = ttk.Scrollbar(tree_frame, orient="horizontal", command=self._tree.xview)
        self._tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        ysb.pack(side="right",  fill="y")
        xsb.pack(side="bottom", fill="x")
        self._tree.pack(side="left", fill="both", expand=True)

        # ランプ色タグ
        for n, ct in CLEAR_TYPES.items():
            self._tree.tag_configure(f"cl{n}",
                                      background=ct["row_bg"],
                                      foreground=ct["row_fg"])

        self._tree.bind("<Double-1>", self._on_open_detail)
        self._tree.bind("<Return>",   self._on_open_detail)

        # Tab 2: 更新履歴
        tab_history = tk.Frame(self._nb, bg=BG)
        self._nb.add(tab_history, text="  更新履歴  ")
        self._build_history_tab(tab_history)

        # Tab 3: ランプグラフ
        tab_graph = tk.Frame(self._nb, bg=BG)
        self._nb.add(tab_graph, text="  ランプグラフ  ")
        self._build_graph_tab(tab_graph)

    # ── 設定ダイアログ ─────────────────────────────────────
    def _open_settings(self):
        known: set[str] = set()
        for entries in self._table_data.values():
            for e in entries:
                known.add(e["table_name"])
        known_tables = sorted(known)

        def _on_save():
            _settings.reload()
            self._load_data()
            self._apply_table_visibility()

        SettingsDialog(self, known_tables=known_tables, on_save=_on_save)

    # ── データ読込 ──────────────────────────────────────────
    def _load_data(self):
        logger.info("_load_data called")
        self._status_var.set("データ読み込み中...")
        self.update_idletasks()
        try:
            self._all_data = db.get_all_scores()
            logger.info("loaded %d scores", len(self._all_data))

            # mode フィルタをデータから動的生成
            modes = sorted(set(d["mode"] for d in self._all_data))
            mode_opts = ["全て"] + [f"{_mode_label(m)}({m})" for m in modes]
            self._mode_cb["values"] = mode_opts
            self._mode_var.set("全て")

            self._apply_filters()

            # 更新履歴を読み込む
            self._history_data = db.get_all_lamp_updates()
            self._populate_history(self._history_data)

            # 難易度表（初回のみ自動ロード）
            if not self._table_data:
                self._start_table_load()

        except Exception as e:
            import traceback; traceback.print_exc()
            logger.error("_load_data error: %s", e, exc_info=True)
            self._status_var.set(f"エラー: {e}")
            messagebox.showerror("読み込みエラー",
                                 f"データの読み込みに失敗しました。\n\n{e}")

    # ── フィルタ & ソート ──────────────────────────────────
    def _debounce_filter(self):
        if self._filter_job:
            self.after_cancel(self._filter_job)
        self._filter_job = self.after(280, self._dispatch_filter)

    def _dispatch_filter(self):
        try:
            current_tab = self._nb.index(self._nb.select())
        except Exception:
            current_tab = 0
        if current_tab == 1:
            self._apply_history_filter()
        else:
            self._apply_filters()

    def _apply_history_filter(self):
        search = self._search_var.get().lower().strip()
        if not search:
            self._populate_history(self._history_data)
            return
        data = [d for d in self._history_data
                if search in (d.get("title") or "").lower()
                or search in d["sha256"].lower()]
        self._populate_history(data)

    def _apply_filters(self):
        search    = self._search_var.get().lower().strip()
        mode_sel  = self._mode_var.get()
        lamp_sel  = self._lamp_var.get()

        mode_filter: int | None = None
        if mode_sel != "全て":
            try:
                mode_filter = int(mode_sel.rsplit("(", 1)[-1].rstrip(")"))
            except ValueError:
                pass

        lamp_filter: int | None = None
        if lamp_sel != "全て":
            try:
                lamp_filter = int(lamp_sel.rsplit("(", 1)[-1].rstrip(")"))
            except ValueError:
                pass

        # 曲名・アーティスト両方が空の行は除外
        data = [d for d in self._all_data
                if d["title"].strip() or d["artist"].strip()]
        if mode_filter is not None:
            data = [d for d in data if d["mode"] == mode_filter]
        if lamp_filter is not None:
            data = [d for d in data if d["clear"] == lamp_filter]
        if search:
            data = [d for d in data
                    if search in d["title"].lower()
                    or search in d["artist"].lower()
                    or search in d["subtitle"].lower()]

        self._populate_tree(data)
        self._update_status(data)

    def _sort_by(self, col: str):
        if self._sort_col == col:
            self._sort_rev = not self._sort_rev
        else:
            self._sort_col = col
            self._sort_rev = True
        self._refresh_headings()
        self._apply_filters()

    def _refresh_headings(self):
        arrow = " ▼" if self._sort_rev else " ▲"
        for col, hdr in zip(self._COLS, self._HEADERS):
            ind = arrow if col == self._sort_col else ""
            self._tree.heading(col, text=hdr + ind)

    def _sort_key(self, col: str):
        def key(d: dict):
            match col:
                case "title":    return d["title"].lower()
                case "artist":   return d["artist"].lower()
                case "level":    return d.get("level") or 0
                case "mode":     return d["mode"]
                case "lamp":     return d["clear"]
                case "score":    return d["exscore"]
                case "pct":      return d["score_pct"]
                case "bp":       return d["minbp"]
                case "pc":       return d["playcount"]
                case "table":    return table_loader.format_table_levels(
                                     self._table_data.get(d["sha256"], []))
                case "lastplay": return d["date"] or datetime.min
                case _:          return 0
        return key

    def _populate_tree(self, data: list[dict]):
        try:
            data = sorted(data, key=self._sort_key(self._sort_col),
                           reverse=self._sort_rev)
        except Exception:
            pass

        self._tree.delete(*self._tree.get_children())

        for d in data:
            title     = d["title"] + (f"  {d['subtitle']}" if d["subtitle"] else "")
            iid       = f"{d['sha256']}:{d['mode']}"
            table_str = table_loader.format_table_levels(
                self._visible_table_data.get(d["sha256"], []))
            self._tree.insert("", "end", iid=iid, tags=(f"cl{d['clear']}",),
                               values=(
                                   title,
                                   d["artist"],
                                   _level_str(d["level"]),
                                   _mode_label(d["mode"]),
                                   _clear_short(d["clear"]),
                                   f"{d['exscore']}/{d['maxscore']}",
                                   f"{d['score_pct']:.1f}%",
                                   d["minbp"],
                                   d["playcount"],
                                   table_str,
                                   _fmt_dt(d["date"]),
                               ))

    def _update_status(self, data: list[dict]):
        stats: dict[int, int] = {}
        for d in data:
            stats[d["clear"]] = stats.get(d["clear"], 0) + 1

        parts = [f"計 {len(data)} 曲"]
        for n in sorted(CLEAR_TYPES):
            if n in stats:
                parts.append(f"{CLEAR_TYPES[n]['short']}: {stats[n]}")
        self._status_var.set("  |  ".join(parts))

    # ── 詳細ウィンドウ ─────────────────────────────────────
    def _on_open_detail(self, _event=None):
        sel = self._tree.selection()
        if not sel:
            return
        iid = sel[0]

        # 既存ウィンドウを前面へ
        if iid in self._open_details:
            w = self._open_details[iid]
            if w.winfo_exists():
                w.lift(); w.focus_set()
                return
            del self._open_details[iid]

        sha256, mode_str = iid.rsplit(":", 1)
        mode = int(mode_str)
        song = next((d for d in self._all_data
                     if d["sha256"] == sha256 and d["mode"] == mode), None)
        if not song:
            return

        w = DetailWindow(self, song)
        self._open_details[iid] = w
        w.protocol("WM_DELETE_WINDOW",
                   lambda: (self._open_details.pop(iid, None), w.destroy()))

    # ── 更新履歴タブ ──────────────────────────────────────────
    def _build_history_tab(self, parent: tk.Frame):
        _H_COLS    = ("date", "title", "change", "score", "bp")
        _H_HEADERS = ("日時", "タイトル", "ランプ変化", "スコア", "MinBP")
        _H_WIDTHS  = (155, 360, 260, 115, 60)
        _H_ANCHORS = ("c", "w", "w", "c", "c")

        hf = tk.Frame(parent, bg=BG)
        hf.pack(fill="both", expand=True)

        self._hist_tree = ttk.Treeview(hf, columns=_H_COLS,
                                        show="headings", selectmode="browse")
        for col, hdr, w, anc in zip(_H_COLS, _H_HEADERS, _H_WIDTHS, _H_ANCHORS):
            self._hist_tree.heading(col, text=hdr)
            self._hist_tree.column(col, width=w, minwidth=30, anchor=anc,
                                    stretch=(col == "title"))

        ysb = ttk.Scrollbar(hf, orient="vertical",   command=self._hist_tree.yview)
        xsb = ttk.Scrollbar(hf, orient="horizontal", command=self._hist_tree.xview)
        self._hist_tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        ysb.pack(side="right",  fill="y")
        xsb.pack(side="bottom", fill="x")
        self._hist_tree.pack(side="left", fill="both", expand=True)

        for n, ct in CLEAR_TYPES.items():
            self._hist_tree.tag_configure(f"cl{n}",
                                           background=ct["row_bg"],
                                           foreground=ct["row_fg"])

        self._hist_tree.bind("<Double-1>", self._on_open_detail_from_history)
        self._hist_tree.bind("<Return>",   self._on_open_detail_from_history)

    def _populate_history(self, data: list[dict]):
        self._hist_tree.delete(*self._hist_tree.get_children())
        for d in data:
            change = (f"{_clear_short(d['oldclear'])}  →  "
                      f"{_clear_short(d['clear'])}")
            iid = f"{d['sha256']}:{d['mode']}"
            self._hist_tree.insert("", "end", iid=iid + f":{d['date']}",
                                    tags=(f"cl{d['clear']}",),
                                    values=(
                                        _fmt_dt(d["date"]),
                                        d["title"] or d["sha256"][:12],
                                        change,
                                        d["score"],
                                        d["minbp"],
                                    ))

    def _on_open_detail_from_history(self, _event=None):
        sel = self._hist_tree.selection()
        if not sel:
            return
        # iid 形式: "{sha256}:{mode}:{date}" → sha256・mode を取り出す
        parts = sel[0].split(":")
        if len(parts) < 2:
            return
        sha256, mode_str = parts[0], parts[1]
        try:
            mode = int(mode_str)
        except ValueError:
            return
        song = next((d for d in self._all_data
                     if d["sha256"] == sha256 and d["mode"] == mode), None)
        if not song:
            return
        win_key = f"{sha256}:{mode}"
        if win_key in self._open_details:
            w = self._open_details[win_key]
            if w.winfo_exists():
                w.lift(); w.focus_set()
                return
            del self._open_details[win_key]
        w = DetailWindow(self, song)
        self._open_details[win_key] = w
        w.protocol("WM_DELETE_WINDOW",
                   lambda: (self._open_details.pop(win_key, None), w.destroy()))

    # ── 難易度表ロード ─────────────────────────────────────────
    def _start_table_load(self):
        """キャッシュがあれば即反映、なければバックグラウンドで取得。"""
        cached = table_loader.load_cache()
        if cached is not None:
            self._table_data = cached
            n = sum(len(v) for v in cached.values())
            self._table_status_var.set(f"難易度表: {n} 件 (キャッシュ)")
            self._apply_filters()
            return
        self._table_status_var.set("難易度表: 取得中...")
        urls = table_loader.get_table_urls()
        if not urls:
            self._table_status_var.set("難易度表: URLなし")
            return
        self._fetch_tables_background(urls)

    def _reload_tables(self):
        """ボタンから手動更新。キャッシュを無視して再取得。"""
        self._table_status_var.set("難易度表: 再取得中...")
        urls = table_loader.get_table_urls()
        if not urls:
            self._table_status_var.set("難易度表: URLなし (config.json を確認)")
            return
        self._fetch_tables_background(urls)

    def _fetch_tables_background(self, urls: list[str]):
        try:
            md5_map = db.get_md5_to_sha256_map()
        except Exception as e:
            logger.warning("md5_map build failed: %s", e)
            md5_map = {}

        def _progress(name, cur, total):
            self.after(0, lambda: self._table_status_var.set(
                f"難易度表: 取得中 {cur}/{total} — {name[:20]}"))

        def _done(data: dict):
            self.after(0, lambda: self._on_tables_loaded(data))

        table_loader.start_background_fetch(urls, on_done=_done,
                                             on_progress=_progress,
                                             md5_map=md5_map)

    # ── ランプグラフタブ ───────────────────────────────────────
    def _build_graph_tab(self, parent: tk.Frame):
        # コントロールバー
        ctrl = tk.Frame(parent, bg=HEADER_BG, pady=6)
        ctrl.pack(fill="x")

        tk.Label(ctrl, text="難易度表:", bg=HEADER_BG, fg=FG).pack(side="left", padx=(12, 2))
        self._graph_table_var = tk.StringVar()
        self._graph_table_cb  = ttk.Combobox(ctrl, textvariable=self._graph_table_var,
                                               width=24, state="readonly")
        self._graph_table_cb.pack(side="left", padx=2)

        tk.Label(ctrl, text="日時:", bg=HEADER_BG, fg=FG).pack(side="left", padx=(16, 2))
        self._graph_date_var = tk.StringVar(
            value=datetime.now().strftime("%Y-%m-%d %H:%M"))
        ttk.Entry(ctrl, textvariable=self._graph_date_var,
                  width=18).pack(side="left", padx=2)
        tk.Label(ctrl, text="(YYYY-MM-DD HH:MM)", bg=HEADER_BG,
                 fg=MUTED, font=("Yu Gothic UI", 8)).pack(side="left", padx=2)

        ttk.Button(ctrl, text="グラフ表示",
                   command=self._show_lamp_graph).pack(side="left", padx=(16, 4))

        # グラフ Canvas と詳細パネルを縦分割 PanedWindow
        pane = tk.PanedWindow(parent, orient=tk.VERTICAL,
                               sashwidth=6, sashpad=0,
                               sashrelief=tk.FLAT, bd=0,
                               background=HEADER_BG)
        pane.pack(fill="both", expand=True)

        # グラフ Canvas フレーム
        graph_frame = tk.Frame(pane, bg=BG)
        pane.add(graph_frame, stretch="always", minsize=80)

        ysb = ttk.Scrollbar(graph_frame, orient="vertical")
        self._graph_canvas = tk.Canvas(graph_frame, bg=BG,
                                        yscrollcommand=ysb.set,
                                        highlightthickness=0)
        ysb.config(command=self._graph_canvas.yview)
        ysb.pack(side="right", fill="y")
        self._graph_canvas.pack(side="left", fill="both", expand=True)

        self._graph_canvas.bind("<ButtonPress-1>", self._on_graph_canvas_click)
        self._graph_canvas.bind("<Configure>",     self._on_graph_canvas_configure)
        self._graph_canvas.bind("<Motion>",        self._on_graph_canvas_motion)

        # 初期メッセージ
        self._graph_canvas.create_text(
            400, 100,
            text="難易度表を選択して「グラフ表示」を押してください\n（難易度表が未読込の場合は「難易度表更新」を先に実行）",
            fill=MUTED, font=("Yu Gothic UI", 11), justify="center",
            tags=("placeholder",))

        # 詳細パネル
        detail_frame = tk.Frame(pane, bg=BG)
        pane.add(detail_frame, stretch="never", minsize=60)

        detail_hdr = tk.Frame(detail_frame, bg=SUBHDR_BG, pady=4)
        detail_hdr.pack(fill="x")
        self._graph_detail_label = tk.Label(
            detail_hdr,
            text="← バーをクリックするとそのレベルの曲一覧を表示します",
            bg=SUBHDR_BG, fg=MUTED,
            font=("Yu Gothic UI", 9), anchor="w")
        self._graph_detail_label.pack(side="left", padx=12)

        d_tree_frame = tk.Frame(detail_frame, bg=BG)
        d_tree_frame.pack(fill="both", expand=True)

        _D_COLS    = ("title", "lamp", "score", "bp")
        _D_HEADERS = ("タイトル", "ランプ", "スコア", "MinBP")
        _D_WIDTHS  = (400, 90, 110, 60)
        _D_ANCHORS = ("w", "c", "c", "c")

        self._graph_detail_tree = ttk.Treeview(
            d_tree_frame, columns=_D_COLS,
            show="headings", selectmode="browse", height=8)
        for col, hdr, w, anc in zip(_D_COLS, _D_HEADERS, _D_WIDTHS, _D_ANCHORS):
            self._graph_detail_tree.heading(col, text=hdr)
            self._graph_detail_tree.column(col, width=w, minwidth=30, anchor=anc,
                                            stretch=(col == "title"))

        d_ysb = ttk.Scrollbar(d_tree_frame, orient="vertical",
                               command=self._graph_detail_tree.yview)
        self._graph_detail_tree.configure(yscrollcommand=d_ysb.set)
        d_ysb.pack(side="right", fill="y")
        self._graph_detail_tree.pack(side="left", fill="both", expand=True)

        for n, ct in CLEAR_TYPES.items():
            self._graph_detail_tree.tag_configure(
                f"cl{n}", background=ct["row_bg"], foreground=ct["row_fg"])

        self._graph_detail_tree.bind("<Double-1>", self._on_open_detail_from_graph)
        self._graph_detail_tree.bind("<Return>",   self._on_open_detail_from_graph)

    def _show_lamp_graph(self):
        table_name = self._graph_table_var.get() if self._graph_table_var else ""
        date_str   = self._graph_date_var.get()  if self._graph_date_var  else ""

        if not table_name:
            messagebox.showwarning("難易度表未選択", "難易度表を選択してください。")
            return
        if table_name not in self._table_index:
            messagebox.showwarning("データなし", f"「{table_name}」のデータが見つかりません。")
            return

        cutoff_ts: int | None = None
        for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
            try:
                cutoff_ts = int(datetime.strptime(date_str.strip(), fmt).timestamp())
                break
            except ValueError:
                pass
        if cutoff_ts is None:
            messagebox.showerror("日時エラー", "日時の形式が正しくありません。\n例: 2024-06-01 00:00")
            return

        self._graph_canvas.delete("all")
        self._graph_canvas.create_text(
            400, 100, text="データ取得中...", fill=MUTED, font=("Yu Gothic UI", 11))
        self.update_idletasks()

        try:
            lamp_map = db.get_lamps_at_date(cutoff_ts)
        except Exception as e:
            logger.error("get_lamps_at_date error: %s", e)
            messagebox.showerror("エラー", f"データ取得に失敗しました。\n{e}")
            return

        tbl = self._table_index[table_name]
        symbol      = tbl["symbol"]
        levels_dict = tbl["levels"]

        level_data: dict[str, dict[int, int]] = {}
        for level, sha_list in levels_dict.items():
            dist: dict[int, int] = {n: 0 for n in CLEAR_TYPES}
            for sha in sha_list:
                lamp = lamp_map.get(sha, 0)
                dist[lamp] += 1
            level_data[level] = dist

        # 状態保存
        self._graph_level_data     = level_data
        self._graph_symbol         = symbol
        self._graph_table_name_str = table_name
        self._graph_date_str       = date_str
        self._graph_lamp_map       = lamp_map

        logger.info("show_lamp_graph: table=%s date=%s levels=%d",
                    table_name, date_str, len(level_data))
        self._draw_lamp_graph(level_data, symbol, table_name, date_str)

    def _draw_lamp_graph(self, level_data: dict, symbol: str,
                          table_name: str, date_str: str):
        canvas = self._graph_canvas
        canvas.delete("all")

        def _natural_key(s: str):
            parts = re.split(r"(\d+)", s)
            return [int(p) if p.isdigit() else p for p in parts]

        levels = sorted(level_data.keys(), key=_natural_key)
        if not levels:
            W = max(canvas.winfo_width(), 600)
            canvas.config(scrollregion=(0, 0, W, 200))
            canvas.create_text(W // 2, 100, text="データなし", fill=MUTED,
                                font=("Yu Gothic UI", 12))
            return

        # ─── 寸法定数 ───
        W        = max(canvas.winfo_width(), 600)
        LABEL_W  = 82    # 左: レベルラベル
        RIGHT_M  = 72    # 右: 曲数テキスト
        BAR_AREA = W - LABEL_W - RIGHT_M
        BAR_H    = 28
        BAR_GAP  = 5
        MT       = 76    # タイトル + 凡例 + 目盛り
        MB       = 16

        n_levels = len(levels)
        H = MT + n_levels * (BAR_H + BAR_GAP) + MB
        canvas.config(scrollregion=(0, 0, W, H))

        # タイトル
        canvas.create_text(
            W // 2, 10,
            text=f"{table_name}  ({date_str} 時点)",
            fill=FG, font=("Yu Gothic UI", 11, "bold"), anchor="n")

        # 凡例 (1行横並び)
        leg_x = LABEL_W
        leg_y = 36
        for lamp_n in sorted(CLEAR_TYPES.keys(), reverse=True):
            ct = CLEAR_TYPES[lamp_n]
            if not any(level_data[lv].get(lamp_n, 0) > 0 for lv in levels):
                continue
            canvas.create_rectangle(leg_x, leg_y - 8, leg_x + 16, leg_y + 5,
                                     fill=ct["badge_bg"], outline="")
            canvas.create_text(leg_x + 20, leg_y - 2, text=ct["short"],
                                fill=FG, anchor="w", font=("Yu Gothic UI", 7))
            leg_x += 60
            if leg_x > W - RIGHT_M - 60:
                break

        # 縦グリッド + 目盛り (0%, 25%, 50%, 75%, 100%)
        GRID_TOP = MT - 8
        GRID_BTM = MT + n_levels * (BAR_H + BAR_GAP) - BAR_GAP
        for pct in [0, 25, 50, 75, 100]:
            gx = LABEL_W + round(BAR_AREA * pct / 100)
            canvas.create_line(gx, GRID_TOP, gx, GRID_BTM,
                               fill="#2d2d45", width=1)
            canvas.create_text(gx, GRID_TOP - 3, text=f"{pct}%",
                                fill=MUTED, anchor="s", font=("Yu Gothic UI", 7))

        # ─── バー描画 ───
        self._graph_row_bounds = []
        for i, level in enumerate(levels):
            y0    = MT + i * (BAR_H + BAR_GAP)
            y1    = y0 + BAR_H
            mid_y = (y0 + y1) // 2
            dist  = level_data[level]
            total = sum(dist.values())

            # レベルラベル
            canvas.create_text(
                LABEL_W - 6, mid_y,
                text=f"{symbol}{level}",
                fill=FG, anchor="e",
                font=("Yu Gothic UI", 9))

            if total > 0:
                cumulative = 0
                for lamp_n in sorted(CLEAR_TYPES.keys(), reverse=True):
                    cnt = dist.get(lamp_n, 0)
                    if cnt == 0:
                        continue
                    x_start = LABEL_W + round(BAR_AREA * cumulative / total)
                    cumulative += cnt
                    x_end = LABEL_W + round(BAR_AREA * cumulative / total)
                    ct = CLEAR_TYPES[lamp_n]
                    canvas.create_rectangle(x_start, y0, x_end, y1,
                                             fill=ct["badge_bg"], outline="")
                    seg_w = x_end - x_start
                    if seg_w >= 24:
                        canvas.create_text(
                            (x_start + x_end) // 2, mid_y,
                            text=str(cnt),
                            fill=ct["badge_fg"],
                            font=("Yu Gothic UI", 7))

                # 合計曲数
                canvas.create_text(
                    LABEL_W + BAR_AREA + 6, mid_y,
                    text=f"{total}曲",
                    fill=MUTED, anchor="w",
                    font=("Yu Gothic UI", 8))
            else:
                canvas.create_rectangle(LABEL_W, y0, LABEL_W + BAR_AREA, y1,
                                         fill="#2a2a3e", outline="")

            self._graph_row_bounds.append((level, y0, y1))

    def _on_graph_canvas_configure(self, _event=None):
        if self._graph_level_data is None:
            return
        if self._graph_configure_job:
            self.after_cancel(self._graph_configure_job)
        self._graph_configure_job = self.after(120, lambda: self._draw_lamp_graph(
            self._graph_level_data, self._graph_symbol,
            self._graph_table_name_str, self._graph_date_str))

    def _on_graph_canvas_motion(self, event):
        cy = self._graph_canvas.canvasy(event.y)
        for _level, y0, y1 in self._graph_row_bounds:
            if y0 <= cy <= y1:
                self._graph_canvas.config(cursor="hand2")
                return
        self._graph_canvas.config(cursor="")

    def _on_graph_canvas_click(self, event):
        cy = self._graph_canvas.canvasy(event.y)
        for level, y0, y1 in self._graph_row_bounds:
            if y0 <= cy <= y1:
                sha_list = (self._table_index
                            .get(self._graph_table_name_str, {})
                            .get("levels", {})
                            .get(level, []))
                self._show_level_detail(level, sha_list)
                return

    def _show_level_detail(self, level: str, sha_list: list[str]):
        symbol     = self._graph_symbol
        table_name = self._graph_table_name_str
        date_str   = self._graph_date_str
        lamp_map   = self._graph_lamp_map

        self._graph_detail_label.config(
            text=f"【{symbol}{level}】{len(sha_list)} 曲"
                 f"  |  {table_name}  {date_str} 時点",
            fg=FG)

        # sha256 → 曲情報 の素引き
        sha_info: dict[str, dict] = {d["sha256"]: d for d in self._all_data}

        rows: list[tuple] = []
        for sha in sha_list:
            lamp  = lamp_map.get(sha, 0)
            info  = sha_info.get(sha)
            if info:
                title = info["title"] + (f"  {info['subtitle']}" if info["subtitle"] else "")
                score = f"{info['exscore']}/{info['maxscore']}"
                bp    = info["minbp"]
                iid   = f"{sha}:{info['mode']}"
            else:
                title = f"(未プレイ)  {sha[:20]}…"
                score = ""
                bp    = ""
                iid   = sha  # mode 不明、詳細ウィンドウは開かない
            rows.append((lamp, title, score, bp, iid))

        # ランプ降順→タイトル昇順
        rows.sort(key=lambda r: (-r[0], str(r[1]).lower()))

        self._graph_detail_tree.delete(*self._graph_detail_tree.get_children())
        for lamp, title, score, bp, iid in rows:
            self._graph_detail_tree.insert(
                "", "end", iid=iid, tags=(f"cl{lamp}",),
                values=(title, _clear_short(lamp), score, bp))

    def _on_open_detail_from_graph(self, _event=None):
        sel = self._graph_detail_tree.selection()
        if not sel:
            return
        iid = sel[0]
        if ":" not in iid:
            return  # 未プレイ曲 (mode 不明)
        sha256, mode_str = iid.rsplit(":", 1)
        try:
            mode = int(mode_str)
        except ValueError:
            return
        song = next((d for d in self._all_data
                     if d["sha256"] == sha256 and d["mode"] == mode), None)
        if not song:
            return
        win_key = f"{sha256}:{mode}"
        if win_key in self._open_details:
            w = self._open_details[win_key]
            if w.winfo_exists():
                w.lift(); w.focus_set()
                return
            del self._open_details[win_key]
        w = DetailWindow(self, song)
        self._open_details[win_key] = w
        w.protocol("WM_DELETE_WINDOW",
                   lambda: (self._open_details.pop(win_key, None), w.destroy()))

    def _apply_table_visibility(self):
        """hidden_tables 設定に基づいて _visible_table_data / _table_index を再構築する。"""
        if not self._table_data:
            return
        hidden = set(_settings.get_hidden_tables())

        visible: dict[str, list[dict]] = {}
        for sha, entries in self._table_data.items():
            vis = [e for e in entries if e["table_name"] not in hidden]
            if vis:
                visible[sha] = vis
        self._visible_table_data = visible

        index: dict = {}
        for sha, entries in visible.items():
            for e in entries:
                tname = e["table_name"]
                if tname not in index:
                    index[tname] = {"symbol": e["symbol"], "levels": {}}
                index[tname]["levels"].setdefault(e["level"], []).append(sha)
        self._table_index = index

        n = sum(len(v) for v in self._table_data.values())
        suffix = f"  ({len(hidden)} 表非表示)" if hidden else ""
        self._table_status_var.set(f"難易度表: {n} 件{suffix}")
        self._apply_filters()

        if self._graph_table_cb is not None:
            names = sorted(index.keys())
            self._graph_table_cb["values"] = names
            cur = self._graph_table_var.get()
            if names and (not cur or cur not in names):
                self._graph_table_var.set(names[0])

    def _on_tables_loaded(self, data: dict):
        self._table_data = data
        self._apply_table_visibility()


# ============================================================
#  設定ダイアログ
# ============================================================

class SettingsDialog(tk.Toplevel):
    """DB パス・設定ダイアログ。保存後 on_save コールバックを呼ぶ。"""

    # (key, ラベル, ファイルタイプ)
    _FIELDS = [
        ("score_db",         "score.db",         [("SQLite DB", "*.db"), ("全ファイル", "*.*")]),
        ("scorelog_db",      "scorelog.db",       [("SQLite DB", "*.db"), ("全ファイル", "*.*")]),
        ("scoredatalog_db",  "scoredatalog.db",   [("SQLite DB", "*.db"), ("全ファイル", "*.*")]),
        ("songdata_db",      "songdata.db",       [("SQLite DB", "*.db"), ("全ファイル", "*.*")]),
        ("beatoraja_config", "beatoraja config.json", [("JSON ファイル", "*.json"), ("全ファイル", "*.*")]),
    ]

    def __init__(self, parent: tk.Tk, on_save, known_tables: list[str] | None = None):
        super().__init__(parent)
        self.title("設定")
        self.configure(bg=BG)
        self.resizable(True, True)
        self.grab_set()
        self._on_save = on_save
        self._known_tables = known_tables or []
        self._vars: dict[str, tk.StringVar] = {}
        self._table_vars: dict[str, tk.BooleanVar] = {}
        self._build()
        self.focus_set()

    def _build(self):
        current = _settings.load()

        inner = tk.Frame(self, bg=BG, padx=16, pady=12)
        inner.pack(fill="both", expand=True)

        for key, label, ftypes in self._FIELDS:
            row = tk.Frame(inner, bg=BG, pady=3)
            row.pack(fill="x")

            tk.Label(row, text=f"{label}:", bg=BG, fg=FG,
                     width=22, anchor="w",
                     font=("Yu Gothic UI", 9)).pack(side="left")

            var = tk.StringVar(value=current.get(key, ""))
            self._vars[key] = var

            ttk.Entry(row, textvariable=var, width=56).pack(side="left", padx=4)
            ttk.Button(row, text="参照", width=5,
                       command=lambda v=var, ft=ftypes: self._browse(v, ft)).pack(side="left")

        # beatoraja_config の説明テキスト
        tk.Label(inner,
                 text="※ beatoraja config.json から難易度表URLが読み込まれます",
                 bg=BG, fg=MUTED, font=("Yu Gothic UI", 8)).pack(anchor="w", pady=(0, 4))

        # ── 難易度表 表示/非表示 ──────────────────────────────
        if self._known_tables:
            sep0 = tk.Frame(inner, bg=HEADER_BG, height=1)
            sep0.pack(fill="x", pady=(4, 8))

            tk.Label(inner, text="難易度表の表示設定:",
                     bg=BG, fg=FG,
                     font=("Yu Gothic UI", 9, "bold"),
                     anchor="w").pack(anchor="w", pady=(0, 4))

            hidden_set = set(_settings.get_hidden_tables())
            tbl_frame = tk.Frame(inner, bg=BG)
            tbl_frame.pack(fill="x")

            COLS = 3
            for idx, tname in enumerate(self._known_tables):
                var = tk.BooleanVar(value=(tname not in hidden_set))
                self._table_vars[tname] = var
                cb = tk.Checkbutton(
                    tbl_frame, text=tname, variable=var,
                    bg=BG, fg=FG,
                    selectcolor=ENTRY_BG,
                    activebackground=BG, activeforeground=FG,
                    font=("Yu Gothic UI", 9))
                cb.grid(row=idx // COLS, column=idx % COLS,
                        sticky="w", padx=(0, 18), pady=2)

        sep = tk.Frame(inner, bg=HEADER_BG, height=1)
        sep.pack(fill="x", pady=(8, 6))

        btn_row = tk.Frame(inner, bg=BG)
        btn_row.pack(anchor="e")
        ttk.Button(btn_row, text="キャンセル",
                   command=self.destroy).pack(side="right", padx=4)
        ttk.Button(btn_row, text="保存して再読込",
                   command=self._save).pack(side="right", padx=4)

        # ダイアログサイズを内容に合わせて調整
        self.update_idletasks()
        w = max(self.winfo_reqwidth(),  780)
        h = max(self.winfo_reqheight(), 300)
        self.geometry(f"{w}x{h}")

    def _browse(self, var: tk.StringVar, ftypes: list):
        import os
        current_path = var.get()
        initial = os.path.dirname(current_path) if current_path else "/"
        path = filedialog.askopenfilename(
            parent=self,
            title="ファイルを選択",
            initialdir=initial,
            filetypes=ftypes,
        )
        if path:
            var.set(path.replace("/", "\\"))

    def _save(self):
        new_data = {key: var.get().strip() for key, var in self._vars.items()}
        _settings.save(new_data)
        if self._table_vars:
            hidden = [name for name, var in self._table_vars.items() if not var.get()]
            _settings.set_hidden_tables(hidden)
        self.destroy()
        self._on_save()


# ============================================================
#  エントリポイント
# ============================================================
if __name__ == "__main__":
    import sys
    from pathlib import Path

    _LOG_FILE = (Path(sys.executable).parent
                 if getattr(sys, "frozen", False)
                 else Path(__file__).parent) / "bms_tracker.log"
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(_LOG_FILE, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )
    logger.info("BMS Lamp Tracker starting")

    app = App()
    app.mainloop()
