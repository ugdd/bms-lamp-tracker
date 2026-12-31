"""左端にランプの色帯が付く、並べ替えできる表。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Generic, TypeVar

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QPersistentModelIndex, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QStyledItemDelegate, QStyleOptionViewItem, QTableView

from config import lamp_of
from ui import theme

T = TypeVar("T")
Index = QModelIndex | QPersistentModelIndex
SortValue = int | float | str | tuple[object, ...]

_STRIP = 6


@dataclass(frozen=True, slots=True)
class Column(Generic[T]):
    header: str
    width: int
    text: Callable[[T], str]
    sort: Callable[[T], SortValue]
    align: str = "right"  # left / center / right
    stretch: bool = False


_ALIGN = {
    "left": Qt.AlignmentFlag.AlignLeft, "center": Qt.AlignmentFlag.AlignHCenter, "right": Qt.AlignmentFlag.AlignRight,
}


def format_date(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M") if value else "—"


def date_key(value: datetime | None) -> float:
    return value.timestamp() if value else 0.0


def format_bp(value: int | None) -> str:
    return "—" if value is None else str(value)


def bp_key(value: int | None) -> int:
    return 1 << 31 if value is None else value


def lamp_change(old: int, new: int) -> str:
    return f"{lamp_of(old).short} → {lamp_of(new).short}"


class RecordModel(QAbstractTableModel, Generic[T]):
    def __init__(self, columns: Sequence[Column[T]], clear_of: Callable[[T], int]) -> None:
        super().__init__()
        self._columns = tuple(columns)
        self._clear_of = clear_of
        self._rows: list[T] = []
        self._sort: tuple[int, Qt.SortOrder] | None = None

    def set_rows(self, rows: Sequence[T]) -> None:
        self.beginResetModel()
        self._rows = self._sorted(list(rows))
        self.endResetModel()

    def record(self, row: int) -> T:
        return self._rows[row]

    def records(self) -> list[T]:
        return self._rows

    def clear_at(self, row: int) -> int:
        return self._clear_of(self._rows[row])

    def rowCount(self, parent: Index = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: Index = QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self._columns)

    def data(self, index: Index, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        column = self._columns[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            return column.text(self._rows[index.row()])
        if role == Qt.ItemDataRole.ToolTipRole and column.align == "left":
            return column.text(self._rows[index.row()])
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return _ALIGN[column.align] | Qt.AlignmentFlag.AlignVCenter
        return None

    def headerData(self, section: int, orientation: Qt.Orientation, role: int = Qt.ItemDataRole.DisplayRole) -> object:
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return self._columns[section].header
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return _ALIGN[self._columns[section].align] | Qt.AlignmentFlag.AlignVCenter
        return None

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        self._sort = (column, order) if column >= 0 else None
        self.set_rows(self._rows)

    def _sorted(self, rows: list[T]) -> list[T]:
        if self._sort is None:
            return rows
        column, order = self._sort
        return sorted(rows, key=self._columns[column].sort, reverse=order == Qt.SortOrder.DescendingOrder)


class _LampStripDelegate(QStyledItemDelegate):
    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: Index) -> None:
        shifted = QStyleOptionViewItem(option)
        if index.column() == 0:
            shifted.rect = option.rect.adjusted(_STRIP, 0, 0, 0)
        super().paint(painter, shifted, index)
        model = index.model()
        if index.column() == 0 and isinstance(model, RecordModel):
            strip = option.rect.adjusted(0, 0, _STRIP - option.rect.width(), -1)
            painter.fillRect(strip, theme.lamp_color(model.clear_at(index.row())))


class RecordTable(QTableView, Generic[T]):
    record_selected = Signal(object)

    def __init__(self, columns: Sequence[Column[T]], clear_of: Callable[[T], int]) -> None:
        super().__init__()
        self._model: RecordModel[T] = RecordModel(columns, clear_of)
        self._restoring = False
        self.setModel(self._model)
        self.setItemDelegate(_LampStripDelegate(self))
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setTabKeyNavigation(False)
        self.verticalHeader().hide()
        self.verticalHeader().setMinimumSectionSize(20)
        self.verticalHeader().setDefaultSectionSize(25)
        header = self.horizontalHeader()
        header.setHighlightSections(False)
        header.setMinimumSectionSize(36)
        for i, column in enumerate(columns):
            self.setColumnWidth(i, column.width)
            if column.stretch:
                header.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        self.selectionModel().currentRowChanged.connect(self._on_row_changed)

    def enable_sorting(self, column: int, order: Qt.SortOrder) -> None:
        self.horizontalHeader().setSortIndicator(column, order)
        self.setSortingEnabled(True)

    def set_records(self, records: Sequence[T]) -> None:
        self._model.set_rows(records)
        self.scrollToTop()

    def records(self) -> list[T]:
        return self._model.records()

    def select_first(self, matches: Callable[[T], bool]) -> None:
        """通知なしで行を選択状態に戻す（再読み込み後の復元用）。"""
        row = next((i for i, r in enumerate(self._model.records()) if matches(r)), None)
        if row is not None:
            self._restoring = True
            self.selectRow(row)
            self._restoring = False
            self.scrollTo(self._model.index(row, 0), QAbstractItemView.ScrollHint.PositionAtCenter)

    def _on_row_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        if current.isValid() and not self._restoring:
            self.record_selected.emit(self._model.record(current.row()))
