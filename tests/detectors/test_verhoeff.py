from hypothesis import given
from hypothesis import strategies as st

from pii_shield.detectors.verhoeff import verhoeff_check_digit, verhoeff_valid


def test_known_vectors():
    assert verhoeff_check_digit("236") == "3"
    assert verhoeff_valid("2363")
    assert not verhoeff_valid("2364")


prefix11 = st.builds(
    lambda first, rest: f"{first}{rest}",
    st.integers(2, 9),
    st.text("0123456789", min_size=10, max_size=10),
)


@given(prefix11)
def test_appended_check_digit_is_valid(prefix):
    assert verhoeff_valid(prefix + verhoeff_check_digit(prefix))


@given(prefix11, st.integers(0, 11), st.integers(1, 9))
def test_any_single_digit_change_is_detected(prefix, pos, delta):
    full = prefix + verhoeff_check_digit(prefix)
    changed = (int(full[pos]) + delta) % 10
    assert not verhoeff_valid(full[:pos] + str(changed) + full[pos + 1 :])
