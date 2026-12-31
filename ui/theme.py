"""配色とスタイル。UI 自体は無彩色にし、色はランプだけに使う。"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from config import lamp_of


@dataclass(frozen=True, slots=True)
class Palette:
    is_dark: bool
    base: str      # 表・入力欄
    chrome: str    # ウィンドウ・バー
    raised: str    # ボタン・ホバー
    selected: str
    line: str
    text: str
    muted: str


DARK = Palette(True, "#141414", "#1c1c1c", "#292929", "#383838", "#303030", "#e6e6e6", "#999999")
LIGHT = Palette(False, "#ffffff", "#f1f1f1", "#e3e3e3", "#d6d6d6", "#d2d2d2", "#1a1a1a", "#636363")

_current = DARK


def current() -> Palette:
    return _current


def lamp_color(clear: int) -> QColor:
    lamp = lamp_of(clear)
    return QColor(lamp.dark if _current.is_dark else lamp.light)


def text_on(color: QColor) -> QColor:
    """塗りの上に載せる文字色を明るさから決める。"""
    return QColor("#111111") if color.lightnessF() > 0.45 else QColor("#ffffff")


def apply(app: QApplication, name: str) -> None:
    global _current
    _current = p = LIGHT if name == "light" else DARK
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Dark if p.is_dark else Qt.ColorScheme.Light)
    font = QFont("Yu Gothic UI")
    font.setPixelSize(13)
    app.setFont(font)
    app.setPalette(_qt_palette(p))
    app.setStyleSheet(_stylesheet(p))


def _qt_palette(p: Palette) -> QPalette:
    palette = QPalette()
    role = QPalette.ColorRole
    colors = {
        role.Window: p.chrome, role.WindowText: p.text, role.Base: p.base, role.AlternateBase: p.chrome,
        role.Text: p.text, role.Button: p.raised, role.ButtonText: p.text, role.Highlight: p.selected,
        role.HighlightedText: p.text, role.PlaceholderText: p.muted, role.ToolTipBase: p.chrome,
        role.ToolTipText: p.text, role.Mid: p.line, role.Accent: p.muted,
    }
    for r, color in colors.items():
        palette.setColor(r, QColor(color))
    for r in (role.Text, role.ButtonText, role.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, r, QColor(p.muted))
    return palette


def _stylesheet(p: Palette) -> str:
    return f"""
    QToolTip {{ background: {p.chrome}; color: {p.text}; border: 1px solid {p.line}; padding: 4px; }}
    #muted {{ color: {p.muted}; }}
    #title {{ font-size: 17px; font-weight: 600; }}
    #figure {{ font-size: 20px; }}
    #topbar, #statusbar {{ background: {p.chrome}; }}
    #topbar {{ border-bottom: 1px solid {p.line}; }}
    #statusbar {{ border-top: 1px solid {p.line}; }}
    #detail {{ background: {p.chrome}; border-left: 1px solid {p.line}; }}

    QPushButton {{ background: {p.raised}; border: 1px solid {p.line}; border-radius: 2px; padding: 5px 12px; }}
    QPushButton:hover {{ background: {p.selected}; }}
    QPushButton:focus {{ border-color: {p.muted}; }}
    QPushButton:disabled {{ color: {p.muted}; }}

    QPushButton#source {{ background: {p.base}; color: {p.muted}; margin: 0; padding: 5px 14px; }}
    QPushButton#source:hover {{ color: {p.text}; }}
    QPushButton#source:checked {{ background: {p.text}; color: {p.base}; border-color: {p.text}; }}

    QPushButton#view {{ background: transparent; color: {p.muted}; border: none; border-radius: 0;
                        border-bottom: 2px solid transparent; padding: 8px 2px; margin-right: 18px; }}
    QPushButton#view:hover, QPushButton#view:focus {{ color: {p.text}; }}
    QPushButton#view:checked {{ color: {p.text}; border-bottom-color: {p.text}; }}

    QLineEdit {{ background: {p.base}; border: 1px solid {p.line}; border-radius: 2px;
                 padding: 4px 6px; selection-background-color: {p.selected}; }}
    QLineEdit:focus {{ border-color: {p.muted}; }}

    QTableView {{ background: {p.base}; border: none; outline: none; }}
    QTableView::item:selected {{ background: {p.selected}; color: {p.text}; }}
    QHeaderView {{ background: {p.chrome}; }}
    QHeaderView::section {{ background: {p.chrome}; color: {p.muted}; border: none;
                            border-bottom: 1px solid {p.line}; padding: 5px 8px; }}
    QHeaderView::section:hover {{ color: {p.text}; }}
    QScrollArea {{ border: none; background: {p.base}; }}
    QSplitter::handle {{ background: {p.line}; }}

    QTabWidget::pane {{ border: none; border-top: 1px solid {p.line}; }}
    QTabBar::tab {{ background: transparent; color: {p.muted}; padding: 6px 12px; border-bottom: 2px solid transparent; }}
    QTabBar::tab:selected {{ color: {p.text}; border-bottom-color: {p.text}; }}

    QScrollBar:vertical {{ background: transparent; width: 11px; margin: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 0; }}
    QScrollBar::handle {{ background: {p.selected}; margin: 2px; }}
    QScrollBar::handle:vertical {{ min-height: 32px; }}
    QScrollBar::handle:horizontal {{ min-width: 32px; }}
    QScrollBar::handle:hover {{ background: {p.muted}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    """
