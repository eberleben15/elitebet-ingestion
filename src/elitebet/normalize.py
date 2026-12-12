"""Map Elitebet API payloads to Grandstand ``Match`` / ``Odd`` models."""

from __future__ import annotations

import logging
import re
import time
from datetime import datetime
from typing import Any

from elitebet.client import ElitebetClient
from elitebet.markets import BTYPE_TO_MARKET, market_from_submarket_desc, submarket_market_slug
from elitebet.models import Match, Odd
from pydantic import ValidationError

from elitebet.schemas import (
    GetEventCompEnvelope,
    GetEventMatchEnvelope,
    SportEvent,
    SportMarket,
    SubmarketRef,
    envelope_error,
    errobj_message,
    parse_get_event_match,
)

logger = logging.getLogger(__name__)

_ELITEBET_TIME_FMT = "%Y-%m-%d %H:%M:%S"
_TOTAL_SENTINEL_ABS = 9000.0
_SUBMARKET_PAUSE_S = 0.35


def decimal_to_american(decimal: float) -> int:
    """Convert decimal odds to American integer odds."""
    if decimal <= 1.0:
        msg = f"invalid decimal odds: {decimal}"
        raise ValueError(msg)
    if decimal >= 2.0:
        return int(round((decimal - 1.0) * 100))
    return int(round(-100.0 / (decimal - 1.0)))


def parse_start_time(value: str) -> datetime:
    """Parse Elitebet ``outcometime`` strings."""
    return datetime.strptime(value.strip(), _ELITEBET_TIME_FMT)


