"""BMS Lamp Tracker - BMZ Player の DB（読み取り専用）"""

from __future__ import annotations

import json
import sqlite3
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from db import open_readonly
from models import (
    Judges, LampUpdate, Play, ScoreKey, Song, SourceError, TableData, TableEntry, full_title, to_datetime,
)

_CLEARS: dict[str, int] = {
    "NoPlay": 0, "Failed": 1, "AssistEasy": 2, "LightAssistEasy": 3, "Easy": 4, "Normal": 5,
    "Hard": 6, "ExHard": 7, "FullCombo": 8, "Perfect": 9, "Max": 10,
}
_LN_LABELS: dict[str, str] = {"ForceLn": "", "ForceCn": "CN", "ForceHcn": "HCN"}
_ARRANGE_LABELS: dict[str, str] = {
    "Normal": "NORMAL", "Mirror": "MIRROR", "Random": "RANDOM", "RRandom": "R-RANDOM",
    "SRandom": "S-RANDOM", "HRandom": "H-RANDOM", "Spiral": "SPIRAL",
}

# ベスト記録の対象になるプレイだけを見る
_ELIGIBLE = "h.autoplay = 0 AND h.normal_best_eligible = 1"


def parse_clear(name: str | None) -> int:
    if name is None:
        return 0
    try:
        return _CLEARS[name]
    except KeyError:
        raise SourceError(f"未対応のランプ種別です: {name}（BMZ の新しいバージョンの可能性があります）") from None


def _arrange(name: str | None) -> str:
    return _ARRANGE_LABELS.get(name, name) if name else ""


def _ln_label(policy: str) -> str:
    return _LN_LABELS.get(policy, policy)


def list_profiles(root: Path) -> list[str]:
    profiles = root / "data" / "profiles"
    if not profiles.is_dir():
        return []
    return sorted(p.name for p in profiles.iterdir() if (p / "score.db").is_file())


def active_profile(root: Path) -> str:
    """BMZ で選択中のプロファイル。設定から分からなければ最初に見つかったものを使う。"""
    profiles = list_profiles(root)
    if not profiles:
        raise SourceError(f"BMZ のプレイデータが見つかりません: {root}\nbmz-player.exe のあるフォルダを指定してください。")
    config = root / "data" / "config.toml"
    try:
        active = tomllib.loads(config.read_text(encoding="utf-8")).get("active_profile") if config.is_file() else None
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise SourceError(f"BMZ の設定を読めませんでした: {config}\n{e}") from e
    return active if active in profiles else profiles[0]


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT 1 FROM main.sqlite_master WHERE name = ?", (name,)).fetchone() is not None


