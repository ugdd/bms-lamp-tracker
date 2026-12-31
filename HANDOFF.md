# BMS Lamp Tracker — 引き継ぎ資料

beatoraja / BMZ Player の SQLite DB からランプ・スコア履歴を表示する Windows デスクトップアプリ。
Python 3.14 / PySide6。使いかたは README.md を参照。

## コマンド

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python main.py                          # 起動
.venv\Scripts\python -m unittest                      # テスト
.venv\Scripts\pyinstaller --noconfirm BMS_Lamp_Tracker.spec  # dist\BMS_Lamp_Tracker.exe を作成
```

## 構成

| ファイル | 役割 |
|---|---|
| `main.py` | 起動処理（ログ・テーマ・ウィンドウ） |
| `config.py` | ランプの名称と色、鍵盤・配置のラベル、データ元の一覧（`SOURCES`） |
| `models.py` | 共通モデルと、データ元の取り決め（`Source` Protocol） |
| `db.py` | beatoraja 本体の読み取り（`BeatorajaSource`） |
| `bmz.py` | BMZ の読み取り（`BmzSource`） |
| `table_loader.py` | beatoraja 用の難易度表の取得とキャッシュ |
| `lamp_stats.py` | 絞り込み・レベル別集計（副作用なし） |
| `settings.py` | `settings.json` の読み書き |
| `ui/window.py` | メインウィンドウと画面の状態 |
| `ui/record_table.py` | ランプの色帯付きの表 |
| `ui/lamp_widgets.py` | ランプグラフと内訳の描画 |
| `ui/detail.py` | 右側の詳細パネル |
| `ui/settings_dialog.py` | 設定画面 |
| `ui/theme.py` | ダーク / ライトの配色 |
| `ui/worker.py` | 別スレッド実行。結果は画面側のスレッドで受け取る |

画面は `Source` だけに依存する。データ元を増やすときは `Source` を実装し、`config.SOURCES` と `ui/window.py` の `open_source` に足す。

## デザイン方針

UI は無彩色にし、色はランプだけに使う。ランプ色はテーマごとに `config.LAMPS` で定義する。

## beatoraja DB の注意点

- `score.db` / `scorelog.db` の `mode` は **LN モード**（0=LN, 1=CN, 2=HCN）で、鍵盤数ではない。鍵盤数は `songdata.db` の `mode`（5, 7, 9, 10, 14, 25, 50）を使う。結合は sha256 だけで行う
- `sha256` が 64 文字でない行はコースの記録なので除外する
- `option`（配置）は 0=NORMAL, 1=MIRROR, 2=RANDOM, 3=R-RANDOM, 4=S-RANDOM …。DP は 10 の位が 2P 側。BMZ に取り込まれた同じ記録の `arrange` と照合して確認済み
- `clear` は 0=NO PLAY 〜 10=MAX（`config.LAMPS`）
- EX スコア = `(epg + lpg) * 2 + egr + lgr`

## BMZ DB の注意点

- 場所は `data/library.db`（譜面・難易度表）と `data/profiles/<名前>/score.db`（記録）。プロファイルは `data/config.toml` の `active_profile` を使う
- ルールは `rule_mode` 列。`Beatoraja` / `Lr2Oraja` / `Lr2` / `Dx`。LR2 は版によって `OpenLr2` の可能性があるため両方を対象にしている
- ベスト記録の主キーは `(chart_sha256, ln_policy, double_option, rule_mode)`
- `score_history.source_kind`
  - `Local`：BMZ でのプレイ。`old_clear_type` が直前のベスト
  - `Beatoraja`：beatoraja からの取り込み。更新履歴の全件は `imported_best_updates` にあるので、こちらは判定内訳の補完にだけ使う
  - `Lr2`：LR2 からの取り込み。`played_at` は取り込み時刻なので、更新履歴には出さない
- プレイ回数は `score_best` ではなく `chart_select_counts` を使う（取り込み元の回数を含む）
- 難易度表の掲載譜面は sha256 が空のことがあり、その場合は md5 で `charts` から補う

## 既知の制約

- 難易度表に載っていても、sha256 が無く、譜面も持っていないものは集計に含まれない
- beatoraja 用の難易度表は 1 つずつ順に取得するため、表が多いと数分かかる
- 取得済みの難易度表キャッシュに期限は無く、「難易度表を更新」で取り直す
