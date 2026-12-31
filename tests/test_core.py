"""python -m unittest で実行する。DB はすべて一時フォルダに作った見本を使う。"""

import json
import sqlite3
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

import settings
from bmz import BmzSource, active_profile, parse_clear
from config import SOURCES
from db import BeatorajaSource, arrange_label
from lamp_stats import Filter, level_rows, level_text, visible_tables
from models import ScoreKey, SourceError, TableData, TableEntry

A, B, C = "a" * 64, "b" * 64, "c" * 64


def make_db(path: Path, script: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.executescript(script)
    conn.close()


class TempDirTest(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)


class BmzTest(TempDirTest):
    def setUp(self) -> None:
        super().setUp()
        data = self.dir / "data"
        judges = ["pgreat", "great", "good", "bad", "poor", "empty_poor"]
        cols = ", ".join(f"{s}_{j} INTEGER DEFAULT 1" for j in judges for s in ("fast", "slow"))
        make_db(data / "library.db", f"""
            CREATE TABLE charts (sha256, md5, title, subtitle, artist, play_level, mode, total_notes,
                                 initial_bpm, min_bpm, max_bpm);
            INSERT INTO charts VALUES
                ('{A}', 'md5a', 'Song A', '[EX]', 'x', '12', '7K', 1000, 150, NULL, NULL),
                ('{B}', 'md5b', 'Song B', '', 'y', '3', '14K', 500, 150, 100, 200);
            CREATE TABLE difficulty_tables (id, name, symbol, level_order);
            INSERT INTO difficulty_tables VALUES (1, 'Table', '★', '["1","2","X"]');
            CREATE TABLE difficulty_table_entries (id, table_id, level, md5, sha256, title);
            INSERT INTO difficulty_table_entries VALUES
                (1, 1, 'X', '', '{A}', 'A'), (2, 1, '2', 'md5b', '', 'B'),
                (3, 1, '1', '', '{C}', 'Song C'), (4, 1, 'X', 'md5a', '', 'A');
        """)
        make_db(data / "profiles" / "p1" / "score.db", f"""
            CREATE TABLE score_best (chart_sha256, ln_policy, double_option, rule_mode, clear_type, ex_score, bp,
                                     played_at, play_count, clear_count, best_score_history_id);
            CREATE TABLE score_history (id INTEGER PRIMARY KEY, chart_sha256, ln_policy DEFAULT 'ForceLn',
                double_option DEFAULT 'Off', rule_mode, played_at, clear_type, old_clear_type, ex_score, bp DEFAULT 5,
                max_combo DEFAULT 9, arrange DEFAULT 'Random', source_kind, autoplay DEFAULT 0,
                normal_best_eligible DEFAULT 1, {cols});
            INSERT INTO score_history (id, chart_sha256, rule_mode, played_at, clear_type, old_clear_type, ex_score, source_kind)
                VALUES (1, '{A}', 'Beatoraja', 300, 'ExHard', 'Hard', 1500, 'Local'),
                       (2, '{A}', 'Lr2Oraja', 300, 'Hard', NULL, 1500, 'Local'),
                       (3, '{A}', 'Dx', 300, 'Failed', NULL, 1100, 'Local'),
                       (4, '{B}', 'Lr2', 200, 'Easy', NULL, 700, 'Lr2'),
                       (5, '{A}', 'Beatoraja', 100, 'Hard', NULL, 1400, 'Beatoraja');
            INSERT INTO score_history (id, chart_sha256, rule_mode, played_at, clear_type, ex_score, source_kind, autoplay)
                VALUES (6, '{A}', 'Dx', 400, 'Max', 2000, 'Local', 1);
            INSERT INTO score_best VALUES
                ('{A}', 'ForceLn', 'Off', 'Beatoraja', 'ExHard', 1500, 5, 300, 2, 2, 1),
                ('{A}', 'ForceLn', 'Off', 'Lr2Oraja', 'Hard', 1500, 5, 300, 1, 1, 2),
                ('{A}', 'ForceLn', 'Off', 'Dx', 'Failed', 1100, 5, 300, 1, 0, 3),
                ('{B}', 'ForceLn', 'Off', 'Lr2', 'Easy', 700, 5, 200, 1, 1, 4);
            CREATE TABLE imported_best_updates (target_kind, target_hash, ln_policy, rule_mode, played_at,
                old_clear, new_clear, old_ex, new_ex, new_combo, new_bp);
            INSERT INTO imported_best_updates VALUES
                ('chart', '{A}', 'ForceLn', 'Beatoraja', 50, 0, 4, 0, 1000, 9, 40),
                ('chart', '{A}', 'ForceLn', 'Beatoraja', 100, 4, 6, 1000, 1400, 9, 20);
        """)

    def source(self, source_id: str) -> BmzSource:
        spec = next(s for s in SOURCES if s.id == source_id)
        return BmzSource(self.dir, active_profile(self.dir), spec.rule_modes)

    def test_rules_are_separated(self) -> None:
        clears = {s.id: [(x.key.sha256, x.clear) for x in self.source(s.id).songs()] for s in SOURCES if s.is_bmz}
        self.assertEqual(clears, {
            "bmz-beatoraja": [(A, 7)], "bmz-lr2oraja": [(A, 6)], "bmz-lr2": [(B, 4)], "bmz-dx": [(A, 1)],
        })

    def test_song_details(self) -> None:
        song = self.source("bmz-beatoraja").songs()[0]
        self.assertEqual((song.title, song.mode, song.arrange, song.min_bpm, song.score_pct),
                         ("Song A [EX]", "7K", "RANDOM", 150, 75.0))

    def test_updates_merge_imported_and_local(self) -> None:
        updates = self.source("bmz-beatoraja").lamp_updates()
        self.assertEqual([(u.old_clear, u.clear) for u in updates], [(6, 7), (4, 6), (0, 4)])

    def test_plays_attach_judges_without_duplicates(self) -> None:
        plays = self.source("bmz-beatoraja").plays(ScoreKey(A, "ForceLn", "Off"))
        self.assertEqual([p.clear for p in plays], [7, 6, 4])
        self.assertEqual([p.judges is not None for p in plays], [True, True, False])

    def test_lr2_import_is_flagged_and_not_in_updates(self) -> None:
        source = self.source("bmz-lr2")
        self.assertTrue(source.plays(ScoreKey(B, "ForceLn", "Off"))[0].imported)
        self.assertEqual(source.lamp_updates(), [])
        self.assertEqual(source.lamps_at(200), {B: 4})

    def test_lamps_at_past_date_ignores_autoplay(self) -> None:
        self.assertEqual(self.source("bmz-beatoraja").lamps_at(60), {A: 4})
        self.assertEqual(self.source("bmz-dx").lamps_at(999), {A: 1})

    def test_tables(self) -> None:
        tables = self.source("bmz-dx").tables()
        rows = level_rows(tables, "Table", {A: 7})
        self.assertEqual([(r.label, r.sha256s) for r in rows], [("★1", (C,)), ("★2", (B,)), ("★X", (A,))])
        self.assertEqual(rows[2].counts, {7: 1})
        self.assertEqual(self.source("bmz-dx").titles([A, C]), {A: "Song A [EX]", C: "Song C"})

    def test_errors(self) -> None:
        with self.assertRaises(SourceError):
            active_profile(self.dir / "nothing")
        with self.assertRaises(SourceError):
            parse_clear("SuperHard")


class BeatorajaTest(TempDirTest):
    def setUp(self) -> None:
        super().setUp()
        d = self.dir
        judge = "epg, lpg, egr, lgr"
        make_db(d / "score.db", f"""
            CREATE TABLE score (sha256, mode, clear, {judge}, notes, minbp, playcount, clearcount, option, date);
            INSERT INTO score VALUES ('{A}', 0, 6, 100, 50, 20, 10, 200, 3, 9, 4, 2, 100),
                                     ('{A}{B}', 0, 6, 1, 1, 1, 1, 9, 3, 9, 4, 2, 100);
        """)
        make_db(d / "songdata.db", f"""
            CREATE TABLE song (sha256, md5, title, subtitle, artist, level, mode, minbpm, maxbpm, path);
            INSERT INTO song VALUES ('{A}', '{"d" * 32}', 'Song', '', 'x', 10, 5, 120, 120, '1'),
                                    ('{A}', '{"d" * 32}', 'Song', '', 'x', 10, 5, 120, 120, '2');
        """)
        make_db(d / "scorelog.db", f"""
            CREATE TABLE scorelog (sha256, mode, clear, oldclear, score, combo, minbp, date);
            INSERT INTO scorelog VALUES ('{A}', 0, 4, 0, 200, 9, 9, 50), ('{A}', 0, 6, 4, 330, 9, 3, 100),
                                        ('{A}', 0, 6, 6, 340, 9, 3, 150);
        """)
        self.source = BeatorajaSource(d / "score.db", d / "scorelog.db", d / "missing.db", d / "songdata.db")

    def test_songs_use_key_mode_of_songdata(self) -> None:
        songs = self.source.songs()
        self.assertEqual([(s.mode, s.arrange, s.exscore) for s in songs], [("5K", "RANDOM", 330)])

    def test_history(self) -> None:
        self.assertEqual([u.clear for u in self.source.lamp_updates()], [6, 4])
        self.assertEqual(self.source.lamps_at(60), {A: 4})

    def test_plays_work_without_scoredatalog(self) -> None:
        with self.assertLogs("db", "WARNING"):
            plays = self.source.plays(ScoreKey(A, "0"))
        self.assertEqual([p.is_lamp_up for p in plays], [False, True, True])
        self.assertEqual(plays[0].date, datetime.fromtimestamp(150))

    def test_arrange(self) -> None:
        self.assertEqual((arrange_label(1), arrange_label(12, 14)), ("MIRROR", "RANDOM / MIRROR"))


class StatsAndSettingsTest(TempDirTest):
    def test_level_text_and_hidden_tables(self) -> None:
        entries = (TableEntry("T1", "★", "5"), TableEntry("T1", "★", "6"), TableEntry("T2", " st", "2"))
        self.assertEqual(level_text(entries), "★5 st2")
        tables = visible_tables(TableData({A: entries, B: entries[:1]}, {}), {"T1"})
        self.assertEqual(tables.entries, {A: entries[2:]})

    def test_natural_level_order(self) -> None:
        levels = ["10", "2", "X", "0-"]
        tables = TableData({str(i) * 64: (TableEntry("T", "", lv),) for i, lv in enumerate(levels)}, {})
        self.assertEqual([r.label for r in level_rows(tables, "T", {})], ["0-", "2", "10", "X"])

    def test_filter_matches_any_text(self) -> None:
        condition = Filter(text=" SONG ", clear=6)
        self.assertTrue(condition._matches("7K", 6, "My Song"))
        self.assertFalse(condition._matches("7K", 5, "My Song"))

    def test_settings_round_trip_and_old_file(self) -> None:
        path = self.dir / "settings.json"
        path.write_text(json.dumps({"score_db": "x.db", "hidden_tables": ["T"], "theme": "pink", "old": 1}), "utf-8")
        loaded = settings.load(path)
        self.assertEqual((loaded.score_db, loaded.hidden_tables, loaded.theme), ("x.db", ("T",), "dark"))
        settings.save(loaded, path)
        self.assertEqual(settings.load(path), loaded)


if __name__ == "__main__":
    unittest.main()
