"""BMS Lamp Tracker - beatoraja 本体の DB（読み取り専用）"""

from __future__ import annotations

import logging
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from config import ARRANGES, KEY_MODES, LN_MODES
from models import Judges, LampUpdate, Play, ScoreKey, Song, SourceError, full_title, to_datetime

logger = logging.getLogger(__name__)

_DP_MODES = {10, 14, 50}


@contextmanager
def open_readonly(main: Path, **attached: Path) -> Iterator[sqlite3.Connection]:
    """main を開き、attached を「引数名 = スキーマ名」でつなぐ。すべて読み取り専用。"""
    for path in (main, *attached.values()):
        if not path.is_file():
            raise SourceError(f"データベースが見つかりません: {path}")
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(_ro_uri(main), uri=True)
        conn.row_factory = sqlite3.Row
        for schema, path in attached.items():
            conn.execute(f"ATTACH DATABASE ? AS {schema}", (_ro_uri(path),))
        yield conn
    except sqlite3.Error as e:
        raise SourceError(f"データベースを読めませんでした: {main}\n{e}") from e
    finally:
        if conn is not None:
            conn.close()


def _ro_uri(path: Path) -> str:
    return f"{path.resolve().as_uri()}?mode=ro"


def arrange_label(option: int | None, key_mode: int | None = None) -> str:
    value = option or 0
    first = ARRANGES.get(value % 10, str(value % 10))
    if key_mode not in _DP_MODES:
        return first
    second = value // 10 % 10
    return f"{first} / {ARRANGES.get(second, str(second))}"


# 同じ譜面が複数フォルダにあっても 1 件にまとめる
_SONG_META = "(SELECT * FROM songdb.song GROUP BY sha256)"


@dataclass(frozen=True, slots=True)
class BeatorajaSource:
    score_db: Path
    scorelog_db: Path
    scoredatalog_db: Path
    songdata_db: Path

    def songs(self) -> list[Song]:
        """score.db の mode は LN モードなので、songdata とは sha256 だけで結合する。"""
        with open_readonly(self.score_db, songdb=self.songdata_db) as conn:
            rows = conn.execute(f"""
                SELECT s.sha256, s.mode AS ln, s.clear, s.minbp, s.playcount, s.clearcount,
                       s.option, s.date, s.notes,
                       (s.epg + s.lpg) * 2 + s.egr + s.lgr AS exscore,
                       g.title, g.subtitle, g.artist, g.level, g.mode AS keys, g.minbpm, g.maxbpm
                FROM score s JOIN {_SONG_META} g ON g.sha256 = s.sha256
                WHERE TRIM(g.title) != '' OR TRIM(g.artist) != ''
            """).fetchall()
        return [
            Song(
                key=ScoreKey(r["sha256"], str(r["ln"])),
                title=full_title(r["title"], r["subtitle"] or "", LN_MODES.get(r["ln"], "")),
                artist=r["artist"] or "",
                level=str(r["level"] or ""),
                mode=KEY_MODES.get(r["keys"], f"mode{r['keys']}"),
                clear=r["clear"],
                exscore=r["exscore"] or 0,
                notes=r["notes"] or 0,
                minbp=r["minbp"],
                playcount=r["playcount"] or 0,
                clearcount=r["clearcount"] or 0,
                arrange=arrange_label(r["option"], r["keys"]),
                last_played=to_datetime(r["date"]),
                min_bpm=r["minbpm"] or 0,
                max_bpm=r["maxbpm"] or 0,
            )
            for r in rows
        ]

    def lamp_updates(self) -> list[LampUpdate]:
        with open_readonly(self.scorelog_db, songdb=self.songdata_db) as conn:
            rows = conn.execute(f"""
                SELECT l.sha256, l.mode AS ln, l.date, l.clear, l.oldclear, l.score, l.minbp,
                       g.title, g.subtitle, g.mode AS keys
                FROM scorelog l LEFT JOIN {_SONG_META} g ON g.sha256 = l.sha256
                WHERE l.clear > l.oldclear AND LENGTH(l.sha256) = 64
                ORDER BY l.date DESC
            """).fetchall()
        return [
            LampUpdate(
                key=ScoreKey(r["sha256"], str(r["ln"])),
                date=to_datetime(r["date"]),
                title=full_title(r["title"] or r["sha256"][:12], r["subtitle"] or "", LN_MODES.get(r["ln"], "")),
                mode=KEY_MODES.get(r["keys"], ""),
                old_clear=r["oldclear"],
                clear=r["clear"],
                score=r["score"] or 0,
                minbp=r["minbp"],
            )
            for r in rows
        ]

    def plays(self, key: ScoreKey) -> list[Play]:
        params = (key.sha256, int(key.ln))
        with open_readonly(self.scorelog_db) as conn:
            rows = conn.execute("""
                SELECT date, clear, oldclear, score, combo, minbp FROM scorelog
                WHERE sha256 = ? AND mode = ? ORDER BY date DESC
            """, params).fetchall()
        judges = self._judges(params)
        return [
            Play(to_datetime(r["date"]), r["oldclear"], r["clear"], r["score"] or 0,
                 r["minbp"], r["combo"] or 0, judges.get(r["date"]))
            for r in rows
        ]

    def _judges(self, params: tuple[str, int]) -> dict[int, Judges]:
        """判定内訳は補足情報なので、scoredatalog.db が無くてもプレイログ自体は表示する。"""
        try:
            with open_readonly(self.scoredatalog_db) as conn:
                rows = conn.execute("""
                    SELECT date, epg + lpg AS pg, egr + lgr AS gr, egd + lgd AS gd,
                           ebd + lbd AS bd, epr + lpr + ems + lms AS pr, option
                    FROM scoredatalog WHERE sha256 = ? AND mode = ?
                """, params).fetchall()
        except SourceError as e:
            logger.warning("判定内訳を読めませんでした: %s", e)
            return {}
        return {
            r["date"]: Judges(r["pg"], r["gr"], r["gd"], r["bd"], r["pr"], arrange_label(r["option"]))
            for r in rows
        }

    def lamps_at(self, timestamp: int) -> dict[str, int]:
        with open_readonly(self.scorelog_db) as conn:
            rows = conn.execute(
                "SELECT sha256, MAX(clear) FROM scorelog WHERE date <= ? GROUP BY sha256", (timestamp,)
            ).fetchall()
        return {sha: clear for sha, clear in rows}

    def titles(self, sha256s: Iterable[str]) -> dict[str, str]:
        wanted = set(sha256s)
        with open_readonly(self.songdata_db) as conn:
            rows = conn.execute("SELECT sha256, title, subtitle FROM song").fetchall()
        return {r["sha256"]: full_title(r["title"], r["subtitle"] or "") for r in rows if r["sha256"] in wanted}

    def md5_to_sha256(self) -> dict[str, str]:
        with open_readonly(self.songdata_db) as conn:
            rows = conn.execute(
                "SELECT md5, sha256 FROM song WHERE LENGTH(md5) = 32 AND LENGTH(sha256) = 64"
            ).fetchall()
        return {md5: sha for md5, sha in rows}
