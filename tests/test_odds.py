import pytest

from elitebet.normalize import decimal_to_american


@pytest.mark.parametrize(
    ("decimal", "american"),
    [
        (2.0, 100),
        (2.5, 150),
        (1.5, -200),
        (1.81, -123),
        (1.95, -105),
    ],
)
def test_decimal_to_american(decimal: float, american: int) -> None:
    assert decimal_to_american(decimal) == american


def test_decimal_to_american_rejects_invalid() -> None:
    with pytest.raises(ValueError):
        decimal_to_american(1.0)