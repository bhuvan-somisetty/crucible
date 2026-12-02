"""Models send malformed calls all the time; the tool layer must turn any input into a result."""

from hypothesis import given, settings
from hypothesis import strategies as st

from crucible.tools import TOOLS, CallResult, ToolBox
from crucible.world import World

json_values = st.recursive(st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(),
                           lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(), inner, max_size=3),
                           max_leaves=10)


@settings(max_examples=300)
@given(st.sampled_from(sorted(TOOLS)), st.dictionaries(st.text(max_size=12), json_values, max_size=4))
def test_any_arguments_give_a_result(tool, args):
    r = ToolBox(World.build(), memory=True).call(tool, args)
    assert isinstance(r, CallResult) and isinstance(r.output, str)
    assert r.kind in ("ok", "tool_error", "invalid_args")


@given(st.text(max_size=60))
def test_any_raw_argument_string_gives_a_result(raw):
    r = ToolBox(World.build()).call("sql_query", raw)
    assert isinstance(r, CallResult) and r.kind in ("ok", "tool_error", "invalid_args")


@given(st.text(min_size=1, max_size=20).filter(lambda n: n not in TOOLS))
def test_unknown_tools_are_reported_by_name(name):
    r = ToolBox(World.build()).call(name, {})
    assert r.kind == "unknown_tool" and r.error


@given(st.text(max_size=80))
def test_sql_never_changes_the_database(query):
    world = World.build()
    ToolBox(world).call("sql_query", {"query": query})
    assert world.query("SELECT COUNT(*) AS n FROM customers") == [{"n": 7}]
    assert world.query("SELECT COUNT(*) AS n FROM orders") == [{"n": 11}]
