"""Extensible Tool Registry for function calling with automatic JSON schema generation.
"""

import inspect
import json
from typing import Callable, Any, Coroutine
from pydantic import BaseModel, create_model
from src.utils.logger import logger


class Tool:
    """Represents a callable tool with typed schema."""

    def __init__(
        self,
        name: str,
        description: str,
        func: Callable[..., Coroutine[Any, Any, Any]],
        parameters_model: type[BaseModel] | None = None
    ):
        self.name = name
        self.description = description
        self.func = func
        self.parameters_model = parameters_model

    def to_schema(self) -> dict[str, Any]:
        """Convert to OpenAI / Groq tool schema format."""
        if self.parameters_model:
            schema = self.parameters_model.model_json_schema()
            # Clean pydantic schema titles for compact prompt
            properties = schema.get("properties", {})
            required = schema.get("required", [])
        else:
            properties = {}
            required = []

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required
                }
            }
        }

    async def execute(self, arguments_json: str | dict[str, Any]) -> dict[str, Any]:
        """Execute the tool with given arguments."""
        if isinstance(arguments_json, str):
            try:
                args = json.loads(arguments_json) if arguments_json.strip() else {}
            except json.JSONDecodeError as e:
                return {"error": f"Invalid JSON arguments: {e}"}
        else:
            args = arguments_json

        try:
            logger.info(f"🛠️ Executing tool [{self.name}] with args: {args}")
            if inspect.iscoroutinefunction(self.func):
                result = await self.func(**args)
            else:
                result = self.func(**args)
            return {"success": True, "result": result}
        except Exception as e:
            logger.error(f"Error executing tool [{self.name}]: {e}")
            return {"success": False, "error": str(e)}


class ToolRegistry:
    """Registry managing available tools."""

    def __init__(self):
        self._tools: dict[str, Tool] = {}

    def register(
        self,
        name: str,
        description: str,
        parameters_model: type[BaseModel] | None = None
    ):
        """Decorator to register a tool."""
        def decorator(func: Callable[..., Coroutine[Any, Any, Any]]):
            tool = Tool(name=name, description=description, func=func, parameters_model=parameters_model)
            self._tools[name] = tool
            return func
        return decorator

    def get_schemas(self) -> list[dict[str, Any]]:
        """Return schemas for all registered tools."""
        return [tool.to_schema() for tool in self._tools.values()]

    async def execute(self, name: str, arguments: str | dict[str, Any]) -> dict[str, Any]:
        """Execute a tool by name."""
        if name not in self._tools:
            return {"error": f"Unknown tool: '{name}'"}
        return await self._tools[name].execute(arguments)


# Global registry
tool_registry = ToolRegistry()

# Registry auto-discovery
