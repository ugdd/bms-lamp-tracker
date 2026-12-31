"""
BMS Lamp Tracker - 設定管理
DB パスを settings.json に保存し、起動時に読み込みます。
"""

import json
import sys
from pathlib import Path


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


_SETTINGS_FILE = _base_dir() / "settings.json"

# デフォルト値（初回起動時や settings.json が無い場合に使用）
_DEFAULTS: dict[str, str] = {
    "score_db":         r"F:\beatoraja0.8.6\player\player1\score.db",
    "scorelog_db":      r"F:\beatoraja0.8.6\player\player1\scorelog.db",
    "scoredatalog_db":  r"F:\beatoraja0.8.6\player\player1\scoredatalog.db",
    "songdata_db":      r"F:\beatoraja0.8.6\songdata.db",
    "beatoraja_config": r"F:\beatoraja0.8.6\config_sys.json",
}

_cache: dict | None = None


def load() -> dict[str, str]:
    """設定を読み込む（キャッシュ済みなら再読み込みしない）。"""
    global _cache
    if _cache is not None:
        return _cache
    if _SETTINGS_FILE.exists():
        try:
            with open(_SETTINGS_FILE, encoding="utf-8") as f:
                saved = json.load(f)
            _cache = {**_DEFAULTS, **saved}
            return _cache
        except Exception:
            pass
    _cache = dict(_DEFAULTS)
    return _cache


def save(data: dict[str, str]) -> None:
    """設定を保存し、キャッシュを更新する。hidden_tables 等の既存キーは保持する。"""
    global _cache
    merged = {**load(), **data}
    with open(_SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, indent=2)
    _cache = merged


def reload() -> dict[str, str]:
    """キャッシュを破棄して再読み込みする。"""
    global _cache
    _cache = None
    return load()


def get(key: str) -> str:
    """指定キーの設定値を返す。"""
    return load()[key]


def get_hidden_tables() -> list[str]:
    """非表示テーブル名のリストを返す。"""
    val = load().get("hidden_tables", [])
    return val if isinstance(val, list) else []


def set_hidden_tables(names: list[str]) -> None:
    """非表示テーブル名のリストを保存する。"""
    global _cache
    current = load()
    current["hidden_tables"] = names
    with open(_SETTINGS_FILE, "w", encoding="utf-8") as f:
        json.dump(current, f, ensure_ascii=False, indent=2)
    _cache = current
