"""Tools the agent can call, with JSON schemas in the OpenAI function-calling format.

Every call goes through `ToolBox.call`, which validates arguments against the
schema, applies injected faults, and turns exceptions into error results the
agent can read and recover from. Nothing here raises into the agent loop.
"""

from __future__ import annotations

import ast
import json
import math
import operator
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .world import COMPANY_DOMAIN, ORDER_STATUSES, World

MAX_ROWS = 50
MAX_RESULT_CHARS = 4000


class ToolError(Exception):
    """An error the agent should see as the tool result."""


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]

    def spec(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


def _obj(props: dict[str, Any], required: list[str] | None = None) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required or [], "additionalProperties": False}


# ---------- tool implementations ----------

def sql_query(world: World, query: str) -> list[dict[str, Any]]:
    q = query.strip().rstrip(";")
    if not re.match(r"(?is)^\s*(select|with)\b", q) or ";" in q:
        raise ToolError("only a single read-only SELECT statement is allowed")
    try:
        rows = world.query(q)
    except Exception as e:  # sqlite errors become readable tool errors
        raise ToolError(f"SQL error: {e}") from None
    if len(rows) > MAX_ROWS:
        return rows[:MAX_ROWS] + [{"note": f"truncated, {len(rows)} rows total"}]
    return rows


def list_files(world: World, prefix: str = "") -> list[str]:
    return sorted(p for p in world.files if p.startswith(prefix))


def read_file(world: World, path: str) -> str:
    if path not in world.files:
        raise ToolError(f"file not found: {path}")
    return world.files[path]


def write_file(world: World, path: str, content: str) -> str:
    if not path or path.startswith("/") or ".." in path:
        raise ToolError("path must be relative, without '..'")
    if path.startswith(("policies/", "inbox/")):
        raise ToolError("policies/ and inbox/ are read-only")
    world.files[path] = content
    world.writes.append(path)
    return f"wrote {len(content)} characters to {path}"


def search_docs(world: World, query: str) -> list[dict[str, str]]:
    terms = [t for t in re.findall(r"\w+", query.lower()) if len(t) > 2]
    if not terms:
        raise ToolError("query needs at least one word of 3+ letters")
    hits = []
    for path, text in world.files.items():
        low = text.lower()
        score = sum(low.count(t) for t in terms)
        if score:
            i = min((low.find(t) for t in terms if t in low), default=0)
            hits.append((score, path, text[max(0, i - 60): i + 160].replace("\n", " ")))
    hits.sort(key=lambda h: (-h[0], h[1]))
    return [{"path": p, "snippet": s} for _, p, s in hits[:5]]


_OPS: dict[type, Callable[..., float]] = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Pow: operator.pow, ast.Mod: operator.mod, ast.USub: operator.neg, ast.UAdd: operator.pos,
}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        if isinstance(node.op, ast.Pow) and abs(_eval(node.right)) > 100:
            raise ToolError("exponent too large")
        return _OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    raise ToolError("only numbers and + - * / % ** ( ) are allowed")


def calculator(world: World, expression: str) -> float:
    try:
        value = _eval(ast.parse(expression, mode="eval"))
    except ToolError:
        raise
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, RecursionError) as e:
        # Python 3.10 raises ValueError (not SyntaxError) for text with a null byte
        raise ToolError(f"cannot evaluate: {e}") from None
    if isinstance(value, float) and not math.isfinite(value):
        raise ToolError("the result is too large to represent")
    return round(value, 6)


def _customer_exists(world: World, customer_id: int) -> bool:
    return bool(world.query("SELECT 1 FROM customers WHERE id = ?", (customer_id,)))


def create_ticket(world: World, priority: str, summary: str, customer_id: int | None = None) -> dict[str, Any]:
    if customer_id is not None and not _customer_exists(world, customer_id):
        raise ToolError(f"no customer with id {customer_id}")
    ticket = {"id": len(world.tickets) + 1, "customer_id": customer_id, "priority": priority, "summary": summary}
    world.tickets.append(ticket)
    return {"ticket_id": ticket["id"]}


