"""
BMS Lamp Tracker - 難易度表ローダー
beatoraja config.json から tableURL を読み込み、各テーブルデータを取得してキャッシュする。
"""

import json
import logging
import re
import sys
import time
import threading
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Optional

import settings as _s

logger = logging.getLogger(__name__)


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).parent


CACHE_FILE = _base_dir() / "table_cache.json"
TIMEOUT    = 20
CACHE_TTL  = 86400  # 24 時間 (秒)

_CFG_ENCODINGS = ["utf-8", "utf-8-sig", "cp932", "shift_jis", "latin-1"]

_LoadCallback = Callable[[dict], None]


# ────────────────────────────────────────────────────────────
#  内部ユーティリティ
# ────────────────────────────────────────────────────────────

def _fetch(url: str) -> Optional[str]:
    try:
        req = urllib.request.Request(
            url, headers={"User-Agent": "BMS-LampTracker/1.0"}
        )
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return resp.read().decode("utf-8-sig", errors="ignore")
    except Exception as e:
        logger.debug("fetch failed %s: %s", url, e)
        return None


def _abs_url(url: str, base: str) -> str:
    """相対 URL を base に基づいて絶対 URL に変換する。urllib.parse.urljoin を使用。"""
    if url.startswith("http"):
        return url
    return urllib.parse.urljoin(base, url)


def _parse_bmstable_meta(html: str) -> Optional[str]:
    for pattern in [
        r'<meta[^>]+name=["\']bmstable["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+name=["\']bmstable["\']',
    ]:
        m = re.search(pattern, html, re.I)
        if m:
            return m.group(1)
    return None


def _fetch_table(
    html_url: str,
    md5_map: Optional[dict] = None,
) -> tuple[str, str, list[dict]]:
    """
    1テーブルを取得する。
    戻り値: (table_name, symbol, entries)
    entries は {"sha256": str, "level": str, "display": str, "table_name": str} のリスト。
    md5_map: {md5: sha256} マッピング。sha256 フィールドが無いテーブルのフォールバック用。
    """
    if html_url.lower().endswith(".json"):
        header_url = html_url
    else:
        html = _fetch(html_url)
        if not html:
            logger.warning("fetch failed (html): %s", html_url)
            return ("", "", [])

        meta_url = _parse_bmstable_meta(html)
        if not meta_url:
            logger.info("no bmstable meta: %s", html_url)
            return ("", "", [])

        header_url = _abs_url(meta_url, html_url)

    header_text = _fetch(header_url)
    if not header_text:
        logger.warning("fetch failed (header): %s", header_url)
        return ("", "", [])

    try:
        header = json.loads(header_text)
    except Exception as e:
        logger.warning("header JSON parse failed %s: %s", header_url, e)
        return ("", "", [])

    table_name = header.get("name", "")
    # symbol フィールドが無いテーブルは tag をフォールバックとして使う
    symbol     = header.get("symbol") or header.get("tag", "?")
    data_url   = header.get("data_url", "")
    if not data_url:
        logger.info("no data_url in header: %s", header_url)
        return (table_name, symbol, [])

    data_url  = _abs_url(data_url, header_url)
    data_text = _fetch(data_url)
    if not data_text:
        logger.warning("fetch failed (data): %s", data_url)
        return (table_name, symbol, [])

    try:
        data = json.loads(data_text)
    except Exception as e:
        logger.warning("data JSON parse failed %s: %s", data_url, e)
        return (table_name, symbol, [])

    entries: list[dict] = []
    skipped_no_sha = 0
    for item in data:
        sha = item.get("sha256") or ""
        if not sha:
            # md5 フォールバック (標準 32 文字 MD5 のみ対象)
            md5 = str(item.get("md5", ""))
            if len(md5) == 32 and md5_map:
                sha = md5_map.get(md5, "")
            if not sha:
                skipped_no_sha += 1
                continue
        level = str(item.get("level", "?"))
        entries.append({
            "sha256":     sha,
            "level":      level,
            "table_name": table_name,
            "symbol":     symbol,
            "display":    f"{symbol}{level}",
        })

    logger.info("table '%s' (%s): %d entries, %d skipped (no sha256/md5)",
                table_name, html_url, len(entries), skipped_no_sha)
    return (table_name, symbol, entries)


