import pytest

from tests.helpers import make_aadhaar


@pytest.fixture
def aadhaar() -> str:
    return make_aadhaar("29876543210")  # synthetic
