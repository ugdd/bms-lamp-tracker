"""BMS Lamp Tracker - 起動用。`python main.py`"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtWidgets import QApplication

import settings
from ui import theme
from ui.window import MainWindow


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
        handlers=[RotatingFileHandler(settings.base_dir() / "bms_tracker.log", maxBytes=1_000_000,
                                      backupCount=1, encoding="utf-8")],
    )
    config = settings.load()
    app = QApplication(sys.argv)
    app.setApplicationName("BMS Lamp Tracker")
    theme.apply(app, config.theme)
    window = MainWindow(config)
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
