import pytest

from elitebet.catalog import (
    CompetitionGroup,
    SportCatalogEntry,
    _group_matches,
    slugify_group_label,
)
from elitebet.client import ElitebetError


def test_slugify_group_label() -> None:
    assert slugify_group_label("American NHL") == "American_NHL"
    assert slugify_group_label("NBL - Round 12") == "NBL_Round_12"


def test_group_matches_nba_slug() -> None:
    group = CompetitionGroup(sportlabel="NBA", slug="NBA")
    assert _group_matches("NBA", group)


def test_resolve_unknown_raises() -> None:
    class FakeClient:
        def get_all_sports(self):
            return {
                "sports": [
                    {
                        "sc": "NHL",
                        "sn": "Ice Hockey",
                        "appobj": {
                            "Root-Sports": {
                                "params": {"event": {"code": "NHL", "sportName": "Ice_Hockey"}}
                            }
                        },
                    }
                ]
            }

        def get_sport_az(self):
            return {"sportAZ": []}

        def get_sport_groups(self, body):
            return {
                "sportGroupSet": {
                    "sportgroup": [{"sportlabel": "American NHL"}],
                }
            }

    from elitebet.catalog import resolve_round_match_targets

    with pytest.raises(ElitebetError, match="unknown league"):
        resolve_round_match_targets(FakeClient(), "NOT_A_SPORT")


def test_resolve_nhl_sport_code_expands_groups() -> None:
    class FakeClient:
        def get_all_sports(self):
            return {
                "sports": [
                    {
                        "sc": "NHL",
                        "sn": "Ice Hockey",
                        "appobj": {
                            "Root-Sports": {
                                "params": {"event": {"code": "NHL", "sportName": "Ice_Hockey"}}
                            }
                        },
                    }
                ]
            }

        def get_sport_az(self):
            return {"sportAZ": []}

        def get_sport_groups(self, body):
            assert body["sportcode"] == "NHL"
            return {
                "sportGroupSet": {
                    "sportgroup": [
                        {"sportlabel": "American NHL"},
                        {"sportlabel": "Finnish SM Liiga"},
                    ],
                }
            }

    from elitebet.catalog import resolve_round_match_targets

    targets = resolve_round_match_targets(FakeClient(), "NHL")
    assert len(targets) == 2
    assert targets[0].sportcode == "Ice_Hockey"
    assert targets[0].sportgroup == "American_NHL"


def test_resolve_nba_group_single_target() -> None:
    class FakeClient:
        def get_all_sports(self):
            return {"sports": []}

        def get_sport_az(self):
            return {"sportAZ": [{"sportcode": "BASK", "sportdesc": "Basketball"}]}

        def get_sport_groups(self, body):
            return {
                "sportGroupSet": {
                    "sportgroup": [
                        {"sportlabel": "NBA"},
                        {"sportlabel": "NBL - Round 12"},
                    ],
                }
            }

    from elitebet.catalog import resolve_round_match_targets

    targets = resolve_round_match_targets(FakeClient(), "NBA")
    assert len(targets) == 1
    assert targets[0].sportcode == "Basketball"
    assert targets[0].sportgroup == "NBA"