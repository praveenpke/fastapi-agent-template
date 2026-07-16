"""Built-in example tools. All are pure-Python: no network, no API keys."""

from __future__ import annotations

import ast
import operator
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from app.tools.registry import registry

# --------------------------------------------------------------------------
# calculator: safe arithmetic evaluator (AST-based; no eval())
# --------------------------------------------------------------------------

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.USub: operator.neg, ast.UAdd: operator.pos}
_MAX_POW = 10_000


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, int | float):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left, right = _eval_node(node.left), _eval_node(node.right)
        if isinstance(node.op, ast.Pow) and (abs(left) > _MAX_POW or abs(right) > 1_000):
            raise ValueError("exponent too large")
        return _BIN_OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
    raise ValueError(f"unsupported expression element: {ast.dump(node)[:60]}")


@registry.register(timeout=5.0)
def calculator(expression: str) -> str:
    """Evaluate an arithmetic expression (+, -, *, /, //, %, **, parentheses).

    Example: "2 + 2 * 10" -> "22"
    """
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        raise ValueError(f"invalid expression: {expression!r}") from exc
    result = _eval_node(tree)
    if isinstance(result, float) and result.is_integer():
        result = int(result)
    return str(result)


# --------------------------------------------------------------------------
# current_time
# --------------------------------------------------------------------------


@registry.register(timeout=5.0)
def current_time(timezone: str = "UTC") -> str:
    """Get the current date and time. Optionally pass an IANA timezone name
    such as "America/New_York" or "Asia/Kolkata" (defaults to UTC)."""
    tz = UTC if timezone.upper() == "UTC" else ZoneInfo(timezone)
    now = datetime.now(tz)
    return now.strftime(f"%Y-%m-%d %H:%M:%S %Z ({timezone})")


# --------------------------------------------------------------------------
# text_stats
# --------------------------------------------------------------------------


@registry.register(timeout=5.0)
def text_stats(text: str) -> str:
    """Count characters, words, and lines in a piece of text."""
    words = text.split()
    lines = text.splitlines() or [""]
    longest = max(words, key=len) if words else ""
    return (
        f"characters={len(text)}, words={len(words)}, lines={len(lines)}, "
        f"longest_word={longest!r}"
    )


# --------------------------------------------------------------------------
# unit_convert
# --------------------------------------------------------------------------

_LENGTH_TO_METERS = {
    "mm": 0.001,
    "cm": 0.01,
    "m": 1.0,
    "km": 1000.0,
    "in": 0.0254,
    "ft": 0.3048,
    "yd": 0.9144,
    "mi": 1609.344,
}
_WEIGHT_TO_KG = {"mg": 1e-6, "g": 0.001, "kg": 1.0, "oz": 0.028349523125, "lb": 0.45359237}


@registry.register(timeout=5.0)
def unit_convert(value: float, from_unit: str, to_unit: str) -> str:
    """Convert between units. Supports length (mm, cm, m, km, in, ft, yd, mi),
    weight (mg, g, kg, oz, lb), and temperature (c, f, k)."""
    f, t = from_unit.lower().strip(), to_unit.lower().strip()

    if f in _LENGTH_TO_METERS and t in _LENGTH_TO_METERS:
        result = value * _LENGTH_TO_METERS[f] / _LENGTH_TO_METERS[t]
    elif f in _WEIGHT_TO_KG and t in _WEIGHT_TO_KG:
        result = value * _WEIGHT_TO_KG[f] / _WEIGHT_TO_KG[t]
    elif f in {"c", "f", "k"} and t in {"c", "f", "k"}:
        celsius = {"c": value, "f": (value - 32) * 5 / 9, "k": value - 273.15}[f]
        result = {"c": celsius, "f": celsius * 9 / 5 + 32, "k": celsius + 273.15}[t]
    else:
        raise ValueError(f"cannot convert from {from_unit!r} to {to_unit!r}")

    return f"{value:g} {from_unit} = {round(result, 6):g} {to_unit}"
