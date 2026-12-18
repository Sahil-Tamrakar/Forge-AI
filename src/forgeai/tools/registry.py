"""Tool Registry and restricted tool execution dispatcher."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from forgeai.schemas import ToolCallTrace, ToolSpec
from forgeai.tools.implementations import (
    ToolExecutionError,
    calculator,
    csv_lookup,
    current_date,
    public_http_api,
)

TOOL_REGISTRY: dict[str, ToolSpec] = {
    "csv_lookup": ToolSpec(
        tool_id="csv_lookup",
        name="CSV Catalogue Lookup",
        description="Search and filter authorized uploaded CSV tables by keyword or column filters.",
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search keywords or part ID"},
                "filename": {"type": "string", "description": "Optional specific CSV filename"},
                "filters": {"type": "object", "description": "Optional column exact/substring filters"},
                "limit": {"type": "integer", "default": 10},
            },
        },
        output_schema={
            "type": "object",
            "properties": {
                "total_matches": {"type": "integer"},
                "records": {"type": "array"},
            },
        },
        usage_conditions=[
            "Uploaded document collection includes one or more CSV files.",
            "Assistant brief asks for catalogue lookup, stock/price checks, tabular comparison, or inventory queries.",
        ],
        implementation_ref="forgeai.tools.implementations:csv_lookup",
    ),
    "calculator": ToolSpec(
        tool_id="calculator",
        name="Safe Arithmetic Calculator",
        description="Perform exact arithmetic calculations including totals, quantities, discounts, taxes, and percentages.",
        input_schema={
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Arithmetic expression e.g. '12 * 45.5 + 10%'"},
            },
            "required": ["expression"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "expression": {"type": "string"},
                "result": {"type": "number"},
            },
        },
        usage_conditions=[
            "Assistant brief requires calculating totals, costs, discounts, quantities, budgets, or numeric comparisons.",
        ],
        implementation_ref="forgeai.tools.implementations:calculator",
    ),
    "public_http_api": ToolSpec(
        tool_id="public_http_api",
        name="Open-Meteo Weather API",
        description="Fetch live weather forecasts for a city/port location via keyless Open-Meteo API.",
        input_schema={
            "type": "object",
            "properties": {
                "location": {"type": "string", "description": "City, port, or region name"},
                "forecast_days": {"type": "integer", "default": 1},
            },
            "required": ["location"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "found": {"type": "boolean"},
                "current": {"type": "object"},
                "daily": {"type": "object"},
            },
        },
        usage_conditions=[
            "Assistant brief explicitly asks for live weather, marine weather, temperature, or meteorological forecast data.",
        ],
        implementation_ref="forgeai.tools.implementations:public_http_api",
    ),
    "current_date": ToolSpec(
        tool_id="current_date",
        name="Current Date & Time",
        description="Retrieve the current date, weekday, and time in a specified timezone.",
        input_schema={
            "type": "object",
            "properties": {
                "timezone_name": {"type": "string", "default": "UTC"},
            },
        },
        output_schema={
            "type": "object",
            "properties": {
                "date": {"type": "string"},
                "iso_timestamp": {"type": "string"},
            },
        },
        usage_conditions=[
            "Assistant brief explicitly requires knowing today's date, current deadlines, or live time-sensitive scheduling.",
        ],
        implementation_ref="forgeai.tools.implementations:current_date",
    ),
}


class ToolDispatcher:
    """Executes ONLY tools explicitly selected in an AgentDefinition."""

    def __init__(self, allowed_tools: list[str], allowed_docs_dir: Path) -> None:
        self.allowed_tools = set(allowed_tools)
        self.allowed_docs_dir = Path(allowed_docs_dir).resolve()

    def list_allowed_specs(self) -> list[ToolSpec]:
        return [TOOL_REGISTRY[t] for t in self.allowed_tools if t in TOOL_REGISTRY]

    def execute(self, tool_id: str, arguments: dict[str, Any]) -> ToolCallTrace:
        if tool_id not in TOOL_REGISTRY:
            return ToolCallTrace(
                tool_id=tool_id,
                arguments=arguments,
                output=None,
                success=False,
                error=f"Unknown tool '{tool_id}' is not in the Tool Registry.",
            )
        if tool_id not in self.allowed_tools:
            return ToolCallTrace(
                tool_id=tool_id,
                arguments=arguments,
                output=None,
                success=False,
                error=f"Tool '{tool_id}' is NOT authorized for this agent.",
            )

        try:
            if tool_id == "csv_lookup":
                res = csv_lookup(
                    allowed_dir=self.allowed_docs_dir,
                    query=str(arguments.get("query", "")),
                    filename=str(arguments.get("filename", "")),
                    filters=arguments.get("filters"),
                    limit=int(arguments.get("limit", 10)),
                )
            elif tool_id == "calculator":
                res = calculator(expression=str(arguments.get("expression", "")))
            elif tool_id == "public_http_api":
                res = public_http_api(
                    location=str(arguments.get("location", "")),
                    forecast_days=int(arguments.get("forecast_days", 1)),
                )
            elif tool_id == "current_date":
                res = current_date(timezone_name=str(arguments.get("timezone_name", "UTC")))
            else:
                raise ToolExecutionError(f"Tool '{tool_id}' missing handler.")

            return ToolCallTrace(
                tool_id=tool_id,
                arguments=arguments,
                output=res,
                success=True,
            )
        except Exception as exc:
            return ToolCallTrace(
                tool_id=tool_id,
                arguments=arguments,
                output=None,
                success=False,
                error=str(exc),
            )
