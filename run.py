#!/usr/bin/env python3
"""Live Elitebet odds CLI — run from repo root (AU VPN + cookie)."""

from __future__ import annotations

import argparse
import json
import logging
import sys

from elitebet.catalog import resolve_round_match_targets
from elitebet.client import (
    ElitebetBlockedError,
    ElitebetError,
    LiveClient,
    resolve_cookie,
)
from elitebet.models import match_to_dict
from elitebet.normalize import collect_match_odds, normalize_round_matches

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _client_from_args(args: argparse.Namespace) -> LiveClient:
    return LiveClient(
        cookie=getattr(args, "cookie", None),
        cookie_file=getattr(args, "cookie_file", None),
        save_dir=getattr(args, "save_dir", None),
    )


def cmd_sports(args: argparse.Namespace) -> int:
    try:
        with _client_from_args(args) as client:
            payload = client.get_all_sports()
    except ElitebetError as exc:
        logger.error("%s", exc)
        return 1
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0
    rows = payload if isinstance(payload, list) else payload.get("sports") or []
    if not rows:
        print(json.dumps(payload, indent=2))
        return 0
    for row in rows:
        if isinstance(row, dict):
            code = row.get("sc") or row.get("sportcode") or "?"
            name = row.get("sn") or row.get("sport") or row.get("sportname") or code
            print(f"{code}\t{name}")
        else:
            print(row)
    return 0


def cmd_events(args: argparse.Namespace) -> int:
    try:
        with _client_from_args(args) as client:
            targets = resolve_round_match_targets(client, args.league)
            matches = []
            raw_total = 0
            for target in targets:
                payload = client.get_round_matches(target.sportcode, target.sportgroup)
                rows = (payload.get("data") or {}).get("roundMatch") or []
                raw_total += len(rows)
                group_matches = normalize_round_matches(payload)
                matches.extend(group_matches)
                if args.verbose and len(targets) > 1:
                    logger.info(
                        "%s (%s/%s): %s rows",
                        target.group_label,
                        target.sportcode,
                        target.sportgroup,
                        len(group_matches),
                    )
    except ElitebetBlockedError as exc:
        logger.error("%s", exc)
        return 1
    except ElitebetError as exc:
        logger.error("%s", exc)
        return 1
    if raw_total and not matches:
        logger.error(
            "API returned %s roundMatch rows but none normalized — see warnings above",
            raw_total,
        )
        return 1
    matches.sort(key=lambda m: m.start_time)
    if args.json:
        print(json.dumps([match_to_dict(m) for m in matches], indent=2))
        return 0
    for m in matches:
        print(f"{m.id}\t{m.start_time.isoformat()}\t{m.away_team} @ {m.home_team}")
    print(f"({len(matches)} round matches)")
    return 0


def _print_match_table(match) -> None:
    print(f"{match.away_team} @ {match.home_team} ({match.id}) — {match.start_time.isoformat()}")
    for odd in match.odds:
        sign = "+" if odd.american_odds > 0 else ""
        print(f"  [{odd.market}] {odd.bet_name}: {sign}{odd.american_odds}")


def cmd_odds(args: argparse.Namespace) -> int:
    try:
        with _client_from_args(args) as client:
            match, meta = collect_match_odds(client, str(args.event_id))
    except ElitebetBlockedError as exc:
        logger.error("%s", exc)
        return 1
    except ElitebetError as exc:
        logger.error("%s", exc)
        return 1
    if not match:
        logger.error("no odds: %s", meta.get("error", meta))
        return 1
    if args.json:
        out = match_to_dict(match)
        out["_meta"] = meta
        print(json.dumps(out, indent=2))
        return 0
    _print_match_table(match)
    print(
        f"markets: {len(meta.get('market_types', []))} types, "
        f"{len(match.odds)} lines, "
        f"{meta.get('submarket_fetches', 0)} submarket calls"
    )
    return 0


def _add_live_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--cookie-file",
        default=None,
        help="Cookie file (default: .cookie, ~/.elitebet-cookie, then ELITEBET_COOKIE)",
    )
    parser.add_argument("--cookie", default=None, help="Cookie header value")
    parser.add_argument("--save-dir", default=None, help="Optional sanitized JSON capture dir")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python run.py",
        description="Elitebet live odds — see docs/SUBMISSION.md",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, handler, help_text in (
        ("sports", cmd_sports, "List sports"),
        ("events", cmd_events, "Round matches for a sport code, name, or comp group"),
        ("odds", cmd_odds, "Event odds (main + player submarkets)"),
    ):
        p = sub.add_parser(name, help=help_text)
        _add_live_flags(p)
        if name == "events":
            p.add_argument(
                "--league",
                required=True,
                help="Sport code (NHL, RGUN), sport name, or group (NBA, American NHL)",
            )
        if name == "odds":
            p.add_argument("event_id", help="Main fixture event id")
        p.add_argument("--json", action="store_true")
        p.set_defaults(func=handler)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    if not resolve_cookie(
        cookie=getattr(args, "cookie", None),
        cookie_file=getattr(args, "cookie_file", None),
    ):
        logger.warning(
            "No cookie (.cookie, ~/.elitebet-cookie, ELITEBET_COOKIE) — "
            "AU VPN session likely required"
        )
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())