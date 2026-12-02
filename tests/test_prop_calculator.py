"""The calculator is a tool the agent trusts with money; it must be right and never crash."""


from hypothesis import given
from hypothesis import strategies as st

from crucible.tools import ToolBox
from crucible.world import World

OPS = ("+", "-", "*")
box = ToolBox(World.build())


@given(st.lists(st.integers(min_value=-10_000, max_value=10_000), min_size=1, max_size=6),
       st.lists(st.sampled_from(OPS), min_size=5, max_size=5))
def test_matches_python_arithmetic(nums, ops):
    expr = str(nums[0])
    for n, op in zip(nums[1:], ops, strict=False):  # ops is longer on purpose
        expr += f" {op} ({n})"
    expected = eval(expr)  # only digits, + - * and parentheses built above
    r = box.call("calculator", {"expression": expr})
    # integers only, so the answer is exact; comparing as float would lose digits above 2**53
    assert not r.error and r.output == str(expected)


@given(st.floats(min_value=0, max_value=1e6, allow_nan=False), st.integers(min_value=1, max_value=1000))
def test_division_is_rounded_not_wrong(a, b):
    r = box.call("calculator", {"expression": f"{a!r} / {b}"})
    assert not r.error and abs(float(r.output) - a / b) < 1e-5


@given(st.text(max_size=40))
def test_any_text_gives_an_answer_or_a_clean_error(text):
    r = box.call("calculator", {"expression": text})
    assert r.kind in ("ok", "tool_error")
