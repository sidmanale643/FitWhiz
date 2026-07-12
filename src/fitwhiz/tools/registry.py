"""Typed tool registry; only explicit application tools can be registered."""

from collections.abc import Callable
from enum import StrEnum
from typing import Any, List

from pydantic import BaseModel


class ToolAccess(StrEnum):
    READ = "read"
    WRITE = "write"
    MEMORY = "memory"


class ToolDefinition:
    def __init__(self, *, name: str, description: str, input_model: type[BaseModel], output_model: type[BaseModel], handler: Callable[[BaseModel], BaseModel], access: ToolAccess) -> None:
        self.name, self.description = name, description
        self.input_model, self.output_model, self.handler, self.access = input_model, output_model, handler, access

    def openrouter_schema(self) -> dict[str, Any]:
        return {"type": "function", "function": {"name": self.name, "description": self.description, "parameters": self.input_model.model_json_schema()}}

    def execute(self, arguments: dict[str, Any]) -> dict[str, Any]:
        validated_input = self.input_model.model_validate(arguments)
        result = self.handler(validated_input)
        return self.output_model.model_validate(result).model_dump(mode="json")


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def resolve(self, name: str) -> ToolDefinition:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise LookupError(f"Unknown FitWhiz tool: {name}") from exc

    def list(self, access: ToolAccess | None = None) -> List[ToolDefinition]:
        return [tool for tool in self._tools.values() if access is None or tool.access == access]

    def schemas(self, access: ToolAccess | None = None) -> List[dict[str, Any]]:
        return [tool.openrouter_schema() for tool in self.list(access)]

    def execute(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return self.resolve(name).execute(arguments)