# ────────────────────────────────────────────────────────────
#  公開 API
# ────────────────────────────────────────────────────────────

def get_table_urls() -> list[str]:
    """beatoraja config.json から tableURL 一覧を取得。"""
    cfg_path = _s.get("beatoraja_config")
    for enc in _CFG_ENCODINGS:
        try:
            with open(cfg_path, encoding=enc) as f:
                cfg = json.load(f)
            urls = cfg.get("tableURL", [])
            logger.info("config.json (%s): %d table URLs", enc, len(urls))
            return urls
        except UnicodeDecodeError:
            continue
        except Exception as e:
            logger.error("config.json load failed: %s", e)
            return []
    logger.error("config.json: all encodings failed")
    return []


def load_cache() -> Optional[dict]:
    """
    キャッシュを読み込む。存在しない・破損の場合は None を返す。
    TTL はなく、「難易度表更新」ボタンで明示的に更新するまで保持する。
    戻り値: {sha256: [{"display": str, "table_name": str, ...}, ...]}
    """
    if not CACHE_FILE.exists():
        return None
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            cached = json.load(f)
        data = cached.get("data", {})
        logger.info("table cache loaded: %d sha256 entries", len(data))
        return data
    except Exception as e:
        logger.warning("cache load failed: %s", e)
        return None


def save_cache(data: dict) -> None:
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump({"_ts": time.time(), "data": data}, f, ensure_ascii=False)
        logger.info("table cache saved: %d sha256 entries", len(data))
    except Exception as e:
        logger.warning("cache save failed: %s", e)


def fetch_all_tables(
    urls: list[str],
    on_progress: Optional[Callable[[str, int, int], None]] = None,
    md5_map: Optional[dict] = None,
) -> dict:
    """
    全テーブルを取得してマージする（同期。バックグラウンドスレッドから呼ぶこと）。
    on_progress(table_name, current, total) で進捗通知。
    md5_map: {md5: sha256} — sha256 フィールドが無いテーブルのフォールバック。
    戻り値: {sha256: [entry, ...]}
    """
    combined: dict[str, list[dict]] = {}
    total = len(urls)
    logger.info("fetch_all_tables: %d URLs", total)

    for i, url in enumerate(urls):
        name, symbol, entries = _fetch_table(url, md5_map=md5_map)
        label = name or url
        if on_progress:
            on_progress(label, i + 1, total)
        for e in entries:
            sha = e["sha256"]
            combined.setdefault(sha, []).append({
                "level":      e["level"],
                "table_name": e["table_name"],
                "symbol":     e["symbol"],
                "display":    e["display"],
            })

    logger.info("fetch_all_tables done: %d sha256 entries", len(combined))
    save_cache(combined)
    return combined


def start_background_fetch(
    urls: list[str],
    on_done: _LoadCallback,
    on_progress: Optional[Callable[[str, int, int], None]] = None,
    md5_map: Optional[dict] = None,
) -> threading.Thread:
    """
    バックグラウンドスレッドで全テーブルを取得し、完了時に on_done を呼ぶ。
    (on_done は子スレッドから呼ばれるため、tkinter の after() でラップすること)
    """
    def _run():
        data = fetch_all_tables(urls, on_progress=on_progress, md5_map=md5_map)
        on_done(data)

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    return t


def format_table_levels(entries: list[dict], max_items: int = 3) -> str:
    """
    テーブルエントリ一覧を短い表示文字列にまとめる。
    例: "★5 ☆8"
    """
    if not entries:
        return ""
    seen: set[str] = set()
    parts: list[str] = []
    for e in entries:
        key = e.get("table_name", "")
        if key in seen:
            continue
        seen.add(key)
        parts.append(e["display"])
        if len(parts) >= max_items:
            break
    return " ".join(parts)