def _odd_id(event_id: str, market: str, bet_name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", bet_name.lower()).strip("-")
    return f"{event_id}:{market}:{slug}"


def _is_total_sentinel(value: Any) -> bool:
    try:
        return abs(float(value)) >= _TOTAL_SENTINEL_ABS
    except (TypeError, ValueError):
        return False


def resolve_total_line(mod1: Any, mod2: Any, *, event_total: Any = None) -> float | None:
    """Map productmenu mod fields to the displayed total (9999 / -9999 are placeholders)."""
    for candidate in (mod2, mod1):
        if candidate is None or _is_total_sentinel(candidate):
            continue
        return abs(float(candidate))
    if event_total is not None and not _is_total_sentinel(event_total):
        return float(event_total)
    return None


def iter_submarket_events(event: SportEvent) -> list[tuple[str, str]]:
    """Non-SGP submarket ``(eventid, desc)`` pairs from ``sportevent``."""
    refs: list[tuple[str, str]] = []

    def add_sub(sub: SubmarketRef) -> None:
        if sub.sgm:
            return
        refs.append((str(sub.eventid), sub.desc))

    for group in event.submarketgroup:
        if group.sgm:
            continue
        for sub in group.submarkets:
            add_sub(sub)
    for sub in event.submarkets:
        add_sub(sub)
    return refs


def odds_from_productmenu(
    event_id: str,
    event: SportEvent,
    *,
    away_team: str,
    home_team: str,
) -> list[Odd]:
    """Extract main-line odds from ``productmenu`` (H2H / line / total)."""
    event_total = event.totalover
    results: list[Odd] = []
    for _key, section in event.productmenu.items():
        if _key.startswith("_") or not section.status:
            continue
        for side, product in section.betproducts.items():
            if product.price is None or not product.btype:
                continue
            market = BTYPE_TO_MARKET.get(product.btype, "unknown")
            if market == "total" and resolve_total_line(
                product.mod1,
                product.mod2,
                event_total=event_total,
            ) is None:
                continue
            team = away_team if side == "teama" else home_team
            bet_name = _format_bet_name(
                market,
                team,
                product.btype,
                product.mod1,
                product.mod2,
                event_total=event_total,
            )
            results.append(
                Odd(
                    id=_odd_id(event_id, market, bet_name),
                    market=market,
                    bet_name=bet_name,
                    american_odds=decimal_to_american(float(product.price)),
                )
            )
    return results


def _format_bet_name(
    market: str,
    team: str,
    btype: str,
    mod1: Any,
    mod2: Any,
    *,
    event_total: Any = None,
) -> str:
    if market == "moneyline":
        return team
    if market == "spread" and mod1 is not None:
        sign = "+" if float(mod1) > 0 else ""
        return f"{team} {sign}{mod1}"
    if market == "total":
        line = resolve_total_line(mod1, mod2, event_total=event_total)
        if line is not None:
            direction = "Over" if "Over" in btype else "Under"
            return f"{direction} {line}"
    return team


def match_from_sportevent(event: SportEvent, *, league: str | None = None) -> Match:
    """Build a ``Match`` from a validated ``SportEvent``."""
    event_id = str(event.eventid)
    away = event.teama.teamname
    home = event.teamb.teamname
    league_name = league or event.eventdesc or "NBA"
    odds = odds_from_productmenu(
        event_id,
        event,
        away_team=away,
        home_team=home,
    )
    return Match(
        id=event_id,
        home_team=home,
        away_team=away,
        start_time=parse_start_time(event.outcometime),
        sport=event.sport,
        league=league_name,
        odds=odds,
    )


def match_from_event_blob(
    blob: dict[str, Any],
    *,
    league: str | None = None,
) -> Match | None:
    """Build a ``Match`` from an upcoming card, roundMatch row, or raw sportevent dict."""
    if not blob:
        return None
    try:
        event = SportEvent.model_validate(blob)
    except Exception:
        return None
    return match_from_sportevent(event, league=league)


def merge_match_odds(base: Match, extra_odds: list[Odd]) -> Match:
    """Append odds, de-duplicating by ``Odd.id``."""
    seen = {o.id for o in base.odds}
    merged = list(base.odds)
    for odd in extra_odds:
        if odd.id not in seen:
            merged.append(odd)
            seen.add(odd.id)
    base.odds = merged
    return base


def odds_from_sportmarket(
    market: SportMarket,
    parent_event_id: str,
    *,
    market_type: str | None = None,
) -> list[Odd]:
    """Extract player/specialty selections from ``sportmarket``."""
    market_desc = market.market_label
    resolved_type = market_type or submarket_market_slug(market_desc)
    results: list[Odd] = []
    for comp in market.competitors:
        results.append(
            Odd(
                id=_odd_id(parent_event_id, resolved_type, comp.compname),
                market=resolved_type,
                bet_name=comp.compname,
                american_odds=decimal_to_american(comp.fixedwin),
            )
        )
    for sel in market.selections or market.runners:
        if not isinstance(sel, dict):
            continue
        price = sel.get("price") or sel.get("win") or sel.get("fixedwin")
        name = sel.get("desc") or sel.get("name") or sel.get("runnerdesc")
        if price is None or not name:
            continue
        bet_name = str(name)
        results.append(
            Odd(
                id=_odd_id(parent_event_id, resolved_type, bet_name),
                market=resolved_type,
                bet_name=bet_name,
                american_odds=decimal_to_american(float(price)),
            )
        )
    return results


def submarket_types_from_event(event: SportEvent) -> list[str]:
    """List non-SGP submarket type labels available on an event."""
    labels: list[str] = []
    for sub_id, desc in iter_submarket_events(event):
        _ = sub_id
        labels.append(submarket_market_slug(desc))
    return sorted(set(labels))


def submarket_types_from_blob(blob: dict[str, Any]) -> list[str]:
    """Compat wrapper for fixtures stored as raw JSON."""
    try:
        return submarket_types_from_event(SportEvent.model_validate(blob))
    except Exception:
        return []


def normalize_upcoming(payload: dict[str, Any], *, league_filter: str = "NBA") -> list[Match]:
    """Normalize ``getUpcomingSport`` response."""
    upcoming = payload.get("upcoming") or []
    matches: list[Match] = []
    for row in upcoming:
        if league_filter and row.get("eventdesc") != league_filter:
            continue
        m = match_from_event_blob(row)
        if m:
            matches.append(m)
    return matches


def normalize_round_matches(payload: dict[str, Any]) -> list[Match]:
    """Normalize decrypted ``GetRoundMatches`` payload."""
    data = payload.get("data") or {}
    rows = data.get("roundMatch") or []
    matches: list[Match] = []
    for row in rows:
        if not isinstance(row, dict):
            logger.warning("dropped roundMatch row: not a dict")
            continue
        try:
            event = SportEvent.model_validate(row)
        except ValidationError as exc:
            eid = row.get("eventid", "?")
            logger.warning("dropped roundMatch event %s: %s", eid, exc.errors()[0].get("msg"))
            continue
        matches.append(match_from_sportevent(event))
    return matches


def api_error(payload: dict[str, Any]) -> str | None:
    """Return error description when ``ERROBJ.ERRORCODE`` is non-zero."""
    try:
        envelope = parse_get_event_match(payload)
    except Exception:
        errobj = (payload.get("data") or {}).get("ERROBJ") or payload.get("ERROBJ")
        if errobj and int(errobj.get("ERRORCODE", 0)) != 0:
            return errobj.get("ERRORDESC") or f"error {errobj.get('ERRORCODE')}"
        return None
    return envelope_error(envelope)


def collect_match_odds(
    client: ElitebetClient,
    event_id: str,
) -> tuple[Match | None, dict[str, Any]]:
    """Live path: main lines + non-SGP submarkets for one event."""
    meta: dict[str, Any] = {
        "event_id": event_id,
        "submarket_fetches": 0,
        "submarket_errors": [],
        "market_types": [],
    }
    detail: GetEventMatchEnvelope = client.get_event_match(event_id)
    sportevent = detail.data.sportevent if detail.data else None
    if sportevent is None:
        meta["error"] = envelope_error(detail) or "no sportevent in response"
        return None, meta

    match = match_from_sportevent(sportevent)
    sub_refs = iter_submarket_events(sportevent)
    meta["submarket_ids"] = [sid for sid, _ in sub_refs]
    meta["submarket_type_labels"] = submarket_types_from_event(sportevent)
    meta["submarket_slot_count"] = len(sub_refs)

    for sub_id, desc in sub_refs:
        time.sleep(_SUBMARKET_PAUSE_S)
        comp: GetEventCompEnvelope = client.get_event_comp(sub_id, parent_event_id=event_id)
        meta["submarket_fetches"] += 1
        sub_err = envelope_error(comp)
        if sub_err:
            meta["submarket_errors"].append(
                {"sub_event_id": sub_id, "desc": desc, "error": sub_err}
            )
            logger.info("submarket %s (%s): %s", sub_id, desc, sub_err)
            continue
        sportmarket = comp.data.sportmarket if comp.data else None
        if sportmarket is None:
            errobj = comp.data.ERROBJ if comp.data else None
            meta["submarket_errors"].append(
                {
                    "sub_event_id": sub_id,
                    "desc": desc,
                    "error": errobj_message(errobj) or "empty sportmarket",
                }
            )
            continue
        extra = odds_from_sportmarket(
            sportmarket,
            event_id,
            market_type=submarket_market_slug(desc),
        )
        if extra:
            merge_match_odds(match, extra)

    meta["market_types"] = sorted({o.market for o in match.odds})
    return match, meta