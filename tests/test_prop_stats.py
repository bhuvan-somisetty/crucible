"""The statistics behind every published number must obey their basic laws for any input."""

from hypothesis import given
from hypothesis import strategies as st

from crucible.stats import pass_hat_k, wilson


@st.composite
def counts(draw):
    n = draw(st.integers(min_value=1, max_value=500))
    return draw(st.integers(min_value=0, max_value=n)), n


@given(counts())
def test_wilson_interval_contains_the_rate_and_stays_in_bounds(kn):
    k, n = kn
    lo, hi = wilson(k, n)
    assert 0.0 <= lo <= k / n <= hi <= 1.0


@given(counts(), st.integers(min_value=1, max_value=50))
def test_more_data_never_widens_the_interval_at_the_same_rate(kn, factor):
    k, n = kn
    lo1, hi1 = wilson(k, n)
    lo2, hi2 = wilson(k * factor, n * factor)
    assert hi2 - lo2 <= hi1 - lo1 + 1e-12


@given(st.lists(st.lists(st.booleans(), min_size=4, max_size=4), min_size=1, max_size=20))
def test_pass_hat_k_never_rises_with_k(trials):
    values = [pass_hat_k(trials, k) for k in range(1, 5)]
    assert all(0.0 <= v <= 1.0 for v in values)
    assert all(a >= b - 1e-12 for a, b in zip(values, values[1:], strict=False))


@given(st.lists(st.lists(st.booleans(), min_size=3, max_size=3), min_size=1, max_size=20))
def test_pass_hat_1_is_the_plain_pass_rate(trials):
    rate = sum(sum(t) for t in trials) / sum(len(t) for t in trials)
    assert abs(pass_hat_k(trials, 1) - rate) < 1e-9
