import pytest

from seismic_risk.config import validate_region


def test_valid_casablanca_bounds():
    validate_region(-8.3, 32.4, -6.8, 34.3)


@pytest.mark.parametrize("bounds", [
    (1, 2, 1, 3),
    (-181, -10, 180, 10),
    (-8, 34, -7, 33),
])
def test_rejects_invalid_bounds(bounds):
    with pytest.raises(ValueError):
        validate_region(*bounds)
