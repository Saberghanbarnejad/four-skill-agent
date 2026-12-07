"""A small arithmetic evaluator with an explicit AST allowlist."""

import ast
import math
import operator
from typing import Callable


_BINARY_OPERATORS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPERATORS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}
_PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789.")
_MAX_EXPRESSION_LENGTH = 200
_MAX_ABS_VALUE = 1e100
_MAX_EXPONENT = 100


class CalculationError(ValueError):
    """Raised when input is not a supported, bounded arithmetic expression."""


def normalize_expression(expression: str) -> str:
    if len(expression) > _MAX_EXPRESSION_LENGTH:
        raise CalculationError("Expression is too long")
    normalized = expression.translate(_PERSIAN_DIGITS).strip()
    return normalized.replace("×", "*").replace("÷", "/").replace("−", "-")


def safe_calculate(expression: str) -> int | float:
    """Evaluate numeric arithmetic without Python ``eval`` or arbitrary names."""

    normalized = normalize_expression(expression)
    try:
        tree = ast.parse(normalized, mode="eval")
    except SyntaxError as exc:
        raise CalculationError("The extracted expression is not valid arithmetic") from exc

    def visit(node: ast.AST) -> int | float:
        if isinstance(node, ast.Expression):
            return visit(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            value = node.value
        elif isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
            left = visit(node.left)
            right = visit(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > _MAX_EXPONENT:
                raise CalculationError("Exponent is outside the supported range")
            try:
                value = _BINARY_OPERATORS[type(node.op)](left, right)
            except ArithmeticError as exc:
                raise CalculationError("The expression cannot be evaluated") from exc
        elif isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
            value = _UNARY_OPERATORS[type(node.op)](visit(node.operand))
        else:
            raise CalculationError("Only basic arithmetic operators and numbers are allowed")

        if isinstance(value, complex) or (isinstance(value, float) and not math.isfinite(value)):
            raise CalculationError("Result must be a finite real number")
        if abs(value) > _MAX_ABS_VALUE:
            raise CalculationError("Result is outside the supported numeric range")
        return value

    result = visit(tree)
    if isinstance(result, float) and not result.is_integer():
        return result
    return int(result)


def format_number(value: int | float) -> str:
    """Render integer-valued floats cleanly while preserving useful precision."""

    if isinstance(value, int) or value.is_integer():
        return str(int(value))
    return format(value, ".12g")
