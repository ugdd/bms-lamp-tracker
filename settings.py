"""BMS Lamp Tracker - 設定管理（settings.json）"""

from __future__ import annotations

import json
import logging
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

logger = logging.getLogger(__name__)


def base_dir() -> Path:
    """設定・キャッシュ・ログの置き場所（exe なら exe と同じフォルダ）。"""
    return Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent


SETTINGS_FILE = base_dir() / "settings.json"
THEMES = ("dark", "light")


@dataclass(frozen=True, slots=True)
class Settings:
    score_db: str = r"F:\beatoraja0.8.6\player\player1\score.db"
    scorelog_db: str = r"F:\beatoraja0.8.6\player\player1\scorelog.db"
    scoredatalog_db: str = r"F:\beatoraja0.8.6\player\player1\scoredatalog.db"
    songdata_db: str = r"F:\beatoraja0.8.6\songdata.db"
    beatoraja_config: str = r"F:\beatoraja0.8.6\config_sys.json"
    bmz_root: str = ""
    theme: str = "dark"
    source: str = "beatoraja"
    hidden_tables: tuple[str, ...] = ()


def parse(raw: object) -> Settings:
    """不明なキーや型の合わない値は無視して既定値を使う。"""
    if not isinstance(raw, dict):
        return Settings()
    texts = {
        f.name: raw[f.name] for f in fields(Settings)
        if f.name != "hidden_tables" and isinstance(raw.get(f.name), str)
    }
    if texts.get("theme") not in THEMES:
        texts.pop("theme", None)
    hidden = raw.get("hidden_tables")
    return Settings(**texts, hidden_tables=tuple(map(str, hidden)) if isinstance(hidden, list) else ())


def load(path: Path = SETTINGS_FILE) -> Settings:
    if not path.exists():
        return Settings()
    try:
        return parse(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError) as e:
        logger.error("設定を読めないため既定値で起動します: %s: %s", path, e)
        return Settings()


def save(value: Settings, path: Path = SETTINGS_FILE) -> None:
    path.write_text(json.dumps(asdict(value), ensure_ascii=False, indent=2), encoding="utf-8")
