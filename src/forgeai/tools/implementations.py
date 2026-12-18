"""Safe implementations of the 4 initial ForgeAI tools."""

from __future__ import annotations

import ast
import operator
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pandas as pd


class ToolExecutionError(RuntimeError):
    """Raised when a tool invocation violates security or fails."""


# --- Tool 1: CSV Lookup (strictly confined to authorized docs directory) ---

def csv_lookup(
    allowed_dir: Path,
    query: str = "",
    filename: str = "",
    filters: dict[str, Any] | None = None,
    limit: int = 10,
) -> dict[str, Any]:
    """Search and filter authorized CSV files inside allowed_dir."""
    base_dir = Path(allowed_dir).resolve()
    if not base_dir.exists():
        raise ToolExecutionError("Authorized document directory does not exist.")

    csv_files = sorted(p for p in base_dir.rglob("*.csv") if p.is_file())
    if filename:
        candidate = (base_dir / Path(filename).name).resolve()
        if not candidate.is_relative_to(base_dir):
            raise ToolExecutionError(f"Access denied outside authorized directory: {filename}")
        if not candidate.exists():
            # Search nested authorized folders by exact filename
            matches = [p for p in csv_files if p.name == Path(filename).name]
            if not matches:
                raise ToolExecutionError(f"CSV file '{filename}' not found in authorized documents.")
            csv_files = matches
        else:
            csv_files = [candidate]

    if not csv_files:
        return {"records": [], "total_matches": 0, "message": "No CSV files found in authorized documents."}

    matched_rows: list[dict[str, Any]] = []
    q_terms = [t.lower() for t in query.split() if len(t) > 1]

    for csv_path in csv_files:
        if not csv_path.resolve().is_relative_to(base_dir):
            continue
        df = pd.read_csv(csv_path)
        for _, row in df.iterrows():
            row_dict = {str(k): (None if pd.isna(v) else v) for k, v in row.items()}
            # Apply structured filters if provided
            if filters:
                ok = True
                for fk, fv in filters.items():
                    if fk not in row_dict:
                        ok = False
                        break
                    if str(fv).lower() not in str(row_dict[fk]).lower():
                        ok = False
                        break
                if not ok:
                    continue

            row_blob = " ".join(f"{k} {v}" for k, v in row_dict.items()).lower()
            if q_terms:
                score = sum(1 for term in q_terms if term in row_blob)
                if score == 0:
                    continue
            else:
                score = 1

            matched_rows.append(
                {
                    "source_file": csv_path.name,
                    "match_score": score,
                    "record": row_dict,
                }
            )

    matched_rows.sort(key=lambda item: item["match_score"], reverse=True)
    limited = matched_rows[: max(1, min(limit, 25))]
    return {
        "total_matches": len(matched_rows),
        "returned": len(limited),
        "records": limited,
    }


# --- Tool 2: Safe AST Calculator (never uses eval/exec) ---

_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCS = {
    "round": round,
    "abs": abs,
    "min": min,
    "max": max,
    "sum": sum,
}


def _eval_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_ast(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        left = _eval_ast(node.left)
        right = _eval_ast(node.right)
        if isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod)) and right == 0:
            raise ToolExecutionError("Division by zero.")
        if isinstance(node.op, ast.Pow) and abs(right) > 20:
            raise ToolExecutionError("Exponent exceeds safe limit.")
        return float(_BIN_OPS[type(node.op)](left, right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return float(_UNARY_OPS[type(node.op)](_eval_ast(node.operand)))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn_name = node.func.id
        if fn_name not in _SAFE_FUNCS:
            raise ToolExecutionError(f"Unsupported function '{fn_name}' in calculator.")
        if fn_name == "sum":
            if len(node.args) != 1 or not isinstance(node.args[0], (ast.List, ast.Tuple)):
                raise ToolExecutionError("sum() requires a single list/tuple literal.")
            vals = [_eval_ast(elt) for elt in node.args[0].elts]
            return float(sum(vals))
        args = [_eval_ast(a) for a in node.args]
        if fn_name == "round" and len(args) == 2:
            return float(round(args[0], int(args[1])))
        return float(_SAFE_FUNCS[fn_name](*args))
    raise ToolExecutionError(f"Disallowed expression construct: {ast.dump(node)}")


def calculator(expression: str) -> dict[str, Any]:
    """Safely evaluate arithmetic expressions including percentages like '15% of 200' or '120 * 1.15'."""
    expr = expression.strip()
    if not expr or len(expr) > 300:
        raise ToolExecutionError("Expression must be 1..300 characters.")

    # Normalize common percentage notation e.g. "10%" -> "(10/100)"
    import re

    normalized = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100.0)", expr)
    normalized = re.sub(r"\bof\b", "*", normalized, flags=re.IGNORECASE)

    try:
        tree = ast.parse(normalized, mode="eval")
        result = _eval_ast(tree)
    except ToolExecutionError:
        raise
    except Exception as exc:
        raise ToolExecutionError(f"Invalid arithmetic expression '{expression}': {exc}") from exc

    clean_result: int | float = int(result) if result.is_integer() else round(result, 6)
    return {"expression": expression, "result": clean_result}


# --- Tool 3: Keyless Public HTTP API (Open-Meteo Weather) ---

def public_http_api(location: str, forecast_days: int = 1) -> dict[str, Any]:
    """Query Open-Meteo geocoding and weather forecast APIs with timeouts."""
    loc = location.strip()
    if not loc:
        raise ToolExecutionError("Location is required for weather lookup.")
    days = max(1, min(int(forecast_days), 7))

    try:
        with httpx.Client(timeout=8.0) as client:
            geo_resp = client.get(
                "https://geocoding-api.open-meteo.com/v1/search",
                params={"name": loc, "count": 1, "language": "en", "format": "json"},
            )
            geo_resp.raise_for_status()
            results = geo_resp.json().get("results") or []
            if not results:
                return {"location": loc, "found": False, "error": "Location not found."}
            place = results[0]
            lat = place["latitude"]
            lon = place["longitude"]

            wx_resp = client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={
                    "latitude": lat,
                    "longitude": lon,
                    "current": "temperature_2m,wind_speed_10m,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum",
                    "forecast_days": days,
                    "timezone": "auto",
                },
            )
            wx_resp.raise_for_status()
            wx = wx_resp.json()
            return {
                "found": True,
                "resolved_location": f"{place.get('name')}, {place.get('country')}",
                "latitude": lat,
                "longitude": lon,
                "current": wx.get("current", {}),
                "daily": wx.get("daily", {}),
            }
    except Exception as exc:
        return {"found": False, "location": loc, "error": f"Weather API unavailable: {exc}"}


# --- Tool 4: Current Date / Time ---

def current_date(timezone_name: str = "UTC") -> dict[str, Any]:
    """Return current date and ISO timestamp in the specified timezone."""
    tz_name = timezone_name.strip() or "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception as exc:
        raise ToolExecutionError(f"Invalid timezone '{tz_name}': {exc}") from exc
    now = datetime.now(tz)
    return {
        "timezone": tz_name,
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "iso_timestamp": now.isoformat(),
        "weekday": now.strftime("%A"),
    }
