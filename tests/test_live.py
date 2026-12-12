"""Live API smoke tests (skipped without cookie)."""

from __future__ import annotations

import pytest

from elitebet.client import LiveClient, resolve_cookie
from elitebet.normalize import collect_match_odds, normalize_round_matches

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def live_client() -> LiveClient:
    if not resolve_cookie():
        pytest.skip("no .cookie / ~/.elitebet-cookie / ELITEBET_COOKIE")
    client = LiveClient()
    yield client
    client.close()


def test_live_nba_round(live_client: LiveClient) -> None:
    payload = live_client.get_round_matches("Basketball", "NBA")
    matches = normalize_round_matches(payload)
    assert len(matches) >= 1


def test_live_event_odds(live_client: LiveClient) -> None:
    payload = live_client.get_round_matches("Basketball", "NBA")
    matches = normalize_round_matches(payload)
    if not matches:
        pytest.skip("no NBA round matches")
    event_id = matches[0].id
    match, meta = collect_match_odds(live_client, event_id)
    assert match is not None, meta
    assert match.odds
    assert "9999" not in " ".join(o.bet_name for o in match.odds)
    assert meta.get("submarket_slot_count", 0) >= 10
    markets = {o.market for o in match.odds}
    assert len(markets) >= 10