"""ランプ分布の描画。"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from PySide6.QtCore import QEvent, QPointF, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QHelpEvent, QKeyEvent, QMouseEvent, QPainter, QPaintEvent
from PySide6.QtWidgets import QSizePolicy, QToolTip, QWidget

from config import lamp_of
from lamp_stats import LevelRow
from ui import theme

_ROW = 28
_BAR = 22
_LEFT = 76
_RIGHT = 64
_TOP = 30


class LampLegend(QWidget):
    """「■ HARD 2368」を横に並べた内訳。"""

    def __init__(self) -> None:
        super().__init__()
        self._counts: dict[int, int] = {}
        self.setFixedHeight(20)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_counts(self, counts: Mapping[int, int]) -> None:
        self._counts = {c: n for c, n in sorted(counts.items(), reverse=True) if n}
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:
        painter = QPainter(self)
        metrics = painter.fontMetrics()
        x = 0
        for clear, count in self._counts.items():
            painter.fillRect(x, 5, 10, 10, theme.lamp_color(clear))
            x += 15
            for text, color in ((lamp_of(clear).short, theme.current().muted), (str(count), theme.current().text)):
                painter.setPen(QColor(color))
                width = metrics.horizontalAdvance(text)
                painter.drawText(QRect(x, 0, width + 2, 20), Qt.AlignmentFlag.AlignVCenter, text)
                x += width + 5
            x += 12


class LampGraph(QWidget):
    """難易度表のレベルごとの 100% 積み上げ棒グラフ。クリックか上下キーでレベルを選ぶ。"""

    level_selected = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self._rows: tuple[LevelRow, ...] = ()
        self._selected: str | None = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

    def set_rows(self, rows: Sequence[LevelRow]) -> None:
        self._rows = tuple(rows)
        self.setMinimumHeight(_TOP + len(self._rows) * _ROW + 10)
        kept = next((r for r in self._rows if r.label == self._selected), None)
        self._select(kept or (self._rows[0] if self._rows else None))

    def sizeHint(self) -> QSize:
        return QSize(600, self.minimumHeight())

    def _select(self, row: LevelRow | None) -> None:
        self._selected = row.label if row else None
        self.update()
        self.level_selected.emit(row)

    def _row_at(self, y: float) -> LevelRow | None:
        index = int((y - _TOP) // _ROW)
        return self._rows[index] if 0 <= index < len(self._rows) else None

    def _segments(self, row: LevelRow) -> list[tuple[int, int, int, int]]:
        """(clear, 曲数, 左端 x, 右端 x) を良いランプから順に返す。"""
        area = max(self.width() - _LEFT - _RIGHT, 1)
        total = len(row.sha256s)
        result: list[tuple[int, int, int, int]] = []
        done = 0
        for clear, count in sorted(row.counts.items(), reverse=True):
            result.append((clear, count, _LEFT + area * done // total, _LEFT + area * (done + count) // total))
            done += count
        return result

    def paintEvent(self, _event: QPaintEvent) -> None:
        colors = theme.current()
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(colors.base))
        if not self._rows:
            painter.setPen(QColor(colors.muted))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "表示できる難易度表がありません")
            return
        metrics = painter.fontMetrics()
        area = self.width() - _LEFT - _RIGHT
        painter.setPen(QColor(colors.muted))
        for pct in (0, 25, 50, 75, 100):
            x = _LEFT + area * pct // 100
            painter.drawText(QRect(x - 30, 4, 60, _TOP - 8), Qt.AlignmentFlag.AlignCenter, f"{pct}%")
        for i, row in enumerate(self._rows):
            y = _TOP + i * _ROW
            selected = row.label == self._selected
            if selected:
                painter.fillRect(0, y, self.width(), _ROW, QColor(colors.selected))
            painter.setPen(QColor(colors.text))
            painter.drawText(QRect(0, y, _LEFT - 10, _ROW), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                             metrics.elidedText(row.label, Qt.TextElideMode.ElideRight, _LEFT - 14))
            for clear, count, x0, x1 in self._segments(row):
                bar = QRect(x0, y + (_ROW - _BAR) // 2, max(x1 - x0 - 1, 1), _BAR)
                fill = theme.lamp_color(clear)
                painter.fillRect(bar, fill)
                if bar.width() >= metrics.horizontalAdvance(str(count)) + 6:
                    painter.setPen(theme.text_on(fill))
                    painter.drawText(bar, Qt.AlignmentFlag.AlignCenter, str(count))
            painter.setPen(QColor(colors.text if selected else colors.muted))
            painter.drawText(QRect(self.width() - _RIGHT + 8, y, _RIGHT - 8, _ROW),
                             Qt.AlignmentFlag.AlignVCenter, f"{len(row.sha256s)}曲")

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton and (row := self._row_at(event.position().y())):
            self._select(row)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        over = self._row_at(event.position().y()) is not None
        self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.ArrowCursor)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        step = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}.get(Qt.Key(event.key()))
        if step is None or not self._rows:
            super().keyPressEvent(event)
            return
        index = next((i for i, r in enumerate(self._rows) if r.label == self._selected), 0)
        self._select(self._rows[min(max(index + step, 0), len(self._rows) - 1)])

    def event(self, event: QEvent) -> bool:
        if event.type() == QEvent.Type.ToolTip and isinstance(event, QHelpEvent):
            QToolTip.showText(event.globalPos(), self._tooltip(QPointF(event.pos())), self)
            return True
        return super().event(event)

    def _tooltip(self, pos: QPointF) -> str:
        row = self._row_at(pos.y())
        if row is None:
            return ""
        return next(
            (f"{row.label}  {lamp_of(clear).label}: {count}曲 ({count / len(row.sha256s):.1%})"
             for clear, count, x0, x1 in self._segments(row) if x0 <= pos.x() < x1),
            "",
        )
