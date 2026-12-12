import json

import pytest
from pydantic import ValidationError

from elitebet.schemas import SportEvent, parse_get_event_comp, parse_get_event_match


def test_parse_get_event_match_valid(examples) -> None:
    payload = json.loads((examples / "GetEventMatch-sportevent.json").read_text())
    envelope = parse_get_event_match(payload)
    assert envelope.error is False
    assert envelope.data is not None
    assert envelope.data.sportevent is not None
    assert envelope.data.sportevent.eventid == 4331972
    assert envelope.data.sportevent.productmenu["h2h"].status is True


def test_parse_get_event_comp_valid(examples) -> None:
    payload = json.loads((examples / "GetEventComp-player-20plus.json").read_text())
    envelope = parse_get_event_comp(payload)
    market = envelope.data.sportmarket if envelope.data else None
    assert market is not None
    assert len(market.competitors) == 2
    assert market.competitors[0].fixedwin == 1.42


def test_sportevent_missing_required_fields() -> None:
    with pytest.raises(ValidationError, match="eventid"):
        SportEvent.model_validate({"teama": {"teamname": "A"}, "teamb": {"teamname": "B"}})