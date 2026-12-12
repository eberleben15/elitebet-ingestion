"""HTTP clients: live Elitebet API and offline capture replay."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

import httpx

from elitebet.decoder import build_encrypted_request, decrypt_envelope
from elitebet.schemas import (
    GetEventCompEnvelope,
    GetEventMatchEnvelope,
    parse_get_event_comp,
    parse_get_event_match,
)

logger = logging.getLogger(__name__)

BETAPI_BASE = "https://betapi.elitebet.com.au"
WWW_BASE = "https://www.elitebet.com.au"
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)

class ElitebetError(Exception):
    """Base error for client failures."""


class ElitebetAuthError(ElitebetError):
    """Missing or rejected session cookie."""


class ElitebetBlockedError(ElitebetError):
    """Geo/WAF block (403) — AU VPN required."""


class ElitebetClient(Protocol):
    def get_upcoming_sport(self) -> dict[str, Any]: ...

    def get_round_matches(self, sportcode: str, sportgroup: str) -> dict[str, Any]: ...

    def get_round_matches_nba(self) -> dict[str, Any]: ...

    def get_event_match(self, event_id: str) -> GetEventMatchEnvelope: ...

    def get_event_comp(
        self, sub_event_id: str, *, parent_event_id: str
    ) -> GetEventCompEnvelope: ...


_DEFAULT_COOKIE_FILE = Path.home() / ".elitebet-cookie"


def _read_cookie_file(path: Path) -> str:
    """Read cookie string; ignore ``#`` comment lines (see ``cookie.example``)."""
    for line in reversed(path.read_text().splitlines()):
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            return stripped
    return ""


def resolve_cookie(
    *,
    cookie: str | None = None,
    cookie_file: str | Path | None = None,
    required: bool = False,
) -> str | None:
    """Load session cookie: flags → repo ``.cookie`` → ``~/.elitebet-cookie`` → env."""
    if cookie:
        return cookie.strip()
    if cookie_file:
        return _read_cookie_file(Path(cookie_file).expanduser())
    repo_cookie = Path.cwd() / ".cookie"
    if repo_cookie.is_file():
        value = _read_cookie_file(repo_cookie)
        if value:
            return value
    env_file = os.environ.get("ELITEBET_COOKIE_FILE")
    default_file = Path(env_file).expanduser() if env_file else _DEFAULT_COOKIE_FILE
    if default_file.is_file():
        value = _read_cookie_file(default_file)
        if value:
            return value
    if env := os.environ.get("ELITEBET_COOKIE"):
        return env.strip()
    if required:
        msg = (
            "Session cookie required: copy cookie.example to .cookie, use ~/.elitebet-cookie, "
            "set ELITEBET_COOKIE, or pass --cookie / --cookie-file"
        )
        raise ElitebetAuthError(msg)
    return None


def _sanitize_capture(data: Any) -> Any:
    """Strip cookie-like keys before writing JSON captures."""
    if isinstance(data, dict):
        return {
            k: _sanitize_capture(v)
            for k, v in data.items()
            if k.lower() not in {"cookie", "set-cookie", "authorization"}
        }
    if isinstance(data, list):
        return [_sanitize_capture(x) for x in data]
    return data


