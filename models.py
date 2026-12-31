"""BMS Lamp Tracker - データ元に依存しないモデル（すべてイミュータブル）"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import NamedTuple, Protocol


class SourceError(Exception):
    """ユーザーに提示すべき読み込みエラー。"""


class ScoreKey(NamedTuple):
    """1 つのベスト記録を特定するキー。ln / double はデータ元での生の値。"""

    sha256: str
    ln: str
    double: str = ""


@dataclass(frozen=True, slots=True)
class Song:
    key: ScoreKey
    title: str
    artist: str
    level: str
    mode: str
    clear: int
    exscore: int
    notes: int
    minbp: int | None
    playcount: int
    clearcount: int
    arrange: str
    last_played: datetime | None
    min_bpm: float
    max_bpm: float

    @property
    def score_pct(self) -> float:
        return score_pct(self.exscore, self.notes)


@dataclass(frozen=True, slots=True)
class LampUpdate:
    key: ScoreKey
    date: datetime | None
    title: str
    mode: str
    old_clear: int
    clear: int
    score: int
    minbp: int | None


@dataclass(frozen=True, slots=True)
class Judges:
    pg: int
    gr: int
    gd: int
    bd: int
    pr: int
    arrange: str


@dataclass(frozen=True, slots=True)
class Play:
    date: datetime | None
    old_clear: int
    clear: int
    score: int
    minbp: int | None
    combo: int
    judges: Judges | None = None
    imported: bool = False  # date が取り込み時刻で、実際のプレイ日時ではない

    @property
    def is_lamp_up(self) -> bool:
        return self.clear > self.old_clear


@dataclass(frozen=True, slots=True)
class TableEntry:
    table_name: str
    symbol: str
    level: str

    @property
    def display(self) -> str:
        return f"{self.symbol}{self.level}".strip()


@dataclass(frozen=True, slots=True)
class TableData:
    """entries: sha256 → 掲載情報。level_orders: 表名 → レベル順（無ければ自然順で並べる）。"""

    entries: dict[str, tuple[TableEntry, ...]]
    level_orders: dict[str, tuple[str, ...]]


EMPTY_TABLES = TableData({}, {})


class Source(Protocol):
    def songs(self) -> list[Song]: ...
    def lamp_updates(self) -> list[LampUpdate]: ...
    def plays(self, key: ScoreKey) -> list[Play]: ...
    def lamps_at(self, timestamp: int) -> dict[str, int]: ...
    def titles(self, sha256s: Iterable[str]) -> dict[str, str]: ...


def score_pct(exscore: int, notes: int) -> float:
    return exscore / (notes * 2) * 100 if notes > 0 else 0.0


def full_title(title: str, subtitle: str, ln: str = "") -> str:
    return " ".join(p for p in (title, subtitle, f"[{ln}]" if ln else "") if p)


def to_datetime(timestamp: int | None) -> datetime | None:
    return datetime.fromtimestamp(timestamp) if timestamp else None
