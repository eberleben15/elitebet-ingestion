import json

from elitebet.normalize import (
    api_error,
    match_from_event_blob,
    normalize_upcoming,
    odds_from_sportmarket,
    resolve_total_line,
    submarket_types_from_blob,
)
from elitebet.schemas import parse_get_event_comp


def test_upcoming_nba_snippet(examples):
    payload = json.loads((examples / "getUpcomingSport-snippet.json").read_text())
    matches = normalize_upcoming(payload, league_filter="NBA")
    assert len(matches) == 2
    assert all(m.league == "NBA" for m in matches)
    assert all(m.odds for m in matches)


def test_sportevent_submarket_types(examples):
    payload = json.loads((examples / "GetEventMatch-sportevent.json").read_text())
    sportevent = payload["data"]["sportevent"]
    types = submarket_types_from_blob(sportevent)
    assert "player_to_score_20_points" in types
    main = match_from_event_blob(sportevent)
    assert main is not None
    markets = {o.market for o in main.odds}
    assert markets == {"moneyline", "spread", "total"}
    totals = [o.bet_name for o in main.odds if o.market == "total"]
    assert "Over 9999" not in totals
    assert any(o.startswith("Over 211") for o in totals)


def test_total_sentinel_resolution() -> None:
    assert resolve_total_line(211.5, 9999) == 211.5
    assert resolve_total_line(-9999, 211.5) == 211.5
    assert resolve_total_line(9999, -9999, event_total=220.0) == 220.0


def test_closed_event_api_error() -> None:
    payload = {"data": {"ERROBJ": {"ERRORCODE": 600, "ERRORDESC": "Event is closed"}}}
    assert api_error(payload) == "Event is closed"


def test_odds_from_get_event_comp_fixture(examples) -> None:
    payload = json.loads((examples / "GetEventComp-player-20plus.json").read_text())
    envelope = parse_get_event_comp(payload)
    assert envelope.data and envelope.data.sportmarket
    odds = odds_from_sportmarket(
        envelope.data.sportmarket,
        "4333005",
        market_type="player_to_score_20_points",
    )
    assert len(odds) == 2
    assert odds[0].market == "player_to_score_20_points"
    assert odds[0].american_odds != 0