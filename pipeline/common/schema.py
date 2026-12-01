"""A deliberately small JSON Schema validator.

The project is stdlib-only (see ``config/project.json``), so this implements exactly the
Draft 2020-12 keywords the project's own schemas use, and nothing else:

    type, enum, const, required, properties, additionalProperties,
    items, prefixItems, minItems, maxItems, minLength, maxLength, minimum, maximum, pattern,
    allOf, oneOf, if/then/else, and $ref to a local ``#/$defs/...`` definition

**Known limits, stated so nobody mistakes this for a complete implementation:**
remote ``$ref``, ``anyOf``, ``format`` assertions, ``patternProperties``,
``dependentSchemas``, ``unevaluatedProperties`` and numeric ``multipleOf`` are NOT evaluated.
If a schema in this project starts using one of them, this module must be extended first —
silently ignoring a keyword would make validation a lie. ``assert_no_unsupported_keywords``
enforces that: it fails loudly rather than passing a schema it cannot fully check.
"""
from __future__ import annotations

import re
from typing import Any

SUPPORTED = {
    "$schema", "$id", "$comment", "title", "description", "type", "enum", "const",
    "required", "properties", "additionalProperties", "items", "prefixItems", "minItems", "maxItems",
    "minLength",
    "maxLength", "minimum", "maximum", "pattern", "format", "allOf", "oneOf", "$ref",
    "if", "then", "else",
}
# Project data carried at a schema's root and read by the code that uses the schema
# (validate_curator_decisions.py); they assert nothing, so they are not keywords to evaluate.
PROJECT_ANNOTATIONS = {"allowed_decisions_by_issue_type", "finalisation_rule"}
# 'format' is accepted but treated as an annotation, per the spec's default behaviour.
NOT_ASSERTED = {"format"}

TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool,
    "number": (int, float), "integer": int, "null": type(None),
}


def assert_no_unsupported_keywords(schema: Any, where: str = "$") -> list[str]:
    """Return the list of keywords this validator would silently ignore."""
    bad: list[str] = []
    if isinstance(schema, dict):
        for k, v in schema.items():
            if (k not in SUPPORTED and k not in PROJECT_ANNOTATIONS
                    and k not in {"properties", "items", "definitions", "$defs"}):
                bad.append(f"{where}.{k}")
            if k == "$ref" and not str(v).startswith("#/$defs/"):
                bad.append(f"{where}.$ref (non-local)")
            if k in {"properties", "$defs", "definitions"} and isinstance(v, dict):
                for pk, pv in v.items():
                    bad += assert_no_unsupported_keywords(pv, f"{where}.{k}.{pk}")
            elif k in {"items", "additionalProperties"} and isinstance(v, dict):
                bad += assert_no_unsupported_keywords(v, f"{where}.{k}")
            elif k in {"if", "then", "else"} and isinstance(v, dict):
                bad += assert_no_unsupported_keywords(v, f"{where}.{k}")
            elif k == "prefixItems" and isinstance(v, list):
                for i, sub_schema in enumerate(v):
                    bad += assert_no_unsupported_keywords(sub_schema, f"{where}.{k}[{i}]")
            elif k in {"allOf", "oneOf"} and isinstance(v, list):
                for i, sub_schema in enumerate(v):
                    bad += assert_no_unsupported_keywords(sub_schema, f"{where}.{k}[{i}]")
    return bad


def _type_ok(value: Any, want: str) -> bool:
    if want == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if want == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if want == "boolean":
        return isinstance(value, bool)
    return isinstance(value, TYPES[want])


def validate(instance: Any, schema: dict, path: str = "$", root: dict | None = None) -> list[str]:
    """Return a list of human-readable errors; empty means valid."""
    err: list[str] = []
    if not isinstance(schema, dict):
        return err
    root = schema if root is None else root

    if "$ref" in schema:
        ref = schema["$ref"]
        if not ref.startswith("#/$defs/"):
            return [f"{path}: cannot resolve non-local $ref {ref!r}"]
        target = root.get("$defs", {}).get(ref[len("#/$defs/"):])
        if target is None:
            return [f"{path}: unresolved $ref {ref!r}"]
        err += validate(instance, target, path, root)
    for i, sub_schema in enumerate(schema.get("allOf", [])):
        err += validate(instance, sub_schema, f"{path}<allOf[{i}]>", root)
    if "if" in schema:
        branch = "then" if not validate(instance, schema["if"], path, root) else "else"
        if branch in schema:
            err += validate(instance, schema[branch], f"{path}<{branch}>", root)
    if "oneOf" in schema:
        passing = [i for i, sub_schema in enumerate(schema["oneOf"])
                   if not validate(instance, sub_schema, path, root)]
        if len(passing) != 1:
            err.append(f"{path}: must match exactly one oneOf branch, matched {passing}")

    if "const" in schema and instance != schema["const"]:
        err.append(f"{path}: expected const {schema['const']!r}, got {instance!r}")
    if "enum" in schema and instance not in schema["enum"]:
        err.append(f"{path}: {instance!r} not in enum {schema['enum']}")

    if "type" in schema:
        want = schema["type"]
        wants = [want] if isinstance(want, str) else list(want)
        if not any(_type_ok(instance, w) for w in wants):
            err.append(f"{path}: expected type {want}, got {type(instance).__name__}")
            return err                       # further checks would be noise

    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            err.append(f"{path}: shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(instance) > schema["maxLength"]:
            err.append(f"{path}: longer than maxLength {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], instance):
            err.append(f"{path}: {instance!r} does not match {schema['pattern']!r}")

    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            err.append(f"{path}: {instance} below minimum {schema['minimum']}")
        if "maximum" in schema and instance > schema["maximum"]:
            err.append(f"{path}: {instance} above maximum {schema['maximum']}")

    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            err.append(f"{path}: {len(instance)} items, minItems {schema['minItems']}")
        if "maxItems" in schema and len(instance) > schema["maxItems"]:
            err.append(f"{path}: {len(instance)} items, maxItems {schema['maxItems']}")
        # Positional schemas for a tuple-shaped array; "items" then applies to what follows them.
        prefix = schema.get("prefixItems") or []
        for i, sub in enumerate(prefix):
            if i < len(instance):
                err += validate(instance[i], sub, f"{path}[{i}]", root)
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for i, item in enumerate(instance):
                if i < len(prefix):
                    continue
                err += validate(item, item_schema, f"{path}[{i}]", root)

    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                err.append(f"{path}: missing required property {key!r}")
        props = schema.get("properties", {})
        for key, sub in props.items():
            if key in instance:
                err += validate(instance[key], sub, f"{path}.{key}", root)
        ap = schema.get("additionalProperties", True)
        extra = [k for k in instance if k not in props]
        if ap is False and extra:
            err.append(f"{path}: unexpected properties {sorted(extra)}")
        elif isinstance(ap, dict):
            for key in extra:
                err += validate(instance[key], ap, f"{path}.{key}", root)
    return err
