"""Bounded structural response checks derived from OpenAPI JSON schemas."""

from __future__ import annotations

from collections.abc import Callable

_TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}
_ANNOTATIONS = {"description", "title", "example", "examples", "default", "deprecated", "readOnly", "writeOnly"}


def response_shape(schema, resolve: Callable = lambda node: node) -> dict:
    """Build a JSON-only check or reject schemas outside the supported subset."""
    remaining = 150

    def visit(node, depth: int) -> dict:
        nonlocal remaining
        remaining -= 1
        if depth > 10 or remaining < 0:
            raise ValueError("The response schema is too deeply nested or has too many fields.")
        node = resolve(node)
        if not isinstance(node, dict) or "type" not in node:
            raise ValueError("Each response schema node must specify its type.")
        kind = node["type"]
        if not isinstance(kind, str) or kind not in _TYPES:
            raise ValueError("The response schema uses an unsupported type.")
        allowed = {"type", "nullable"} | _ANNOTATIONS
        if kind == "object":
            allowed |= {"properties", "required"}
        if kind == "array":
            allowed.add("items")
        if node.get("writeOnly") is True:
            raise ValueError("The response schema includes write-only properties.")
        if node.keys() - allowed:
            raise ValueError("The response schema uses constraints beyond structural checks.")
        nullable = node.get("nullable", False)
        if not isinstance(nullable, bool):
            raise ValueError("The response schema has invalid nullability.")
        result = {"type": kind}
        if nullable:
            result["nullable"] = True
        if kind == "object":
            properties = node.get("properties", {})
            required = node.get("required", [])
            if (
                not isinstance(properties, dict)
                or not isinstance(required, list)
                or not all(isinstance(key, str) and key in properties for key in required)
                or not all(isinstance(key, str) and len(key) <= 200 for key in properties)
            ):
                raise ValueError("The response schema has invalid object properties.")
            result["properties"] = {key: visit(child, depth + 1) for key, child in properties.items()}
            result["required"] = required
        if kind == "array":
            result["items"] = visit(node.get("items"), depth + 1)
        return result

    return visit(schema, 0)
