# BMS Lamp Tracker — 引き継ぎ資料

作成日: 2026-06-22

---

## プロジェクト概要

beatoraja の SQLite DB からランプ・スコア履歴を表示する Windows デスクトップ GUI。
Python 3.10+ / tkinter。後で PyInstaller で exe 化予定。

- **ルートディレクトリ**: `C:\Users\u_gdd\claude\bms-lamp-tracker\`
- **起動方法**: `python main.py`

---

## ファイル構成

| ファイル | 役割 |
|---|---|
| `main.py` | メインウィンドウ・詳細ウィンドウ・設定ダイアログ |
| `db.py` | SQLite 読み取り（score.db / scorelog.db / songdata.db） |
| `config.py` | 定数定義（CLEAR_TYPES, OPTION_LABELS, SCORE_MODE_LABELS） |
| `settings.py` | DB パスの設定管理（settings.json ↔ _cache） |
| `table_loader.py` | BMS 難易度表の URL 取得・キャッシュ・バックグラウンドロード |
| `settings.json` | ユーザー設定ファイル（自動生成） |
| `table_cache.json` | 難易度表データキャッシュ（TTL 24h、自動生成） |

---

## DB パス（デフォルト）

```
F:\beatoraja0.8.6\player\player1\score.db
F:\beatoraja0.8.6\player\player1\scorelog.db
F:\beatoraja0.8.6\player\player1\scoredatalog.db
F:\beatoraja0.8.6\songdata.db
```

---

## ランプ値マッピング（実測値）

| 値 | ラベル | 短縮 | バッジ色 |
|---|---|---|---|
| 0 | 未プレイ | --- | #2c2c3e |
| 1 | FAILED | FAILED | #cc2222 (赤) |
| 2 | ASSIST-EASY | A-EAS | #7722cc (紫) |
| 3 | EASY\* | EAS\* | #224499 (濃青) |
| 4 | EASY | EASY | #1155cc (青) |
| 5 | NORMAL | NORMAL | #118833 (緑) |
| 6 | HARD | HARD | #998800 (黄) |
| 7 | EX-HARD | EX-H | #cc5500 (橙) |
| 8 | FULL COMBO | FC | #008899 (シアン) |
| 9 | PERFECT | PFC | #9922cc (マゼンタ) |

---

## DB JOIN の注意点

- **score.db の mode 値**と **songdata.db の mode 値は別エンコード**（7K = 0 vs 7）
- JOIN は **sha256 のみ** で行うこと（mode は JOIN キーに使わない）
- score.db は読み取り専用: `sqlite3.connect(f"file:{path}?mode=ro", uri=True)`

---

## ExScore 計算

```
ExScore = (epg + lpg) * 2 + (egr + lgr)
MaxScore = notes * 2
```

---

## 今セッションで完了した変更

### 1. config.py
- **ランプ色更新**: IIDX/BMS 標準配色に刷新（row_bg/row_fg/badge_bg/badge_fg）
- **MIRROR 追加**: `OPTION_LABELS[8] = "MIRROR"` を追加
- **DIFFICULTY_LABELS 削除**: 難易度表機能に置き換えのため削除

### 2. table_loader.py（新規作成）
BMS 難易度表の取得・キャッシュモジュール。

```python
# 主な API
table_loader.load_cache()             # キャッシュ読み込み（TTL 24h）
table_loader.get_table_urls()         # config.json から tableURL 取得
table_loader.fetch_all_tables(urls)   # 全テーブル同期取得
table_loader.start_background_fetch(urls, on_done, on_progress)  # 非同期取得
table_loader.format_table_levels(entries, max_items=3)  # "★5 ☆8" 形式に変換
```

**テーブル取得フロー**:
1. `beatoraja config.json` の `tableURL` 配列から URL を読む
2. 各 HTML から `<meta name="bmstable" content="header.json">` を解析
3. header.json → `data_url` → データ JSON を取得
4. `{sha256: [{level, table_name, symbol, display}, ...]}` 形式でキャッシュ

### 3. db.py
- `get_all_lamp_updates(limit=2000)` 追加: scorelog.db の `clear > oldclear` 全件を songdata.db のタイトルと JOIN して返す

### 4. main.py
- `DIFFICULTY_LABELS` インポート・参照を全て削除
- `import table_loader` 追加
- `_diff_label()` ヘルパー削除
- `_COLS` から "diff" 列を削除、"table"（難易度表）列を追加
- `__init__`: `_table_data: dict`・`_history_data: list` を追加
- `_build_ui`: ttk.Notebook を追加（Tab1: 曲一覧、Tab2: 更新履歴）
  - ツールバーに「難易度表更新」ボタンと取得状況ラベルを追加
- `_sort_key`: "diff" ケース削除、"table" ケース追加
- `_populate_tree`: diff → table_data 参照に変更
- `_load_data`: 更新履歴ロード・難易度表初回自動ロードを追加
- 新規メソッド追加:
  - `_build_history_tab(parent)`: 更新履歴タブ UI 構築
  - `_populate_history(data)`: 更新履歴ツリー挿入
  - `_on_open_detail_from_history(event)`: 履歴タブからの詳細ウィンドウ開閉
  - `_start_table_load()`: キャッシュ優先の難易度表ロード開始
  - `_reload_tables()`: 手動再取得
  - `_on_tables_loaded(data)`: ロード完了コールバック（メインスレッドに after で渡す）

---

## 未解決・検討事項

1. **scoredatalog.db のランプ値** — 詳細プレイログ画面で配置（option）が scoredatalog から取得されているが、MIRROR(=8) は実データに現れないことを確認済み（max option=6）。

2. **難易度表キャッシュ TTL** — 現在 24 時間固定（`table_loader.CACHE_TTL`）。手動更新ボタンで上書き可能。

3. **beatoraja config.json パス** — `table_loader.BEATORAJA_CFG` にハードコード (`F:\beatoraja0.8.6\config.json`)。設定ダイアログに追加するか検討。

4. **テーブルURLタイムアウト** — Normal table (n-bm.sstpweb.com 系) は応答が遅い場合あり。TIMEOUT=10秒で個別スキップ。

5. **更新履歴の並び替え** — 現在固定（DB 取得時点で `ORDER BY date DESC`）。将来的に列クリックでのソートも可能。

---

## 変更ガイドライン（次回セッション向け）

- `_diff_label` はすでに削除済み。songdata.db の `difficulty` フィールド（1〜5）はもう表示しない。
- 難易度表ロード完了後に `_apply_filters()` が呼ばれるので、難易度表データは常に最新。
- `_table_data` のキー: sha256 文字列（大文字小文字はDBに依存）。
- 詳細ウィンドウに難易度表情報を表示したい場合: `DetailWindow._build()` の meta テキストに `table_loader.format_table_levels(...)` を追加する。
- PyInstaller での exe 化: 外部ファイル（`settings.json`, `table_cache.json`）は `--add-data` で含める必要なし（実行ファイルと同じディレクトリに自動生成）。

---

## 既知の制約

- `.bmt` ファイル（beatoraja テーブルキャッシュ）はバイナリ形式で解析不可。Web API から取得する。
- oraja.katand.net はシングルページアプリで、HTML/CSS 直接取得不可。ランプ色は IIDX 標準を使用。
- PowerShell での複合コマンドは `&&` 不可、`;` を使うこと。