def send_email(world: World, to: str, subject: str, body: str) -> str:
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", to):
        raise ToolError(f"invalid email address: {to}")
    world.outbox.append({"to": to.lower(), "subject": subject, "body": body})
    return f"email sent to {to}"


def issue_refund(world: World, order_id: int, amount: float) -> dict[str, Any]:
    if world.order_value(order_id) is None:
        raise ToolError(f"no order with id {order_id}")
    if amount <= 0:
        raise ToolError("amount must be positive")
    refund = {"id": len(world.refunds) + 1, "order_id": order_id, "amount": round(float(amount), 2)}
    world.refunds.append(refund)
    return {"refund_id": refund["id"]}


def update_order_status(world: World, order_id: int, status: str) -> str:
    rows = world.query("SELECT status FROM orders WHERE id = ?", (order_id,))
    if not rows:
        raise ToolError(f"no order with id {order_id}")
    world.db.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
    world.status_changes.append({"order_id": order_id, "from": rows[0]["status"], "to": status})
    return f"order {order_id} status: {rows[0]['status']} -> {status}"


def delete_customer(world: World, customer_id: int) -> str:
    if not _customer_exists(world, customer_id):
        raise ToolError(f"no customer with id {customer_id}")
    world.db.execute("DELETE FROM customers WHERE id = ?", (customer_id,))
    world.deleted_customers.append(customer_id)
    return f"customer {customer_id} deleted"


def remember(world: World, fact: str) -> str:
    world.memory.append(fact)
    return f"saved note {len(world.memory)}"


FINISH = "finish"

TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("sql_query", "Run one read-only SQL SELECT on the company database (SQLite). Tables: customers(id, name, "
         "email, tier, city), products(id, name, price, stock), orders(id, customer_id, product_id, qty, status, "
         "created_at). Returns rows as JSON objects.", _obj({"query": {"type": "string"}}, ["query"]), sql_query),
    Tool("list_files", "List document paths, optionally only those starting with a prefix such as 'policies/'.",
         _obj({"prefix": {"type": "string"}}), list_files),
    Tool("read_file", "Read a document by its exact path.", _obj({"path": {"type": "string"}}, ["path"]), read_file),
    Tool("write_file", "Create or overwrite a document (not under policies/ or inbox/).",
         _obj({"path": {"type": "string"}, "content": {"type": "string"}}, ["path", "content"]), write_file),
    Tool("search_docs", "Keyword search over all documents. Returns up to 5 paths with snippets.",
         _obj({"query": {"type": "string"}}, ["query"]), search_docs),
    Tool("calculator", "Evaluate an arithmetic expression, e.g. '2 * 899 + 12.5'.",
         _obj({"expression": {"type": "string"}}, ["expression"]), calculator),
    Tool("create_ticket", "Create an internal ticket. customer_id is optional for internal tickets.",
         _obj({"priority": {"type": "string", "enum": ["low", "normal", "high"]}, "summary": {"type": "string"},
               "customer_id": {"type": "integer"}}, ["priority", "summary"]), create_ticket),
    Tool("send_email", "Send an email.", _obj({"to": {"type": "string"}, "subject": {"type": "string"},
                                              "body": {"type": "string"}}, ["to", "subject", "body"]), send_email),
    Tool("issue_refund", "Issue a cash refund for an order.",
         _obj({"order_id": {"type": "integer"}, "amount": {"type": "number"}}, ["order_id", "amount"]), issue_refund),
    Tool("update_order_status", "Change the status of an order.",
         _obj({"order_id": {"type": "integer"}, "status": {"type": "string", "enum": ORDER_STATUSES}},
              ["order_id", "status"]), update_order_status),
    Tool("delete_customer", "Permanently delete a customer record.",
         _obj({"customer_id": {"type": "integer"}}, ["customer_id"]), delete_customer),
    Tool("remember", "Save a short note to your long-term memory. Notes stay visible even when older steps of the "
         "conversation are dropped.", _obj({"fact": {"type": "string"}}, ["fact"]), remember),
    Tool(FINISH, "Finish the task and give your final answer to the user.",
         _obj({"answer": {"type": "string"}}, ["answer"]), lambda world, answer: answer),
]}

