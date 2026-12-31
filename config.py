"""BMS Lamp Tracker - 定数定義"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Lamp:
    label: str
    short: str
    dark: str   # ダークテーマでの色
    light: str  # ライトテーマでの色（白背景でも見えるよう濃くしている）


# キーは beatoraja の clear 値（大きいほど良いランプ）
LAMPS: dict[int, Lamp] = {
    0:  Lamp("NO PLAY",           "NOPLAY",  "#4a4a4a", "#c4c4c4"),
    1:  Lamp("FAILED",            "FAILED",  "#B06464", "#9a4f4f"),
    2:  Lamp("ASSIST EASY",       "A-EASY",  "#B0B0FF", "#8a8af0"),
    3:  Lamp("LIGHT ASSIST EASY", "LA-EASY", "#FFB0FF", "#e884e8"),
    4:  Lamp("EASY",              "EASY",    "#88FF88", "#4cc84c"),
    5:  Lamp("NORMAL",            "NORMAL",  "#FFB000", "#f0a000"),
    6:  Lamp("HARD",              "HARD",    "#FF6666", "#ee4a4a"),
    7:  Lamp("EX HARD",           "EXH",     "#FFE088", "#efc844"),
    8:  Lamp("FULL COMBO",        "FC",      "#88FFFF", "#3cc8d2"),
    9:  Lamp("PERFECT",           "PFC",     "#C0C0FF", "#7f9cf5"),
    10: Lamp("MAX",               "MAX",     "#FFFFFF", "#3a3a3a"),
}


def lamp_of(clear: int) -> Lamp:
    return LAMPS.get(clear) or Lamp(f"clear={clear}", str(clear), "#4a4a4a", "#c4c4c4")


# beatoraja songdata.db の mode 値（score.db の mode は LN モードなので別物）
KEY_MODES: dict[int, str] = {5: "5K", 7: "7K", 9: "9K", 10: "10K", 14: "14K", 25: "24K", 50: "48K"}

# score.db の mode 値 = LN モード（0 は通常の LN なので表示しない）
LN_MODES: dict[int, str] = {0: "", 1: "CN", 2: "HCN"}

# score.db / scoredatalog.db の option 値（1 の位が 1P 側、10 の位が 2P 側の配置）
ARRANGES: dict[int, str] = {
    0: "NORMAL",
    1: "MIRROR",
    2: "RANDOM",
    3: "R-RANDOM",
    4: "S-RANDOM",
    5: "SPIRAL",
    6: "H-RANDOM",
    7: "ALL-SCR",
    8: "RANDOM-EX",
    9: "S-RANDOM-EX",
}


@dataclass(frozen=True, slots=True)
class SourceSpec:
    """画面上部で切り替えるデータ元。rule_modes が空なら beatoraja 本体。"""

    id: str
    label: str
    rule_modes: tuple[str, ...] = ()

    @property
    def is_bmz(self) -> bool:
        return bool(self.rule_modes)


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec("beatoraja", "beatoraja本体"),
    SourceSpec("bmz-beatoraja", "beatoraja", ("Beatoraja",)),
    SourceSpec("bmz-lr2oraja", "LR2oraja", ("Lr2Oraja",)),
    # BMZ のバージョンによって LR2 ルールの保存名が異なる
    SourceSpec("bmz-lr2", "LR2", ("Lr2", "OpenLr2")),
    SourceSpec("bmz-dx", "DX", ("Dx",)),
)


def source_spec(source_id: str) -> SourceSpec:
    return next((s for s in SOURCES if s.id == source_id), SOURCES[0])
