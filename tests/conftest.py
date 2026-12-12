"""Fixture paths for unit tests."""

from __future__ import annotations

from pathlib import Path

import pytest

FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture(scope="session")
def examples() -> Path:
    if not FIXTURES.is_dir():
        msg = f"fixtures not found: {FIXTURES}"
        raise RuntimeError(msg)
    return FIXTURES