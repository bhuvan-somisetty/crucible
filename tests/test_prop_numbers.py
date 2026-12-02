"""Answers and emails are graded by the numbers in them, so parsing must never misread an amount."""

from hypothesis import given
from hypothesis import strategies as st

from crucible.checks import has_number, numbers_in

amounts = st.decimals(min_value=0, max_value=10_000_000, places=2, allow_nan=False, allow_infinity=False)


@given(amounts, st.sampled_from(["{:,.2f}", "{:.2f}", "${:,.2f}", "Rs. {:,.2f}", "{:,.2f} USD"]))
def test_formatted_amounts_are_read_back(value, fmt):
    text = "We refunded " + fmt.format(value) + " for the order."
    assert has_number(text, float(value))


@given(st.integers(min_value=1, max_value=99_999))
def test_whole_numbers_are_not_found_inside_longer_ones(n):
    # order 10012 must not count as the number 12
    assert not has_number(f"order {n}5", n)


@given(st.lists(st.integers(min_value=0, max_value=10**6), max_size=6))
def test_every_number_in_a_sentence_is_found(values):
    text = ", ".join(f"item {v}" for v in values)
    assert numbers_in(text) == [float(v) for v in values]


@given(st.text())
def test_parsing_never_crashes(text):
    numbers_in(text)
