"""Map Elitebet native labels and ``btype`` values to normalized market names."""

from __future__ import annotations

import re

# btype -> normalized market slug
BTYPE_TO_MARKET: dict[str, str] = {
    "AWin": "moneyline",
    "BWin": "moneyline",
    "ALine": "spread",
    "BLine": "spread",
    "TotalOver": "total",
    "TotalUnder": "total",
    "AMgn1": "winning_margin",
    "BMgn1": "winning_margin",
    "AMgn2": "winning_margin",
    "BMgn2": "winning_margin",
}

PRODUCTMENU_KEY_TO_MARKET: dict[str, str] = {
    "h2h": "moneyline",
    "line": "spread",
    "total": "total",
    "margin1": "winning_margin",
    "margin2": "winning_margin",
}


def market_from_submarket_desc(desc: str) -> str:
    """Infer normalized market type from Elitebet submarket description."""
    lowered = desc.lower()
    if "score" in lowered and "point" in lowered:
        return "player_points"
    if "rebound" in lowered:
        return "player_rebounds"
    if "assist" in lowered:
        return "player_assists"
    if "three" in lowered:
        return "player_threes"
    if "first half" in lowered:
        return "first_half_winner"
    if "first quarter" in lowered:
        return "first_quarter_winner"
    if "ht-ft" in lowered or "double" in lowered:
        return "ht_ft_double"
    if "margin" in lowered:
        return "winning_margin"
    return "special"


def submarket_market_slug(desc: str) -> str:
    """Stable ``Odd.market`` value for one API submarket slot (one desc, one slug)."""
    category = market_from_submarket_desc(desc)
    if category in {
        "first_half_winner",
        "first_quarter_winner",
        "ht_ft_double",
        "winning_margin",
    }:
        return category
    slug = re.sub(r"[^a-z0-9]+", "_", desc.lower().strip()).strip("_")
    return slug or category