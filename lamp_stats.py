"""BMS Lamp Tracker - 絞り込みと集計（副作用なし）"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass

from models import Song, LampUpdate, TableData, TableEntry


@dataclass(frozen=True, slots=True)
class Filter:
    text: str = ""
    mode: str | None = None
    clear: int | None = None

    def _matches(self, mode: str, clear: int, *texts: str) -> bool:
        needle = self.text.strip().lower()
        return (
            (self.mode is None or mode == self.mode)
            and (self.clear is None or clear == self.clear)
            and (not needle or any(needle in t.lower() for t in texts))
        )

    def songs(self, songs: Iterable[Song]) -> list[Song]:
        return [s for s in songs if self._matches(s.mode, s.clear, s.title, s.artist)]

    def updates(self, updates: Iterable[LampUpdate]) -> list[LampUpdate]:
        return [u for u in updates if self._matches(u.mode, u.clear, u.title, u.key.sha256)]


@dataclass(frozen=True, slots=True)
class LevelRow:
    label: str
    sha256s: tuple[str, ...]
    counts: Mapping[int, int]  # clear → 曲数


def natural_key(text: str) -> list[int | str]:
    return [int(p) if p.isdigit() else p for p in re.split(r"([0-9]+)", text)]


def visible_tables(tables: TableData, hidden: Collection[str]) -> TableData:
    entries = {
        sha: kept for sha, found in tables.entries.items()
        if (kept := tuple(e for e in found if e.table_name not in hidden))
    }
    return TableData(entries, tables.level_orders)


def table_names(tables: TableData) -> list[str]:
    return sorted({e.table_name for found in tables.entries.values() for e in found})


def level_text(entries: Sequence[TableEntry], limit: int = 3) -> str:
    """表ごとに 1 つずつ、最大 limit 件を「★5 st2」のように並べる。"""
    first_per_table = {e.table_name: e.display for e in reversed(entries)}
    ordered = dict.fromkeys(e.table_name for e in entries)
    return " ".join([first_per_table[name] for name in ordered][:limit])


def level_rows(tables: TableData, table_name: str, lamps: Mapping[str, int]) -> list[LevelRow]:
    """難易度表のレベルごとのランプ分布。"""
    levels: dict[str, dict[str, None]] = {}
    symbol = ""
    for sha, found in tables.entries.items():
        for e in found:
            if e.table_name == table_name:
                symbol = e.symbol
                levels.setdefault(e.level, {})[sha] = None
    rank = {level: i for i, level in enumerate(tables.level_orders.get(table_name, ()))}
    ordered = sorted(levels, key=lambda lv: (rank.get(lv, len(rank)), natural_key(lv)))
    return [
        LevelRow(f"{symbol}{lv}".strip(), tuple(levels[lv]), Counter(lamps.get(sha, 0) for sha in levels[lv]))
        for lv in ordered
    ]
