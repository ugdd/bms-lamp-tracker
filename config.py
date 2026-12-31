"""
BMS Lamp Tracker - 定数定義
DB パスは settings.py / settings.json で管理します。
"""

# ---- クリアタイプ定義 ----
# beatoraja 0.8.6 の DB 実測値に基づくマッピング:
#   0=未プレイ  1=FAILED  2=ASSIST_EASY(variant/legacy)  3=ASSIST_EASY
#   4=EASY  5=NORMAL  6=HARD  7=EX-HARD  8=FULL_COMBO  9=PERFECT
# badge_bg/badge_fg: ランプバッジの背景色・文字色 (IIDX/BMS標準に準拠)
# row_bg/row_fg:     一覧行の背景色・文字色 (ダークテーマ用に暗め)
# 配色は sp12.iidx.app / ユーザー提供画像 に準拠:
#   NoPlay=暗灰 Failed=茶褐 AssistEasy=くすみローズ LightAssistEasy=ピンク
#   Easy=緑 Normal=橙 Hard=赤 ExHard=ピーチ FullCombo=黄 Perfect=水色
CLEAR_TYPES: dict[int, dict] = {
    0:  {"label": "NO PLAY",           "short": "NOPLAY",  "row_bg": "#1a1a1a", "row_fg": "#646464", "badge_bg": "#646464", "badge_fg": "#ffffff"},
    1:  {"label": "FAILED",            "short": "FAILED",  "row_bg": "#200c0c", "row_fg": "#B06464", "badge_bg": "#B06464", "badge_fg": "#ffffff"},
    2:  {"label": "ASSIST-EASY",       "short": "A-EASY",  "row_bg": "#0e0e22", "row_fg": "#B0B0FF", "badge_bg": "#B0B0FF", "badge_fg": "#000000"},
    3:  {"label": "LIGHT-ASSIST-EASY", "short": "LA-EASY", "row_bg": "#1c081c", "row_fg": "#FFB0FF", "badge_bg": "#FFB0FF", "badge_fg": "#000000"},
    4:  {"label": "EASY",              "short": "EASY",    "row_bg": "#0a1a0a", "row_fg": "#88FF88", "badge_bg": "#88FF88", "badge_fg": "#000000"},
    5:  {"label": "NORMAL",            "short": "NORMAL",  "row_bg": "#1a1400", "row_fg": "#FFB000", "badge_bg": "#FFB000", "badge_fg": "#000000"},
    6:  {"label": "HARD",              "short": "HARD",    "row_bg": "#220808", "row_fg": "#FF6666", "badge_bg": "#FF6666", "badge_fg": "#000000"},
    7:  {"label": "EX-HARD",           "short": "EXH",     "row_bg": "#1a1800", "row_fg": "#FFE088", "badge_bg": "#FFE088", "badge_fg": "#000000"},
    8:  {"label": "FULL COMBO",        "short": "FC",      "row_bg": "#001a1a", "row_fg": "#88FFFF", "badge_bg": "#88FFFF", "badge_fg": "#000000"},
    9:  {"label": "PERFECT",           "short": "PFC",     "row_bg": "#080820", "row_fg": "#C0C0FF", "badge_bg": "#C0C0FF", "badge_fg": "#000000"},
    10: {"label": "MAX",               "short": "MAX",     "row_bg": "#060618", "row_fg": "#D0D0FF", "badge_bg": "#D0D0FF", "badge_fg": "#000000"},
}

# score.db / scorelog.db の mode 値
SCORE_MODE_LABELS: dict[int, str] = {
    0: "7K",
    1: "5K",
    2: "14K",
    3: "10K",
    4: "9K",
    5: "24K",
    6: "48K",
}

# score.db / scoredatalog.db の option 値（ノート配置）
# beatoraja RandType: 0=NONRAN 1=RANDOM 2=RRAN 3=SRAN 4=SPIRAL
#                     5=HRAN 6=ALLSCR 7=SRANEX 8=MIRROR
OPTION_LABELS: dict[int, str] = {
    0: "---",
    1: "RANDOM",
    2: "R-RANDOM",
    3: "S-RANDOM",
    4: "SPIRAL",
    5: "H-RANDOM",
    6: "ALL-SCR",
    7: "S-RANDOM EX",
    8: "MIRROR",
}
