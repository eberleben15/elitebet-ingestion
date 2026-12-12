"""Resolve sports and competition groups from Elitebet catalog APIs."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from elitebet.client import ElitebetClient, ElitebetError


@dataclass(frozen=True)
class SportCatalogEntry:
    """One sport from ``getAllSports`` and/or ``getSportAZ``."""

    sc: str
    sn: str
    round_sportcode: str
    groups_api_name: str


@dataclass(frozen=True)
class CompetitionGroup:
    sportlabel: str
    slug: str


@dataclass(frozen=True)
class RoundMatchesTarget:
    """Arguments for one ``GetRoundMatches`` call."""

    sportcode: str
    sportgroup: str
    sport_sc: str
    sport_name: str
    group_label: str


def slugify_group_label(label: str) -> str:
    """Map UI group label to ``sportgroup`` (e.g. ``American NHL`` → ``American_NHL``)."""
    return re.sub(r"[^A-Za-z0-9]+", "_", label.strip()).strip("_")


def _sport_name_from_row(row: dict[str, Any], sn: str) -> str:
    try:
        event = row["appobj"]["Root-Sports"]["params"]["event"]
        if name := event.get("sportName"):
            return str(name)
    except (KeyError, TypeError):
        pass
    return sn.replace(" ", "_")


def _catalog_rows(client: ElitebetClient) -> list[SportCatalogEntry]:
    all_payload = client.get_all_sports()
    rows = all_payload.get("sports") if isinstance(all_payload, dict) else all_payload
    if not isinstance(rows, list):
        rows = []
    by_sc: dict[str, SportCatalogEntry] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        sc = str(row.get("sc") or "").strip()
        sn = str(row.get("sn") or sc).strip()
        if not sc:
            continue
        api_name = _sport_name_from_row(row, sn)
        by_sc[sc.upper()] = SportCatalogEntry(
            sc=sc,
            sn=sn,
            round_sportcode=api_name,
            groups_api_name=api_name,
        )
    az_payload = client.get_sport_az()
    for row in az_payload.get("sportAZ") or []:
        if not isinstance(row, dict):
            continue
        sc = str(row.get("sportcode") or "").strip()
        sn = str(row.get("sportdesc") or sc).strip()
        if not sc or sc.upper() in by_sc:
            continue
        api_name = sn.replace(" ", "_")
        by_sc[sc.upper()] = SportCatalogEntry(
            sc=sc,
            sn=sn,
            round_sportcode=api_name,
            groups_api_name=api_name,
        )
    return list(by_sc.values())


def sport_groups(client: ElitebetClient, entry: SportCatalogEntry) -> list[CompetitionGroup]:
    body = {
        "sportcode": entry.sc,
        "sportname": entry.groups_api_name,
        "futures": False,
        "clientid": "",
        "allcomps": True,
        "menulist": False,
    }
    payload = client.get_sport_groups(body)
    group_set = payload.get("sportGroupSet") or {}
    groups = group_set.get("sportgroup") or []
    out: list[CompetitionGroup] = []
    for row in groups:
        if not isinstance(row, dict):
            continue
        label = str(row.get("sportlabel") or "").strip()
        if not label:
            continue
        out.append(CompetitionGroup(sportlabel=label, slug=slugify_group_label(label)))
    return out


def _find_sport(entries: list[SportCatalogEntry], key: str) -> SportCatalogEntry | None:
    upper = key.upper()
    lower = key.lower()
    for entry in entries:
        if entry.sc.upper() == upper:
            return entry
    for entry in entries:
        if entry.sn.lower() == lower:
            return entry
    return None


def _group_matches(key: str, group: CompetitionGroup) -> bool:
    k = key.strip()
    if not k:
        return False
    if group.slug.lower() == k.lower().replace(" ", "_"):
        return True
    if group.sportlabel.lower() == k.lower():
        return True
    if slugify_group_label(k).lower() == group.slug.lower():
        return True
    return False


def resolve_round_match_targets(client: ElitebetClient, league: str) -> list[RoundMatchesTarget]:
    """Map ``--league`` to one or more ``GetRoundMatches`` (sportcode, sportgroup) pairs."""
    key = (league or "").strip()
    if not key:
        msg = "missing --league (sport code, sport name, or competition group)"
        raise ElitebetError(msg)

    entries = _catalog_rows(client)
    if not entries:
        msg = "sport catalog empty — check VPN/cookie"
        raise ElitebetError(msg)

    sport = _find_sport(entries, key)
    if sport:
        groups = sport_groups(client, sport)
        if not groups:
            msg = f"no competition groups for sport {sport.sc} ({sport.sn})"
            raise ElitebetError(msg)
        return [
            RoundMatchesTarget(
                sportcode=sport.round_sportcode,
                sportgroup=g.slug,
                sport_sc=sport.sc,
                sport_name=sport.sn,
                group_label=g.sportlabel,
            )
            for g in groups
        ]

    matched: list[tuple[SportCatalogEntry, CompetitionGroup]] = []
    for entry in entries:
        for group in sport_groups(client, entry):
            if _group_matches(key, group):
                matched.append((entry, group))

    if not matched:
        known = ", ".join(sorted({e.sc for e in entries}))
        msg = (
            f"unknown league {key!r} — not a sport code/name in catalog "
            f"and not a competition group. Known sport codes: {known}. "
            "For Rugby Union use code RGUN or quote the full sport name."
        )
        raise ElitebetError(msg)

    if len(matched) > 1:
        labels = ", ".join(f"{e.sc}/{g.sportlabel}" for e, g in matched)
        msg = f"league {key!r} matches multiple groups: {labels} — be more specific"
        raise ElitebetError(msg)

    entry, group = matched[0]
    return [
        RoundMatchesTarget(
            sportcode=entry.round_sportcode,
            sportgroup=group.slug,
            sport_sc=entry.sc,
            sport_name=entry.sn,
            group_label=group.sportlabel,
        )
    ]