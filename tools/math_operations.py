"""Safe, deterministic arithmetic tools for FitWhiz."""

from __future__ import annotations

import math
from functools import reduce
from operator import mul, sub, truediv
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from fitwhiz.tools import ToolAccess, ToolDefinition, ToolRegistry


Operation = Literal["add", "subtract", "multiply", "divide", "power", "modulo", "average"]


class MathInput(BaseModel):
    operation: Operation = Field(description="The arithmetic operation to perform.")
    numbers: list[float] = Field(
        min_length=1,
        max_length=100,
        description=(
            "Numbers to process from left to right. Add, multiply, and average accept one or more numbers; "
            "the other operations require at least two."
        ),
    )

    @field_validator("numbers")
    @classmethod
    def numbers_must_be_finite(cls, numbers: list[float]) -> list[float]:
        if not all(math.isfinite(number) for number in numbers):
            raise ValueError("All numbers must be finite.")
        return numbers


class MathOutput(BaseModel):
    operation: Operation
    numbers: list[float]
    result: float


def calculate_math(item: MathInput) -> MathOutput:
    """Perform explicit arithmetic without evaluating arbitrary code or expressions."""
    if item.operation in {"subtract", "divide", "power", "modulo"} and len(item.numbers) < 2:
        raise ValueError(f"The {item.operation} operation requires at least two numbers.")

    try:
        if item.operation == "add":
            result = sum(item.numbers)
        elif item.operation == "subtract":
            result = reduce(sub, item.numbers)
        elif item.operation == "multiply":
            result = reduce(mul, item.numbers)
        elif item.operation == "divide":
            result = reduce(truediv, item.numbers)
        elif item.operation == "power":
            result = reduce(pow, item.numbers)
        elif item.operation == "modulo":
            result = reduce(lambda left, right: left % right, item.numbers)
        else:
            result = sum(item.numbers) / len(item.numbers)
    except (OverflowError, ZeroDivisionError, ValueError) as exc:
        raise ValueError(f"Could not perform {item.operation}: {exc}") from exc

    if isinstance(result, complex) or not math.isfinite(result):
        raise ValueError("The result is outside the supported finite number range.")
    return MathOutput(operation=item.operation, numbers=item.numbers, result=float(result))


def register_math_tools(registry: ToolRegistry) -> None:
    """Register safe arithmetic tools on a FitWhiz registry."""
    registry.register(
        ToolDefinition(
            name="calculate_math",
            description=(
                "Perform safe arithmetic on explicit numbers. Use for sums, differences, products, quotients, "
                "powers, remainders, and averages; do not use it for BMI, calories, macros, or nutrition totals."
            ),
            input_model=MathInput,
            output_model=MathOutput,
            handler=calculate_math,
            access=ToolAccess.READ,
        )
    )