class LiveClient:
    """Live Elitebet API (AU VPN + browser cookie recommended)."""

    def __init__(
        self,
        *,
        cookie: str | None = None,
        cookie_file: str | Path | None = None,
        save_dir: str | Path | None = None,
        min_request_interval: float = 0.5,
    ) -> None:
        self._cookie = resolve_cookie(cookie=cookie, cookie_file=cookie_file)
        self._save_dir = Path(save_dir).expanduser() if save_dir else None
        self._min_interval = min_request_interval
        self._last_request = 0.0
        headers = {
            "user-agent": DEFAULT_USER_AGENT,
            "accept": "application/json",
            "referer": f"{WWW_BASE}/",
        }
        self._http = httpx.Client(timeout=30.0, headers=headers, follow_redirects=True)

    def close(self) -> None:
        self._http.close()

    def __enter__(self) -> LiveClient:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_request
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_request = time.monotonic()

    def _request_headers(self, *, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers = dict(extra or {})
        if self._cookie:
            headers["cookie"] = self._cookie
        return headers

    def _handle_http_status(self, response: httpx.Response, *, context: str) -> None:
        if response.status_code == 403:
            raise ElitebetBlockedError(
                f"{context}: HTTP 403 — use Australian VPN (e.g. Proton AU) and a fresh "
                "browser cookie from DevTools"
            )
        if response.status_code == 401:
            raise ElitebetAuthError(f"{context}: HTTP 401 — refresh ELITEBET_COOKIE")
        if response.status_code >= 400:
            snippet = response.text[:200].replace("\n", " ")
            raise ElitebetError(f"{context}: HTTP {response.status_code} — {snippet}")

    def _save_capture(self, label: str, data: Any) -> None:
        if not self._save_dir:
            return
        self._save_dir.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^a-zA-Z0-9._-]+", "-", label).strip("-")[:120]
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        path = self._save_dir / f"{ts}-{safe}.json"
        path.write_text(json.dumps(_sanitize_capture(data), indent=2))
        logger.info("saved capture %s", path)

    def _betapi_post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        self._throttle()
        url = f"{BETAPI_BASE}{path}"
        response = self._http.post(
            url,
            json=body,
            headers=self._request_headers(
                extra={
                    "content-type": "application/json",
                    "xapigto": "EB",
                    "device": "web",
                }
            ),
        )
        self._handle_http_status(response, context=path)
        data = response.json()
        self._save_capture(path.strip("/").replace("/", "_"), data)
        return data

    def _www_post_encrypted(
        self,
        path: str,
        plaintext: dict[str, Any],
        *,
        referer: str | None = None,
    ) -> dict[str, Any]:
        self._throttle()
        wire, iv_b64 = build_encrypted_request(plaintext)
        url = f"{WWW_BASE}{path}"
        response = self._http.post(
            url,
            json=wire,
            headers=self._request_headers(
                extra={
                    "content-type": "application/json",
                    "x-api-key": iv_b64,
                    "referer": referer or f"{WWW_BASE}/sports/Basketball/NBA/BASK",
                }
            ),
        )
        self._handle_http_status(response, context=path)
        raw = response.json()
        if isinstance(raw, dict) and {"resp", "iv", "tag"}.issubset(raw.keys()):
            data = decrypt_envelope(raw)
            self._save_capture(
                path.strip("/").replace("/", "_") + "-decrypted",
                data,
            )
            return data
        self._save_capture(path.strip("/").replace("/", "_"), raw)
        return raw

    def get_all_sports(self) -> dict[str, Any]:
        """List sports (betapi ``getAllSports``)."""
        return self._betapi_post("/sportutility/getAllSports", {"clientid": ""})

    def get_sport_az(self) -> dict[str, Any]:
        """Full sports A–Z list (betapi ``getSportAZ``)."""
        return self._betapi_post("/sportutility/getSportAZ", {})

    def get_sport_groups(self, body: dict[str, Any]) -> dict[str, Any]:
        """Competition groups for a sport (betapi ``/sports/getSportGroups``)."""
        return self._betapi_post("/sports/getSportGroups", body)

    def get_upcoming_sport(self) -> dict[str, Any]:
        body = {
            "sportname": "Basketball",
            "sportcode": "BASK",
            "reclimit": 20,
            "clientid": "",
            "menulist": True,
            "comp": True,
            "isTrending": True,
        }
        return self._betapi_post("/sportutility/getUpcomingSport", body)

    def get_round_matches(self, sportcode: str, sportgroup: str) -> dict[str, Any]:
        plaintext = {"sportcode": sportcode, "sportgroup": sportgroup, "clientid": ""}
        return self._www_post_encrypted("/api/sports/GetRoundMatches", plaintext)

    def get_round_matches_nba(self) -> dict[str, Any]:
        return self.get_round_matches("Basketball", "NBA")

    def get_event_match(self, event_id: str) -> GetEventMatchEnvelope:
        plaintext = {
            "eventid": str(event_id),
            "submarketgroup": True,
            "sgm": False,
            "clientid": "",
            "promo": 0,
        }
        raw = self._www_post_encrypted(
            "/api/sports/GetEventMatch",
            plaintext,
            referer=f"{WWW_BASE}/sports/Basketball/NBA/{event_id}/BASK",
        )
        return parse_get_event_match(raw)

    def get_event_comp(
        self,
        sub_event_id: str,
        *,
        parent_event_id: str,
    ) -> GetEventCompEnvelope:
        plaintext = {
            "eventid": int(sub_event_id),
            "clientid": "",
        }
        raw = self._www_post_encrypted(
            "/api/sports/GetEventComp",
            plaintext,
            referer=f"{WWW_BASE}/sports/Basketball/NBA/{parent_event_id}/BASK",
        )
        return parse_get_event_comp(raw)