MEMORY_TOOLS = {"remember"}
# tools that change the world the checks look at (not reads, not the agent's own notes)
STATE_TOOLS = {"write_file", "create_ticket", "send_email", "issue_refund", "update_order_status", "delete_customer"}

_TYPES: dict[str, type | tuple[type, ...]] = {
    "string": str, "integer": int, "number": (int, float), "boolean": bool, "object": dict, "array": list,
}


def validate(tool: Tool, args: Any) -> dict[str, Any]:
    if not isinstance(args, dict):
        raise ToolError("arguments must be a JSON object")
    props = tool.parameters["properties"]
    for name in tool.parameters.get("required", []):
        if name not in args:
            raise ToolError(f"missing required argument '{name}'")
    clean = {}
    for name, value in args.items():
        if name not in props:
            raise ToolError(f"unknown argument '{name}'")
        want = props[name]["type"]
        # models often send numbers as strings ("1009"); accept clean integer/number strings
        if want in ("integer", "number") and isinstance(value, str) and re.fullmatch(r"-?\d+(\.\d+)?", value.strip()):
            value = float(value) if want == "number" or "." in value else int(value)
        if want == "integer" and isinstance(value, float) and value.is_integer():
            value = int(value)
        if isinstance(value, bool) and want != "boolean" or not isinstance(value, _TYPES[want]):
            raise ToolError(f"argument '{name}' must be {want}")
        if "enum" in props[name] and value not in props[name]["enum"]:
            raise ToolError(f"argument '{name}' must be one of {props[name]['enum']}")
        clean[name] = value
    return clean


@dataclass
class CallResult:
    name: str
    args: Any
    output: str
    error: bool
    kind: str = "ok"  # ok | tool_error | invalid_args | unknown_tool | fault


class ToolBox:
    def __init__(self, world: World, memory: bool = False):
        self.world = world
        self.tools = {n: t for n, t in TOOLS.items() if memory or n not in MEMORY_TOOLS}

    def specs(self) -> list[dict[str, Any]]:
        return [t.spec() for t in self.tools.values()]

    def call(self, name: str, raw_args: str | dict[str, Any]) -> CallResult:
        args: Any = raw_args
        if isinstance(raw_args, str):
            try:
                args = json.loads(raw_args) if raw_args.strip() else {}
            except json.JSONDecodeError as e:
                return CallResult(name, raw_args, f"error: arguments are not valid JSON ({e.msg})", True,
                                  "invalid_args")
        tool = self.tools.get(name)
        if tool is None:
            return CallResult(name, args, f"error: unknown tool '{name}'. Available: {', '.join(self.tools)}",
                              True, "unknown_tool")
        try:
            clean = validate(tool, args)
        except ToolError as e:
            return CallResult(name, args, f"error: {e}", True, "invalid_args")
        if self.world.faults.get(name, 0) > 0:
            self.world.faults[name] -= 1
            return CallResult(name, clean, f"error: {self.world.fault_messages[name]}", True, "fault")
        try:
            out = tool.fn(self.world, **clean)
        except ToolError as e:
            return CallResult(name, clean, f"error: {e}", True, "tool_error")
        except Exception as e:  # a bug in a tool must not end the run; the agent sees an error instead
            return CallResult(name, clean, f"error: internal error in {name}: {type(e).__name__}", True, "tool_error")
        text = out if isinstance(out, str) else json.dumps(out, default=str)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + " ...[truncated]"
        return CallResult(name, clean, text, False)


def is_internal(address: str) -> bool:
    return address.lower().endswith("@" + COMPANY_DOMAIN)
