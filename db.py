"""
BMS Lamp Tracker - データアクセス層
beatoraja の各 SQLite DB を読み取り専用で参照します。
"""

import logging
import sqlite3
from datetime import datetime
import settings as _s

logger = logging.getLogger(__name__)


def _ro(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def get_all_scores() -> list[dict]:
    """
    score.db の全レコードを songdata.db のメタ情報と結合して返す。
    - score.db と songdata.db は mode エンコードが異なるため sha256 のみで JOIN。
    - 同一 sha256 が songdata に複数存在する場合、最初の 1 件を使用。
    """
    paths = _s.load()
    conn = _ro(paths["score_db"])
    songdata = paths["songdata_db"]
    conn.execute(f"ATTACH DATABASE 'file:{songdata}?mode=ro' AS songdb")

    rows = conn.execute("""
        SELECT
            s.sha256,
            s.mode,
            s.clear,
            s.minbp,
            s.playcount,
            s.clearcount,
            s.option,
            s.date,
            (s.epg + s.lpg) * 2 + (s.egr + s.lgr) AS exscore,
            s.notes                                  AS notes,
            COALESCE(sg.title,    '')  AS title,
            COALESCE(sg.subtitle, '')  AS subtitle,
            COALESCE(sg.artist,   '')  AS artist,
            COALESCE(sg.level,    0)   AS level,
            COALESCE(sg.difficulty, 0) AS difficulty,
            COALESCE(sg.maxbpm,   0)   AS maxbpm,
            COALESCE(sg.minbpm,   0)   AS minbpm
        FROM score s
        LEFT JOIN (
            SELECT sha256, title, subtitle, artist,
                   level, difficulty, maxbpm, minbpm
            FROM songdb.song
            GROUP BY sha256
        ) sg ON s.sha256 = sg.sha256
        ORDER BY s.clear DESC, s.date DESC
    """).fetchall()
    conn.close()

    result = []
    for r in rows:
        notes    = r["notes"] or 0
        exscore  = r["exscore"] or 0
        maxscore = notes * 2
        pct = round(exscore / maxscore * 100, 2) if maxscore > 0 else 0.0
        result.append({
            "sha256":     r["sha256"],
            "mode":       r["mode"],
            "clear":      r["clear"],
            "minbp":      r["minbp"] if r["minbp"] is not None else 0,
            "playcount":  r["playcount"] or 0,
            "clearcount": r["clearcount"] or 0,
            "option":     r["option"] or 0,
            "date":       datetime.fromtimestamp(r["date"]) if r["date"] else None,
            "exscore":    exscore,
            "maxscore":   maxscore,
            "score_pct":  pct,
            "title":      r["title"],
            "subtitle":   r["subtitle"],
            "artist":     r["artist"],
            "level":      r["level"],
            "difficulty": r["difficulty"],
            "maxbpm":     r["maxbpm"],
            "minbpm":     r["minbpm"],
        })
    return result


def get_lamp_history(sha256: str, mode: int) -> list[dict]:
    """
    scorelog.db から指定曲のランプ更新イベントを昇順で返す。
    clear > oldclear の行のみ（ランプが上がったプレイ）。
    """
    conn = _ro(_s.get("scorelog_db"))
    rows = conn.execute("""
        SELECT date, clear, oldclear, score, oldscore, minbp, oldminbp, combo
        FROM scorelog
        WHERE sha256 = ? AND mode = ? AND clear > oldclear
        ORDER BY date ASC
    """, (sha256, mode)).fetchall()
    conn.close()

    return [{
        "date":     datetime.fromtimestamp(r["date"]) if r["date"] else None,
        "clear":    r["clear"],
        "oldclear": r["oldclear"],
        "score":    r["score"]    or 0,
        "oldscore": r["oldscore"] or 0,
        "minbp":    r["minbp"]    if r["minbp"]    is not None else 0,
        "oldminbp": r["oldminbp"] if r["oldminbp"] is not None else 0,
        "combo":    r["combo"]    or 0,
    } for r in rows]


def get_play_log(sha256: str, mode: int) -> list[dict]:
    """
    scorelog.db から指定曲の全プレイ履歴を降順で返す。
    scoredatalog.db に対応データがあれば判定詳細を付加する。
    """
    log_conn = _ro(_s.get("scorelog_db"))
    log_rows = log_conn.execute("""
        SELECT date, clear, oldclear, score, oldscore, combo, oldcombo, minbp, oldminbp
        FROM scorelog
        WHERE sha256 = ? AND mode = ?
        ORDER BY date DESC
    """, (sha256, mode)).fetchall()
    log_conn.close()

    # scoredatalog から判定詳細を取得（date をキーにマッピング）
    detail_map: dict[int, dict] = {}
    try:
        dc = _ro(_s.get("scoredatalog_db"))
        detail_rows = dc.execute("""
            SELECT date, epg, lpg, egr, lgr, egd, lgd,
                   ebd, lbd, epr, lpr, ems, lms, option
            FROM scoredatalog
            WHERE sha256 = ? AND mode = ?
        """, (sha256, mode)).fetchall()
        dc.close()
        for d in detail_rows:
            detail_map[d["date"]] = dict(d)
    except Exception:
        pass

    result = []
    for r in log_rows:
        entry: dict = {
            "date":       datetime.fromtimestamp(r["date"]) if r["date"] else None,
            "clear":      r["clear"],
            "oldclear":   r["oldclear"],
            "score":      r["score"]  or 0,
            "oldscore":   r["oldscore"] or 0,
            "combo":      r["combo"]  or 0,
            "minbp":      r["minbp"]  if r["minbp"]  is not None else 0,
            "oldminbp":   r["oldminbp"] if r["oldminbp"] is not None else 0,
            "is_lamp_up": r["clear"] > r["oldclear"],
            "detail":     detail_map.get(r["date"]),  # dict or None
        }
        result.append(entry)
    return result


def get_lamp_stats() -> dict[int, int]:
    """score.db のランプ分布を {clear_value: 曲数} で返す。"""
    conn = _ro(_s.get("score_db"))
    rows = conn.execute(
        "SELECT clear, COUNT(*) AS cnt FROM score GROUP BY clear"
    ).fetchall()
    conn.close()
    return {r["clear"]: r["cnt"] for r in rows}


def get_distinct_modes() -> list[int]:
    """score.db に存在する mode 値を昇順で返す。"""
    conn = _ro(_s.get("score_db"))
    rows = conn.execute(
        "SELECT DISTINCT mode FROM score ORDER BY mode"
    ).fetchall()
    conn.close()
    return [r["mode"] for r in rows]


def get_all_lamp_updates(limit: int = 2000) -> list[dict]:
    """
    全曲のランプ更新履歴を scorelog.db から取得し、songdata.db でタイトルを補完。
    clear > oldclear (ランプ上昇) のみ。日時降順。
    """
    conn = _ro(_s.get("scorelog_db"))
    songdata = _s.get("songdata_db")
    conn.execute(f"ATTACH DATABASE 'file:{songdata}?mode=ro' AS songdb")

    rows = conn.execute(f"""
        SELECT
            sl.date, sl.sha256, sl.mode,
            sl.clear, sl.oldclear,
            sl.score, sl.minbp, sl.combo,
            COALESCE(sg.title,  '') AS title,
            COALESCE(sg.artist, '') AS artist
        FROM scorelog sl
        LEFT JOIN (
            SELECT sha256, title, artist FROM songdb.song GROUP BY sha256
        ) sg ON sl.sha256 = sg.sha256
        WHERE sl.clear > sl.oldclear
        ORDER BY sl.date DESC
        LIMIT {int(limit)}
    """).fetchall()
    conn.close()

    return [{
        "date":     datetime.fromtimestamp(r["date"]) if r["date"] else None,
        "sha256":   r["sha256"],
        "mode":     r["mode"],
        "clear":    r["clear"],
        "oldclear": r["oldclear"],
        "score":    r["score"]  or 0,
        "minbp":    r["minbp"]  if r["minbp"] is not None else 0,
        "combo":    r["combo"]  or 0,
        "title":    r["title"],
        "artist":   r["artist"],
    } for r in rows]


def get_md5_to_sha256_map() -> dict[str, str]:
    """songdata.db の md5→sha256 マッピングを返す (標準 32 文字 md5 のみ)。"""
    conn = _ro(_s.get("songdata_db"))
    rows = conn.execute("""
        SELECT md5, sha256 FROM song
        WHERE length(md5) = 32 AND length(sha256) = 64
    """).fetchall()
    conn.close()
    result = {r["md5"]: r["sha256"] for r in rows}
    logger.debug("md5_to_sha256_map: %d entries", len(result))
    return result


def get_lamps_at_date(cutoff_ts: int) -> dict[str, int]:
    """
    cutoff_ts 時点での各 sha256 のベストランプ (MAX(clear)) を返す。
    scorelog.db の全履歴から、指定タイムスタンプ以前の最高ランプを集計。
    戻り値: {sha256: best_clear_value}
    """
    conn = _ro(_s.get("scorelog_db"))
    rows = conn.execute("""
        SELECT sha256, MAX(clear) AS best_clear
        FROM scorelog
        WHERE date <= ?
        GROUP BY sha256
    """, (cutoff_ts,)).fetchall()
    conn.close()
    return {r["sha256"]: r["best_clear"] for r in rows}
