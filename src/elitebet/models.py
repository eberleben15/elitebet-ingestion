"""Grandstand assignment data models."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class Odd:
    """A single betting line in American odds format."""

    id: str
    market: str
    bet_name: str
    american_odds: int

    def __post_init__(self) -> None:
        if not self.id.strip():
            msg = "odd id must be non-empty"
            raise ValueError(msg)
        if self.american_odds == 0:
            msg = "american_odds must be non-zero"
            raise ValueError(msg)


@dataclass
class Match:
    """A sporting fixture with normalized odds."""

    id: str
    home_team: str
    away_team: str
    start_time: datetime
    sport: str
    league: str
    odds: list[Odd] = field(default_factory=list)


def odd_to_dict(odd: Odd) -> dict[str, Any]:
    return asdict(odd)


def match_to_dict(match: Match) -> dict[str, Any]:
    data = asdict(match)
    data["start_time"] = match.start_time.isoformat()
    return data


def match_from_dict(data: dict[str, Any]) -> Match:
    start = data["start_time"]
    if isinstance(start, str):
        start = datetime.fromisoformat(start)
    odds = [Odd(**o) for o in data.get("odds", [])]
    return Match(
        id=str(data["id"]),
        home_team=data["home_team"],
        away_team=data["away_team"],
        start_time=start,
        sport=data["sport"],
        league=data["league"],
        odds=odds,
    )