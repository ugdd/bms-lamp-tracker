"""設定画面。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QRadioButton, QVBoxLayout, QWidget,
)

from bmz import list_profiles
from settings import Settings

_FILES = (
    ("score_db", "score.db"), ("scorelog_db", "scorelog.db"), ("scoredatalog_db", "scoredatalog.db"),
    ("songdata_db", "songdata.db"), ("beatoraja_config", "config_sys.json"),
)


def pick_bmz_root(parent: QWidget, current: str) -> str | None:
    """BMZ フォルダを選んでもらう。プレイデータの無いフォルダなら知らせて None を返す。"""
    chosen = QFileDialog.getExistingDirectory(parent, "bmz-player.exe のあるフォルダを選択", current)
    if not chosen:
        return None
    if not list_profiles(Path(chosen)):
        QMessageBox.warning(parent, "BMZフォルダ",
                            f"このフォルダには BMZ のプレイデータがありません。\n{chosen}\n\n"
                            "bmz-player.exe のあるフォルダを選んでください。")
        return None
    return str(Path(chosen))


def _heading(text: str) -> QLabel:
    label = QLabel(text)
    label.setStyleSheet("font-weight: 600; margin-top: 8px;")
    return label


class SettingsDialog(QDialog):
    def __init__(self, parent: QWidget, current: Settings, tables: Sequence[str]) -> None:
        super().__init__(parent)
        self.setWindowTitle("設定")
        self.resize(680, 680)
        self._current = current
        layout = QVBoxLayout(self)

        layout.addWidget(_heading("テーマ"))
        self._light = QRadioButton("ライト")
        dark = QRadioButton("ダーク")
        group = QButtonGroup(self)
        row = QHBoxLayout()
        for button in (dark, self._light):
            group.addButton(button)
            row.addWidget(button)
        row.addStretch()
        (self._light if current.theme == "light" else dark).setChecked(True)
        layout.addLayout(row)

        layout.addWidget(_heading("BMZ"))
        form = QFormLayout()
        self._bmz = QLineEdit(current.bmz_root)
        self._bmz.setPlaceholderText("bmz-player.exe のあるフォルダ")
        form.addRow("フォルダ", self._with_browse(self._bmz, self._browse_bmz))
        layout.addLayout(form)

        layout.addWidget(_heading("beatoraja本体"))
        form = QFormLayout()
        self._paths = {key: QLineEdit(str(getattr(current, key))) for key, _ in _FILES}
        for key, name in _FILES:
            form.addRow(name, self._with_browse(self._paths[key], lambda k=key, n=name: self._browse_file(k, n)))
        layout.addLayout(form)

        layout.addWidget(_heading("表示する難易度表"))
        self._tables = QListWidget()
        for name in tables:
            item = QListWidgetItem(name)
            item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Unchecked if name in current.hidden_tables else Qt.CheckState.Checked)
            self._tables.addItem(item)
        layout.addWidget(self._tables, 1)
        row = QHBoxLayout()
        for text, state in (("すべて表示", Qt.CheckState.Checked), ("すべて非表示", Qt.CheckState.Unchecked)):
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, s=state: self._check_all(s))
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)

        buttons = QDialogButtonBox()
        buttons.addButton("保存", QDialogButtonBox.ButtonRole.AcceptRole).setDefault(True)
        buttons.addButton("キャンセル", QDialogButtonBox.ButtonRole.RejectRole)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def value(self) -> Settings:
        listed = {self._tables.item(i).text(): self._tables.item(i).checkState() for i in range(self._tables.count())}
        # 今のデータ元に無い表の非表示設定は、そのまま残す
        hidden = {n for n in self._current.hidden_tables if n not in listed}
        hidden |= {n for n, state in listed.items() if state == Qt.CheckState.Unchecked}
        return replace(
            self._current,
            theme="light" if self._light.isChecked() else "dark",
            bmz_root=self._bmz.text().strip(),
            hidden_tables=tuple(sorted(hidden)),
            **{key: edit.text().strip() for key, edit in self._paths.items()},
        )

    def _with_browse(self, edit: QLineEdit, browse: Callable[[], None]) -> QWidget:
        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(edit, 1)
        button = QPushButton("参照")
        button.setAutoDefault(False)
        button.clicked.connect(lambda _=False: browse())
        row.addWidget(button)
        return box

    def _browse_bmz(self) -> None:
        if chosen := pick_bmz_root(self, self._bmz.text()):
            self._bmz.setText(chosen)

    def _browse_file(self, key: str, name: str) -> None:
        chosen, _ = QFileDialog.getOpenFileName(self, f"{name} を選択", self._paths[key].text(),
                                                f"{name} (*{Path(name).suffix});;すべてのファイル (*)")
        if chosen:
            self._paths[key].setText(str(Path(chosen)))

    def _check_all(self, state: Qt.CheckState) -> None:
        for i in range(self._tables.count()):
            self._tables.item(i).setCheckState(state)
