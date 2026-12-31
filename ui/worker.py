"""重い処理を別スレッドで実行し、結果を画面側のスレッドで受け取る。"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from typing import TypeVar

from PySide6.QtCore import QObject, Qt, Signal, Slot

logger = logging.getLogger(__name__)
T = TypeVar("T")


class Worker(QObject):
    """同じ name の処理を再度始めると、古いほうの結果は捨てる。"""

    _call = Signal(object)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._latest: dict[str, int] = {}
        self._call.connect(self._run_in_ui, Qt.ConnectionType.QueuedConnection)

    def start(self, name: str, work: Callable[[], T], done: Callable[[T], None], failed: Callable[[Exception], None]) -> None:
        ticket = self._latest.get(name, 0) + 1
        self._latest[name] = ticket

        def deliver(callback: Callable[[], None]) -> None:
            self.post(lambda: callback() if self._latest[name] == ticket else None)

        def run() -> None:
            try:
                result = work()
            except Exception as e:  # スレッドの境界なので、すべて画面側に渡して表示する
                logger.exception("%s に失敗しました", name)
                error = e
                deliver(lambda: failed(error))
            else:
                deliver(lambda: done(result))

        threading.Thread(target=run, name=name, daemon=True).start()

    def post(self, callback: Callable[[], None]) -> None:
        """どのスレッドからでも、画面側のスレッドで callback を実行する。"""
        try:
            self._call.emit(callback)
        except RuntimeError:
            logger.debug("画面が閉じられたため結果を破棄しました")

    @Slot(object)
    def _run_in_ui(self, callback: Callable[[], None]) -> None:
        callback()
