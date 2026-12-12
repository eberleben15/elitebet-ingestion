# Elitebet ingestion

Grandstand take-home: live Elitebet NBA odds → normalized `Match` / `Odd` models.

**Walkthrough:** [docs/SUBMISSION.md](docs/SUBMISSION.md)

## Quickstart

```bash
cd ~/elitebet-ingestion
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"

# cookie: copy cookie.example → .cookie (or ~/.elitebet-cookie), paste real DevTools value (AU VPN)
python run.py events --league NBA
python run.py odds <event_id> --json
```

Requires **Australian VPN** + browser cookie (see `cookie.example`). No packaged console script — use `python run.py` only.

## Layout

| Path | Role |
|------|------|
| `run.py` | CLI |
| `src/elitebet/client.py` | HTTP + cookies |
| `src/elitebet/decoder.py` | AES envelopes |
| `src/elitebet/normalize.py` | API → Match/Odd |
| `src/elitebet/markets.py` | Market label map |
| `src/elitebet/schemas.py` | Pydantic API shapes |
| `src/elitebet/models.py` | Data classes |
| `docs/sample-league-matches.json` | Live NBA round list for the write-up |
| `docs/sample-output.json` | Full Match/Odd extract with player props |
| `tests/fixtures/` | Sanitized API JSON for unit tests |

## Tests

```bash
pytest -q
ruff check src tests run.py
```

Do not commit `.cookie` or real session strings.