@dataclass(frozen=True, slots=True)
class BmzSource:
    root: Path
    profile: str
    rule_modes: tuple[str, ...]

    @property
    def _score_db(self) -> Path:
        return self.root / "data" / "profiles" / self.profile / "score.db"

    @property
    def _library_db(self) -> Path:
        return self.root / "data" / "library.db"

    @property
    def _rules(self) -> str:
        return ",".join("?" * len(self.rule_modes))

    def songs(self) -> list[Song]:
        with open_readonly(self._score_db, lib=self._library_db) as conn:
            # 取り込み元のプレイ回数は score_best ではなく集計表に入っている
            counted = _has_table(conn, "chart_select_counts")
            counts = "n.play_count, n.clear_count" if counted else "b.play_count, b.clear_count"
            join = (
                "LEFT JOIN chart_select_counts n USING (chart_sha256, ln_policy, double_option, rule_mode)"
                if counted else ""
            )
            rows = conn.execute(f"""
                WITH last AS (
                    SELECT chart_sha256, ln_policy, double_option, rule_mode, MAX(played_at) AS at
                    FROM score_history GROUP BY 1, 2, 3, 4
                )
                SELECT b.chart_sha256 AS sha, b.ln_policy AS ln, b.double_option AS dbl,
                       b.clear_type, b.ex_score, b.bp, COALESCE(last.at, b.played_at) AS at,
                       {counts}, h.arrange,
                       c.title, c.subtitle, c.artist, c.play_level, c.mode, c.total_notes,
                       COALESCE(c.min_bpm, c.initial_bpm) AS min_bpm, COALESCE(c.max_bpm, c.initial_bpm) AS max_bpm
                FROM score_best b
                {join}
                LEFT JOIN last USING (chart_sha256, ln_policy, double_option, rule_mode)
                LEFT JOIN score_history h ON h.id = b.best_score_history_id
                JOIN (SELECT * FROM lib.charts GROUP BY sha256) c ON c.sha256 = b.chart_sha256
                WHERE b.rule_mode IN ({self._rules})
            """, self.rule_modes).fetchall()
        return [
            Song(
                key=ScoreKey(r["sha"], r["ln"], r["dbl"]),
                title=full_title(r["title"], r["subtitle"], _ln_label(r["ln"])),
                artist=r["artist"],
                level=r["play_level"],
                mode=r["mode"],
                clear=parse_clear(r["clear_type"]),
                exscore=r["ex_score"],
                notes=r["total_notes"],
                minbp=r["bp"],
                playcount=r["play_count"] or 0,
                clearcount=r["clear_count"] or 0,
                arrange=_arrange(r["arrange"]),
                last_played=to_datetime(r["at"]),
                min_bpm=r["min_bpm"] or 0,
                max_bpm=r["max_bpm"] or 0,
            )
            for r in rows
        ]

    def lamp_updates(self) -> list[LampUpdate]:
        """BMZ でのプレイと、beatoraja から取り込んだ更新履歴。日時の無い LR2 の取り込み分は含めない。"""
        with open_readonly(self._score_db, lib=self._library_db) as conn:
            events = [
                (ScoreKey(r["sha"], r["ln"], r["dbl"]), r["at"], parse_clear(r["old"]), parse_clear(r["new"]), r["ex"], r["bp"])
                for r in conn.execute(f"""
                    SELECT h.chart_sha256 AS sha, h.ln_policy AS ln, h.double_option AS dbl, h.played_at AS at,
                           h.old_clear_type AS old, h.clear_type AS new, h.ex_score AS ex, h.bp
                    FROM score_history h
                    WHERE h.source_kind = 'Local' AND {_ELIGIBLE} AND h.rule_mode IN ({self._rules})
                """, self.rule_modes)
            ]
            if _has_table(conn, "imported_best_updates"):
                events += [
                    (ScoreKey(r["target_hash"], r["ln_policy"], "Off"), r["played_at"],
                     r["old_clear"], r["new_clear"], r["new_ex"], r["new_bp"])
                    for r in conn.execute(f"""
                        SELECT * FROM imported_best_updates
                        WHERE target_kind = 'chart' AND rule_mode IN ({self._rules})
                    """, self.rule_modes)
                ]
            charts = {
                r["sha256"]: r for r in conn.execute("SELECT sha256, title, subtitle, mode FROM lib.charts")
            }
        return [
            LampUpdate(
                key=key,
                date=to_datetime(at),
                title=full_title(chart["title"], chart["subtitle"], _ln_label(key.ln)) if chart else key.sha256[:12],
                mode=chart["mode"] if chart else "",
                old_clear=old, clear=new, score=ex, minbp=bp,
            )
            for key, at, old, new, ex, bp in sorted(events, key=lambda e: e[1], reverse=True)
            if new > old
            for chart in (charts.get(key.sha256),)
        ]

    def plays(self, key: ScoreKey) -> list[Play]:
        params = (*key, *self.rule_modes)
        with open_readonly(self._score_db) as conn:
            history = conn.execute(f"""
                SELECT h.*, fast_pgreat + slow_pgreat AS pg, fast_great + slow_great AS gr,
                       fast_good + slow_good AS gd, fast_bad + slow_bad AS bd,
                       fast_poor + slow_poor + fast_empty_poor + slow_empty_poor AS pr
                FROM score_history h
                WHERE h.chart_sha256 = ? AND h.ln_policy = ? AND h.double_option = ?
                  AND h.rule_mode IN ({self._rules}) AND {_ELIGIBLE}
            """, params).fetchall()
            updates = conn.execute(f"""
                SELECT * FROM imported_best_updates
                WHERE target_kind = 'chart' AND target_hash = ? AND ln_policy = ? AND rule_mode IN ({self._rules})
            """, (key.sha256, key.ln, *self.rule_modes)).fetchall() if (
                key.double == "Off" and _has_table(conn, "imported_best_updates")) else []

        def judges(r: sqlite3.Row) -> Judges:
            return Judges(r["pg"], r["gr"], r["gd"], r["bd"], r["pr"], _arrange(r["arrange"]))

        imported_judges = {r["played_at"]: judges(r) for r in history if r["source_kind"] == "Beatoraja"}
        # beatoraja の取り込み分は updates 側に全履歴があるので、history からは判定内訳だけ使う
        own = [
            (r["played_at"], Play(
                to_datetime(r["played_at"]), parse_clear(r["old_clear_type"]), parse_clear(r["clear_type"]),
                r["ex_score"], r["bp"], r["max_combo"], judges(r), imported=r["source_kind"] != "Local"))
            for r in history if r["source_kind"] != "Beatoraja"
        ]
        imported = [
            (r["played_at"], Play(
                to_datetime(r["played_at"]), r["old_clear"], r["new_clear"], r["new_ex"], r["new_bp"],
                r["new_combo"], imported_judges.get(r["played_at"])))
            for r in updates
        ]
        return [play for _, play in sorted(own + imported, key=lambda p: p[0], reverse=True)]

    def lamps_at(self, timestamp: int) -> dict[str, int]:
        with open_readonly(self._score_db) as conn:
            pairs = [
                (sha, parse_clear(name)) for sha, name in conn.execute(f"""
                    SELECT DISTINCT h.chart_sha256, h.clear_type FROM score_history h
                    WHERE h.played_at <= ? AND {_ELIGIBLE} AND h.rule_mode IN ({self._rules})
                """, (timestamp, *self.rule_modes))
            ]
            if _has_table(conn, "imported_best_updates"):
                pairs += [tuple(r) for r in conn.execute(f"""
                    SELECT target_hash, MAX(new_clear) FROM imported_best_updates
                    WHERE target_kind = 'chart' AND played_at <= ? AND rule_mode IN ({self._rules})
                    GROUP BY target_hash
                """, (timestamp, *self.rule_modes))]
        best: dict[str, int] = {}
        for sha, clear in pairs:
            best[sha] = max(clear, best.get(sha, 0))
        return best

    def titles(self, sha256s: Iterable[str]) -> dict[str, str]:
        wanted = set(sha256s)
        with open_readonly(self._library_db) as conn:
            listed = conn.execute("SELECT sha256, title FROM difficulty_table_entries WHERE title != ''").fetchall()
            owned = conn.execute("SELECT sha256, title, subtitle FROM charts").fetchall()
        return {
            **{r["sha256"]: r["title"] for r in listed if r["sha256"] in wanted},
            **{r["sha256"]: full_title(r["title"], r["subtitle"]) for r in owned if r["sha256"] in wanted},
        }

    def tables(self) -> TableData:
        """BMZ が取得済みの難易度表。sha256 の無い掲載譜面は、所持していれば md5 から補う。"""
        with open_readonly(self._library_db) as conn:
            infos = conn.execute("SELECT id, name, symbol, level_order FROM difficulty_tables ORDER BY id").fetchall()
            md5s = {r["md5"]: r["sha256"] for r in conn.execute("SELECT md5, sha256 FROM charts")}
            rows = conn.execute("SELECT table_id, level, md5, sha256 FROM difficulty_table_entries ORDER BY id").fetchall()
        by_id = {r["id"]: r for r in infos}
        # dict を順序つき集合として使い、同じ譜面の重複掲載をまとめる
        entries: dict[str, dict[TableEntry, None]] = {}
        for r in rows:
            sha = r["sha256"] if len(r["sha256"]) == 64 else md5s.get(r["md5"])
            info = by_id.get(r["table_id"])
            if sha and info:
                entries.setdefault(sha, {})[TableEntry(info["name"], info["symbol"], r["level"])] = None
        return TableData(
            {sha: tuple(found) for sha, found in entries.items()},
            {r["name"]: _level_order(r["name"], r["level_order"]) for r in infos},
        )


def _level_order(name: str, raw: str) -> tuple[str, ...]:
    try:
        parsed: object = json.loads(raw)
    except json.JSONDecodeError as e:
        raise SourceError(f"難易度表「{name}」のレベル順を読めませんでした: {e}") from e
    return tuple(str(x) for x in parsed) if isinstance(parsed, list) else ()
