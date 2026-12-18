"""
球隊代表色。每隊有主色與備用色；兩隊主色太接近時（例如兩隊都是深藍），自動換用備用色，
並以色弱模擬（綠色弱）一併檢查，確保兩隊在圖表上分得出來。
"""

from __future__ import annotations

# tricode: (主色, 備用色)，都以白字可讀為準（對比 4.5 以上），因此部分亮色略為加深
COLORS = {
    "ATL": ("#C8102E", "#4A4F55"), "BOS": ("#007A33", "#7A5C2E"), "BKN": ("#16181B", "#6B7178"),
    "CHA": ("#00788C", "#1D1160"), "CHI": ("#CE1141", "#16181B"), "CLE": ("#860038", "#8A6A1F"),
    "DAL": ("#0053BC", "#5B6770"), "DEN": ("#0E2240", "#8B2131"), "DET": ("#1D42BA", "#C8102E"),
    "GSW": ("#1D428A", "#8F6A00"), "HOU": ("#CE1141", "#16181B"), "IND": ("#002D62", "#8F6A00"),
    "LAC": ("#C8102E", "#1D428A"), "LAL": ("#552583", "#8F6A00"), "MEM": ("#46608F", "#12173F"),
    "MIA": ("#98002E", "#16181B"), "MIL": ("#00471B", "#7C6A43"), "MIN": ("#0C2340", "#236192"),
    "NOP": ("#0C2340", "#85714D"), "NYK": ("#0062A8", "#C24E0B"), "OKC": ("#0072B5", "#C43A1C"),
    "ORL": ("#0070B8", "#16181B"), "PHI": ("#0060AE", "#D0103A"), "PHX": ("#1D1160", "#C24E0B"),
    "POR": ("#C8102E", "#16181B"), "SAC": ("#5A2D81", "#5B6770"), "SAS": ("#2B3036", "#6B7178"),
    "TOR": ("#B7092B", "#753BBD"), "UTA": ("#4E2A84", "#16181B"), "WAS": ("#002B5C", "#D0103A"),
}
FALLBACK = ("#2B3036", "#6B7178")


def _linear(hex_: str) -> list[float]:
    rgb = [int(hex_[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]


def _oklab(rgb: list[float]) -> tuple[float, float, float]:
    r, g, b = (max(0.0, c) for c in rgb)
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)  # noqa: E741
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _deutan(rgb: list[float]) -> list[float]:
    r, g, b = rgb
    return [0.367322 * r + 0.860646 * g - 0.227968 * b,
            0.280085 * r + 0.672501 * g + 0.047413 * b,
            -0.011820 * r + 0.042940 * g + 0.968881 * b]


def separation(a: str, b: str) -> float:
    """兩色在一般視覺與綠色弱模擬下的較小分離度（OKLab ×100；色弱門檻較寬，故加權）"""
    la, lb = _linear(a), _linear(b)
    dist = lambda x, y: 100 * sum((i - j) ** 2 for i, j in zip(_oklab(x), _oklab(y))) ** 0.5  # noqa: E731
    return min(dist(la, lb), dist(_deutan(la), _deutan(lb)) * 15 / 8)


def pair(away: str, home: str) -> tuple[str, str]:
    """優先用兩隊主色；不夠分明才換備用色"""
    (a1, a2), (h1, h2) = COLORS.get(away, FALLBACK), COLORS.get(home, FALLBACK)
    options = [(a1, h1), (a2, h1), (a1, h2), (a2, h2)]
    return next((o for o in options if separation(*o) >= 15), max(options, key=lambda o: separation(*o)))


def contrast_on_white(hex_: str) -> float:
    r, g, b = _linear(hex_)
    return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05)
