"""選んだ曲の詳細パネル。"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QGridLayout, QLabel, QTabWidget, QVBoxLayout, QWidget

from config import lamp_of
from models import Judges, Play, Song, score_pct
from ui import theme
from ui.record_table import Column, RecordTable, bp_key, date_key, format_bp, format_date, lamp_change


def _label(name: str = "", wrap: bool = False) -> QLabel:
    label = QLabel()
    label.setObjectName(name)
    label.setWordWrap(wrap)
    label.setTextFormat(Qt.TextFormat.PlainText)
    return label


def _bpm(song: Song) -> str:
    low, high = f"{song.min_bpm:g}", f"{song.max_bpm:g}"
    return f"BPM {low}" if low == high else f"BPM {low}–{high}"


def _play_date(play: Play) -> str:
    return "LR2から取込" if play.imported else format_date(play.date)


class DetailPanel(QFrame):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("detail")
        self.setMinimumWidth(320)
        self._notes = 0
        self._song: Song | None = None

        self._title = _label("title", wrap=True)
        self._title.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._artist = _label("muted", wrap=True)
        self._meta = _label("muted", wrap=True)
        self._lamp = _label()
        self._lamp.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._figures = {name: _label("figure") for name in ("スコア", "スコア率", "最小BP", "プレイ / クリア")}

        grid = QGridLayout()
        grid.setHorizontalSpacing(20)
        grid.setVerticalSpacing(0)
        for i, (name, value) in enumerate(self._figures.items()):
            caption = _label("muted")
            caption.setText(name)
            grid.addWidget(caption, i // 2 * 3, i % 2)
            grid.addWidget(value, i // 2 * 3 + 1, i % 2)
        grid.setRowMinimumHeight(2, 8)

        self._lamps: RecordTable[Play] = RecordTable([
            Column("日時", 128, _play_date, lambda p: date_key(p.date), "left"),
            Column("ランプ", 132, lambda p: lamp_change(p.old_clear, p.clear), lambda p: p.clear, "left"),
            Column("スコア", 62, lambda p: str(p.score), lambda p: p.score),
            Column("BP", 50, lambda p: format_bp(p.minbp), lambda p: bp_key(p.minbp)),
        ], lambda p: p.clear)
        self._plays: RecordTable[Play] = RecordTable([
            Column("日時", 128, _play_date, lambda p: date_key(p.date), "left"),
            Column("ランプ", 70, lambda p: lamp_of(p.clear).short, lambda p: p.clear, "left"),
            Column("スコア", 62, lambda p: str(p.score), lambda p: p.score),
            Column("率", 60, lambda p: f"{score_pct(p.score, self._notes):.1f}%", lambda p: p.score),
            Column("BP", 48, lambda p: format_bp(p.minbp), lambda p: bp_key(p.minbp)),
            Column("コンボ", 58, lambda p: str(p.combo), lambda p: p.combo),
            *(self._judge_column(name) for name in ("pg", "gr", "gd", "bd", "pr")),
            Column("配置", 100, lambda p: p.judges.arrange if p.judges else "",
                   lambda p: p.judges.arrange if p.judges else "", "left"),
        ], lambda p: p.clear)

        self._tabs = QTabWidget()
        self._tabs.setDocumentMode(True)
        self._tabs.tabBar().setDrawBase(False)
        self._tabs.addTab(self._lamps, "ランプ遍歴")
        self._tabs.addTab(self._plays, "プレイログ")

        self._body = QWidget()
        body = QVBoxLayout(self._body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        head = QVBoxLayout()
        head.setContentsMargins(16, 14, 16, 14)
        head.setSpacing(4)
        for widget in (self._title, self._artist, self._meta):
            head.addWidget(widget)
        head.addSpacing(8)
        head.addWidget(self._lamp)
        head.addSpacing(8)
        head.addLayout(grid)
        body.addLayout(head)
        body.addWidget(self._tabs, 1)

        self._empty = _label("muted", wrap=True)
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty.setMargin(24)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(1, 0, 0, 0)
        layout.addWidget(self._body)
        layout.addWidget(self._empty)
        self.show_message("曲を選ぶと、ここに記録が出ます")

    @staticmethod
    def _judge_column(name: str) -> Column[Play]:
        def value(judges: Judges | None) -> int:
            return -1 if judges is None else int(getattr(judges, name))
        return Column(name.upper(), 48, lambda p: str(value(p.judges)) if p.judges else "", lambda p: value(p.judges))

    def show_message(self, text: str) -> None:
        self._song = None
        self._body.hide()
        self._empty.setText(text)
        self._empty.show()

    def show_song(self, song: Song, plays: Sequence[Play], tables: str) -> None:
        self._song = song
        self._notes = song.notes
        self._title.setText(song.title)
        self._artist.setText(song.artist)
        level = f"Lv.{song.level}" if song.level else ""
        self._meta.setText("   ".join(
            t for t in (tables, song.mode, level, f"{song.notes} notes", _bpm(song), song.arrange) if t))
        self._figures["スコア"].setText(f"{song.exscore} / {song.notes * 2}")
        self._figures["スコア率"].setText(f"{song.score_pct:.2f}%")
        self._figures["最小BP"].setText(format_bp(song.minbp))
        self._figures["プレイ / クリア"].setText(f"{song.playcount} / {song.clearcount}")
        self._lamps.set_records([p for p in plays if p.is_lamp_up])
        self._plays.set_records(plays)
        self.refresh_theme()
        self._empty.hide()
        self._body.show()

    def refresh_theme(self) -> None:
        if self._song is None:
            return
        color = theme.lamp_color(self._song.clear)
        self._lamp.setText(lamp_of(self._song.clear).label)
        self._lamp.setStyleSheet(
            f"background: {color.name()}; color: {theme.text_on(color).name()}; padding: 4px; font-weight: 600;")
