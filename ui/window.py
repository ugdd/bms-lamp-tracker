"""メインウィンドウ。"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import QDateTime, QSignalBlocker, Qt, QTimer
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDateTimeEdit, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QScrollArea, QSplitter, QStackedWidget, QVBoxLayout, QWidget,
)

import settings as settings_store
import table_loader
from bmz import BmzSource, active_profile
from config import LAMPS, SOURCES, lamp_of, source_spec
from db import BeatorajaSource
from lamp_stats import Filter, LevelRow, level_rows, level_text, natural_key, table_names, visible_tables
from models import EMPTY_TABLES, LampUpdate, ScoreKey, Song, Source, SourceError, TableData
from settings import Settings
from ui import theme
from ui.detail import DetailPanel
from ui.lamp_widgets import LampGraph, LampLegend
from ui.record_table import Column, RecordTable, bp_key, date_key, format_bp, format_date, lamp_change
from ui.settings_dialog import SettingsDialog, pick_bmz_root
from ui.worker import Worker

logger = logging.getLogger(__name__)

_SONGS, _HISTORY, _GRAPH = range(3)


@dataclass(frozen=True, slots=True)
class Loaded:
    source: Source
    songs: list[Song]
    updates: list[LampUpdate]
    tables: TableData | None  # None = まだ取得していない


@dataclass(frozen=True, slots=True)
class LevelSong:
    """グラフで選んだレベルの 1 曲。clear は指定日時時点、song は現在のベスト。"""

    title: str
    clear: int
    song: Song | None


def open_source(config: Settings, source_id: str) -> Source:
    spec = source_spec(source_id)
    if spec.is_bmz:
        root = Path(config.bmz_root)
        return BmzSource(root, active_profile(root), spec.rule_modes)
    return BeatorajaSource(Path(config.score_db), Path(config.scorelog_db),
                           Path(config.scoredatalog_db), Path(config.songdata_db))


def load_source(config: Settings, source_id: str) -> Loaded:
    source = open_source(config, source_id)
    if isinstance(source, BmzSource):
        tables: TableData | None = source.tables()
    else:
        cached = table_loader.load_cache()
        tables = None if cached is None else table_loader.to_table_data(cached)
    return Loaded(source, source.songs(), source.lamp_updates(), tables)


def _button(text: str, on_click: Callable[[], None], name: str = "") -> QPushButton:
    button = QPushButton(text)
    button.setObjectName(name)
    button.clicked.connect(lambda _checked=False: on_click())
    return button


def _muted(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("muted")
    return label


class MainWindow(QMainWindow):
    def __init__(self, config: Settings) -> None:
        super().__init__()
        self._config = config
        self._data: Loaded | None = None
        self._tables = EMPTY_TABLES
        self._by_sha: dict[str, Song] = {}
        self._by_key: dict[ScoreKey, Song] = {}
        self._shown_sha: str | None = None
        self._graph_lamps: dict[str, int] = {}
        self._worker = Worker(self)

        self.setWindowTitle("BMS Lamp Tracker")
        self.resize(1440, 860)
        self._build()
        self._filter_timer = self._debounce(200, self._apply_filter)
        self._graph_timer = self._debounce(300, self._load_graph)
        self._search.textChanged.connect(lambda _: self._filter_timer.start())
        self._date.dateTimeChanged.connect(lambda _: self._graph_timer.start())
        QShortcut(QKeySequence.StandardKey.Find, self, activated=self._search.setFocus)
        QShortcut(QKeySequence.StandardKey.Refresh, self, activated=self.reload)
        self.reload()

    # ------------------------------------------------------------ 画面の組み立て

    def _build(self) -> None:
        self._content = QStackedWidget()
        self._content.addWidget(self._build_songs())
        self._content.addWidget(self._build_history())
        self._content.addWidget(self._build_graph())

        self._detail = DetailPanel()
        splitter = QSplitter()
        splitter.setHandleWidth(1)
        splitter.addWidget(self._content)
        splitter.addWidget(self._detail)
        splitter.setStretchFactor(0, 1)
        splitter.setSizes([1060, 380])
        splitter.setChildrenCollapsible(False)

        self._notice_text = _muted("")
        self._notice_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._notice_button = _button("", self._resolve_notice)
        notice = QWidget()
        notice_layout = QVBoxLayout(notice)
        notice_layout.addStretch()
        notice_layout.addWidget(self._notice_text)
        notice_layout.addSpacing(8)
        notice_layout.addWidget(self._notice_button, 0, Qt.AlignmentFlag.AlignHCenter)
        notice_layout.addStretch()

        self._pages = QStackedWidget()
        self._pages.addWidget(splitter)
        self._pages.addWidget(notice)

        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_topbar())
        layout.addWidget(self._build_viewbar())
        layout.addWidget(self._pages, 1)
        layout.addWidget(self._build_statusbar())
        self.setCentralWidget(root)
        self._show_view(_SONGS)

    def _build_topbar(self) -> QWidget:
        bar = QFrame(objectName="topbar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(12, 9, 12, 9)
        row.setSpacing(0)
        self._source_buttons = QButtonGroup(self)
        for i, spec in enumerate(SOURCES):
            if i == 1:
                row.addSpacing(20)
                row.addWidget(_muted("BMZ"))
                row.addSpacing(8)
            button = _button(spec.label, lambda s=spec.id: self._switch_source(s), "source")
            button.setCheckable(True)
            button.setChecked(spec.id == source_spec(self._config.source).id)
            self._source_buttons.addButton(button)
            row.addWidget(button)
        row.addStretch()
        self._table_status = _muted("")
        row.addWidget(self._table_status)
        row.addSpacing(12)
        self._fetch_button = _button("難易度表を更新", self._fetch_tables)
        row.addWidget(self._fetch_button)
        row.addSpacing(6)
        row.addWidget(_button("再読み込み", self.reload))
        row.addSpacing(6)
        row.addWidget(_button("設定", self._open_settings))
        return bar

    def _build_viewbar(self) -> QWidget:
        bar = QFrame(objectName="topbar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 0, 12, 0)
        row.setSpacing(6)
        self._view_buttons = QButtonGroup(self)
        for i, text in enumerate(("曲一覧", "更新履歴", "ランプグラフ")):
            button = _button(text, lambda v=i: self._show_view(v), "view")
            button.setCheckable(True)
            self._view_buttons.addButton(button, i)
            row.addWidget(button)
        row.addStretch()

        self._search = QLineEdit(placeholderText="曲名・アーティストで検索", clearButtonEnabled=True)
        self._search.setFixedWidth(260)
        self._mode = QComboBox()
        self._lamp = QComboBox()
        self._lamp.addItem("すべてのランプ", None)
        for clear, lamp in sorted(LAMPS.items(), reverse=True):
            self._lamp.addItem(lamp.label, clear)
        for combo in (self._mode, self._lamp):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
            combo.currentIndexChanged.connect(lambda _: self._apply_filter())

        self._table_choice = QComboBox()
        self._table_choice.setMinimumWidth(240)
        self._table_choice.currentIndexChanged.connect(lambda _: self._draw_graph())
        self._now = QDateTime.currentDateTime()
        self._date = QDateTimeEdit(self._now, displayFormat="yyyy-MM-dd HH:mm", calendarPopup=True)
        self._filters = (self._search, self._mode, self._lamp)
        self._graph_controls = (
            self._table_choice, self._date, _muted("時点"),
            _button("現在に戻す", self._set_date_to_now),
        )
        for widget in (*self._filters, *self._graph_controls):
            row.addWidget(widget)
        return bar

    def _build_statusbar(self) -> QWidget:
        bar = QFrame(objectName="statusbar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 4, 12, 4)
        row.setSpacing(18)
        self._count = QLabel()
        self._legend = LampLegend()
        row.addWidget(self._count)
        row.addWidget(self._legend, 1)
        return bar

    def _build_songs(self) -> QWidget:
        def table_sort(song: Song) -> tuple[object, ...]:
            text = self._level_text(song.key.sha256)
            return (bool(text), natural_key(text))

        self._songs: RecordTable[Song] = RecordTable([
            Column("曲名", 300, lambda s: s.title, lambda s: s.title.lower(), "left", stretch=True),
            Column("アーティスト", 140, lambda s: s.artist, lambda s: s.artist.lower(), "left"),
            Column("難易度表", 110, lambda s: self._level_text(s.key.sha256), table_sort, "left"),
            Column("Lv", 44, lambda s: s.level, lambda s: natural_key(s.level)),
            Column("鍵盤", 50, lambda s: s.mode, lambda s: natural_key(s.mode), "center"),
            Column("ランプ", 74, lambda s: lamp_of(s.clear).short, lambda s: s.clear, "left"),
            Column("スコア", 94, lambda s: f"{s.exscore}/{s.notes * 2}", lambda s: s.exscore),
            Column("率", 62, lambda s: f"{s.score_pct:.1f}%", lambda s: s.score_pct),
            Column("BP", 48, lambda s: format_bp(s.minbp), lambda s: bp_key(s.minbp)),
            Column("回数", 50, lambda s: str(s.playcount), lambda s: s.playcount),
            Column("最終プレイ", 124, lambda s: format_date(s.last_played), lambda s: date_key(s.last_played)),
        ], lambda s: s.clear)
        self._songs.enable_sorting(5, Qt.SortOrder.DescendingOrder)
        self._songs.record_selected.connect(self._show_song)
        return self._songs

    def _build_history(self) -> QWidget:
        self._history: RecordTable[LampUpdate] = RecordTable([
            Column("日時", 134, lambda u: format_date(u.date), lambda u: date_key(u.date), "left"),
            Column("曲名", 360, lambda u: u.title, lambda u: u.title.lower(), "left", stretch=True),
            Column("難易度表", 110, lambda u: self._level_text(u.key.sha256),
                   lambda u: natural_key(self._level_text(u.key.sha256)), "left"),
            Column("ランプ", 160, lambda u: lamp_change(u.old_clear, u.clear), lambda u: (u.clear, u.old_clear), "left"),
            Column("スコア", 70, lambda u: str(u.score), lambda u: u.score),
            Column("BP", 54, lambda u: format_bp(u.minbp), lambda u: bp_key(u.minbp)),
        ], lambda u: u.clear)
        self._history.enable_sorting(0, Qt.SortOrder.DescendingOrder)
        self._history.record_selected.connect(self._show_update)
        return self._history

    def _build_graph(self) -> QWidget:
        self._graph = LampGraph()
        self._graph.level_selected.connect(self._show_level)
        scroll = QScrollArea(widgetResizable=True)
        scroll.setWidget(self._graph)
        self._level_songs: RecordTable[LevelSong] = RecordTable([
            Column("曲名", 360, lambda r: r.title, lambda r: r.title.lower(), "left", stretch=True),
            Column("ランプ", 80, lambda r: lamp_of(r.clear).short, lambda r: r.clear, "left"),
            Column("現在のスコア", 100, lambda r: f"{r.song.exscore}/{r.song.notes * 2}" if r.song else "",
                   lambda r: r.song.exscore if r.song else -1),
            Column("率", 62, lambda r: f"{r.song.score_pct:.1f}%" if r.song else "",
                   lambda r: r.song.score_pct if r.song else -1.0),
            Column("BP", 54, lambda r: format_bp(r.song.minbp) if r.song else "",
                   lambda r: bp_key(r.song.minbp if r.song else None)),
        ], lambda r: r.clear)
        self._level_songs.enable_sorting(1, Qt.SortOrder.DescendingOrder)
        self._level_songs.record_selected.connect(self._show_level_song)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setHandleWidth(1)
        splitter.addWidget(scroll)
        splitter.addWidget(self._level_songs)
        splitter.setSizes([460, 280])
        splitter.setChildrenCollapsible(False)
        return splitter

    def _debounce(self, ms: int, action: Callable[[], None]) -> QTimer:
        timer = QTimer(self, singleShot=True, interval=ms)
        timer.timeout.connect(action)
        return timer

    # ------------------------------------------------------------ 読み込み

    def reload(self) -> None:
        config = self._config
        spec = source_spec(config.source)
        if self._date.dateTime() == self._now:  # 過去の日時を指定していなければ、常に最新を表示する
            self._set_date_to_now()
        self._fetch_button.setVisible(not spec.is_bmz)
        self._table_status.setText("")
        if spec.is_bmz and not config.bmz_root:
            self._show_notice("BMZ の記録を見るには、bmz-player.exe のあるフォルダを選んでください。")
            return
        self._count.setText("読み込み中…")
        self._legend.set_counts({})
        self._worker.start("load", lambda: load_source(config, spec.id), self._on_loaded, self._on_load_failed)

    def _on_loaded(self, data: Loaded) -> None:
        self._data = data
        self._by_key = {s.key: s for s in data.songs}
        self._by_sha = {}
        for song in data.songs:  # LN モード違いなどで複数あれば、ランプの良いほうを代表にする
            best = self._by_sha.get(song.key.sha256)
            if best is None or song.clear > best.clear:
                self._by_sha[song.key.sha256] = song
        self._pages.setCurrentIndex(0)

        modes = sorted({s.mode for s in data.songs}, key=natural_key)
        chosen = self._mode.currentData()
        with QSignalBlocker(self._mode):
            self._mode.clear()
            self._mode.addItem("すべての鍵盤", None)
            for mode in modes:
                self._mode.addItem(mode, mode)
            self._mode.setCurrentIndex(max(self._mode.findData(chosen), 0))

        self._apply_tables()
        self._load_graph()
        shown = self._by_sha.get(self._shown_sha or "")
        if shown:
            self._show_song(shown)
            self._songs.select_first(lambda s: s.key == shown.key)
        else:
            self._detail.show_message("曲を選ぶと、ここに記録が出ます" if self._shown_sha is None
                                      else "選んでいた曲は、このルールではまだ遊んでいません")
        if data.tables is None:
            self._fetch_tables()

    def _on_load_failed(self, error: Exception) -> None:
        self._show_notice(str(error) if isinstance(error, SourceError) else f"読み込みに失敗しました。\n{error}")

    def _show_notice(self, text: str) -> None:
        self._worker.start("load", lambda: None, lambda _: None, lambda _: None)  # 実行中の読み込みを無効にする
        self._data = None
        self._count.setText("")
        self._legend.set_counts({})
        self._notice_text.setText(text)
        self._notice_button.setText("BMZフォルダを選ぶ" if source_spec(self._config.source).is_bmz else "設定を開く")
        self._pages.setCurrentIndex(1)

    def _switch_source(self, source_id: str) -> None:
        next(b for b, s in zip(self._source_buttons.buttons(), SOURCES) if s.id == source_id).setChecked(True)
        if source_id != self._config.source:
            self._save(replace(self._config, source=source_id))
            self.reload()

    def _fetch_tables(self) -> None:
        data = self._data
        if data is None or not isinstance(data.source, BeatorajaSource):
            return
        source, config_path = data.source, self._config.beatoraja_config
        self._fetch_button.setEnabled(False)

        def show(text: str) -> None:
            if not source_spec(self._config.source).is_bmz:
                self._table_status.setText(text)

        def progress(_name: str, done: int, total: int) -> None:
            self._worker.post(lambda: show(f"難易度表を取得中 {done}/{total}"))

        def work() -> TableData:
            urls = table_loader.get_table_urls(config_path)
            return table_loader.to_table_data(
                table_loader.fetch_all_tables(urls, on_progress=progress, md5_map=source.md5_to_sha256()))

        def done(tables: TableData) -> None:
            self._fetch_button.setEnabled(True)
            show("難易度表を更新しました")
            if self._data and isinstance(self._data.source, BeatorajaSource):
                self._data = replace(self._data, tables=tables)
                self._apply_tables()

        def failed(error: Exception) -> None:
            self._fetch_button.setEnabled(True)
            show("難易度表を更新できませんでした")
            QMessageBox.warning(self, "難易度表", str(error))

        show("難易度表を取得中…")
        self._worker.start("tables", work, done, failed)

    # ------------------------------------------------------------ 表示の更新

    def _level_text(self, sha256: str) -> str:
        return level_text(self._tables.entries.get(sha256, ()))

    def _apply_tables(self) -> None:
        tables = self._data.tables if self._data and self._data.tables else EMPTY_TABLES
        self._tables = visible_tables(tables, frozenset(self._config.hidden_tables))
        chosen = self._table_choice.currentText()
        with QSignalBlocker(self._table_choice):
            self._table_choice.clear()
            self._table_choice.addItems(table_names(self._tables))
            self._table_choice.setCurrentIndex(max(self._table_choice.findText(chosen), 0))
        self._apply_filter()
        self._draw_graph()

    def _apply_filter(self) -> None:
        if self._data is None:
            return
        condition = Filter(self._search.text(), self._mode.currentData(), self._lamp.currentData())
        self._songs.set_records(condition.songs(self._data.songs))
        self._history.set_records(condition.updates(self._data.updates))
        self._update_status()

    def _update_status(self) -> None:
        view = self._content.currentIndex()
        if self._data is None:
            return
        if view == _SONGS:
            clears = [s.clear for s in self._songs.records()]
        elif view == _HISTORY:
            clears = [u.clear for u in self._history.records()]
        else:
            clears = [r.clear for r in self._level_songs.records()]
        self._count.setText(f"{len(clears):,} {'件' if view == _HISTORY else '曲'}")
        self._legend.set_counts(Counter(clears))

    def _show_view(self, view: int) -> None:
        self._content.setCurrentIndex(view)
        self._view_buttons.button(view).setChecked(True)
        for widget in self._filters:
            widget.setVisible(view != _GRAPH)
        for widget in self._graph_controls:
            widget.setVisible(view == _GRAPH)
        self._update_status()

    def _set_date_to_now(self) -> None:
        self._now = QDateTime.currentDateTime()
        self._date.setDateTime(self._now)

    def _load_graph(self) -> None:
        if self._data is None:
            return
        source, timestamp = self._data.source, self._date.dateTime().toSecsSinceEpoch()
        # 分単位の入力なので、その分の終わりまでを含める
        cutoff = max(timestamp // 60 * 60 + 59, 0)

        def done(lamps: dict[str, int]) -> None:
            self._graph_lamps = lamps
            self._draw_graph()

        self._worker.start("graph", lambda: source.lamps_at(cutoff), done, self._on_load_failed)

    def _draw_graph(self) -> None:
        self._graph.set_rows(level_rows(self._tables, self._table_choice.currentText(), self._graph_lamps))

    def _show_level(self, row: LevelRow | None) -> None:
        if row is None or self._data is None:
            self._level_songs.set_records([])
            self._update_status()
            return
        source = self._data.source
        missing = [sha for sha in row.sha256s if sha not in self._by_sha]

        def fill(titles: dict[str, str]) -> None:
            self._level_songs.set_records([
                LevelSong(song.title if song else titles.get(sha, f"未所持 {sha[:12]}"), self._graph_lamps.get(sha, 0), song)
                for sha in row.sha256s
                for song in (self._by_sha.get(sha),)
            ])
            self._update_status()

        self._worker.start("titles", lambda: source.titles(missing) if missing else {}, fill, self._on_load_failed)

    # ------------------------------------------------------------ 詳細

    def _show_song(self, song: Song) -> None:
        if self._data is None:
            return
        self._shown_sha = song.key.sha256
        try:
            plays = self._data.source.plays(song.key)
        except SourceError as e:
            logger.error("プレイ記録を読めませんでした: %s", e)
            self._detail.show_message(str(e))
            return
        self._detail.show_song(song, plays, self._level_text(song.key.sha256))

    def _show_update(self, update: LampUpdate) -> None:
        song = self._by_key.get(update.key)
        if song:
            self._show_song(song)
        else:
            self._detail.show_message("この譜面は曲データに登録されていません")

    def _show_level_song(self, row: LevelSong) -> None:
        if row.song:
            self._show_song(row.song)
        else:
            self._detail.show_message(f"{row.title}\n\nまだ遊んでいません")

    # ------------------------------------------------------------ 設定

    def _save(self, config: Settings) -> bool:
        self._config = config
        try:
            settings_store.save(config)
        except OSError as e:
            logger.error("設定を保存できませんでした: %s", e)
            QMessageBox.warning(self, "設定", f"設定を保存できませんでした。\n{e}")
            return False
        return True

    def _resolve_notice(self) -> None:
        if source_spec(self._config.source).is_bmz:
            self._choose_bmz()
        else:
            self._open_settings()

    def _choose_bmz(self) -> None:
        if chosen := pick_bmz_root(self, self._config.bmz_root):
            self._save(replace(self._config, bmz_root=chosen))
            self.reload()

    def _open_settings(self) -> None:
        names = table_names(self._data.tables) if self._data and self._data.tables else []
        dialog = SettingsDialog(self, self._config, names)
        if not dialog.exec():
            return
        self._save(dialog.value())
        app = QApplication.instance()
        if isinstance(app, QApplication):
            theme.apply(app, self._config.theme)
        self._detail.refresh_theme()
        self.reload()
