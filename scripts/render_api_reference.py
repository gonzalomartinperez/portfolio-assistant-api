"""Render the committed OpenAPI document as a browsable Markdown reference."""

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts/openapi.json"
REFERENCE = ROOT / "docs/reference/api-reference.md"
REGENERATE = "python -m scripts.render_api_reference"
HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}
COMPOSITIONS = ("anyOf", "oneOf", "allOf")
CONSTRAINTS = {
    "minLength": "min length",
    "maxLength": "max length",
    "pattern": "pattern",
    "minimum": "minimum",
    "maximum": "maximum",
}
SCHEMA_COLUMNS = ("Allowed values", "Default", "Constraints")


def _object(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def _array(value: object) -> list[object]:
    return value if isinstance(value, list) else []


def _description(item: dict[str, object]) -> str:
    description = item.get("description")
    return description.strip() if isinstance(description, str) else ""


def _reference_name(reference: str) -> str:
    return reference.rsplit("/", 1)[-1].replace("~1", "/").replace("~0", "~")


def _resolve_component(
    entry: dict[str, object], components: dict[str, object], section: str
) -> dict[str, object]:
    reference = entry.get("$ref")
    prefix = f"#/components/{section}/"
    if isinstance(reference, str) and reference.startswith(prefix):
        name = reference.removeprefix(prefix)
        if "/" not in name:
            target = _object(components.get(section)).get(_reference_name(name))
            if isinstance(target, dict):
                return target
    return entry


def _composition_type(keyword: str, variants: list[object]) -> str:
    types = [_schema_type(_object(variant)) for variant in variants]
    if keyword == "allOf":
        return " & ".join(f"({kind})" if " | " in kind else kind for kind in types)
    return " | ".join(types)


def _schema_type(schema: dict[str, object]) -> str:
    reference = schema.get("$ref")
    if isinstance(reference, str):
        return _reference_name(reference)
    for keyword in COMPOSITIONS:
        variants = _array(schema.get(keyword))
        if variants:
            return _composition_type(keyword, variants)
    return _simple_schema_type(schema)


def _simple_schema_type(schema: dict[str, object]) -> str:
    kind = schema.get("type", "object" if "properties" in schema else "any")
    if kind == "array":
        return f"array<{_schema_type(_object(schema.get('items')))}>"
    if isinstance(kind, list):
        return " | ".join(str(member) for member in kind)
    format_name = schema.get("format")
    if isinstance(format_name, str) and format_name:
        return f"{kind} ({format_name})"
    return kind if isinstance(kind, str) else "any"


def _enum_values(schema: dict[str, object]) -> list[str]:
    values = [json.dumps(value, ensure_ascii=False) for value in _array(schema.get("enum"))]
    for keyword in COMPOSITIONS:
        for variant in _array(schema.get(keyword)):
            values.extend(_enum_values(_object(variant)))
    return list(dict.fromkeys(values))


def _allowed_values(schema: dict[str, object]) -> str:
    if "const" in schema:
        return f"Constant value {_literal(schema['const'])}"
    values = ", ".join(f"`{value}`" for value in _enum_values(schema))
    return f"Allowed values are {values}" if values else ""


def _literal(value: object) -> str:
    return f"`{json.dumps(value, ensure_ascii=False)}`"


def _constraint_details(schema: dict[str, object]) -> list[str]:
    details = [
        f"{label} {_literal(schema[keyword])}"
        for keyword, label in CONSTRAINTS.items()
        if keyword in schema
    ]
    for keyword in COMPOSITIONS:
        for variant in _array(schema.get(keyword)):
            member = _object(variant)
            limits = _constraint_details(member)
            if limits and keyword != "allOf":
                limits = [f"`{_schema_type(member)}`: {', '.join(limits)}"]
            details.extend(limits)
    return details


def _schema_details(schema: dict[str, object]) -> tuple[str, str, str]:
    default = f"Default {_literal(schema['default'])}" if "default" in schema else ""
    constraints = ", ".join(_constraint_details(schema))
    return _allowed_values(schema), default, constraints[:1].upper() + constraints[1:]


def _schema_cells(schema: dict[str, object]) -> tuple[str, ...]:
    return tuple(detail or "—" for detail in _schema_details(schema))


def _row(*cells: str) -> str:
    escaped = (" ".join(cell.splitlines()).replace("|", r"\|") for cell in cells)
    return "| " + " | ".join(escaped) + " |"


def _table(columns: tuple[str, ...], rows: list[str]) -> list[str]:
    return [_row(*columns), _row(*("---" for _ in columns)), *rows]


def _media_types(item: dict[str, object]) -> str:
    entries = []
    for media, definition in _object(item.get("content")).items():
        schema = _object(definition).get("schema")
        entries.append(f"`{media}` (`{_schema_type(_object(schema))}`)" if schema else f"`{media}`")
    return ", ".join(entries) or "—"


def _required(required: object) -> str:
    return "Yes" if required else "No"


def _parameters(
    path: dict[str, object], operation: dict[str, object], components: dict[str, object]
) -> list[str]:
    parameters: dict[tuple[str, str], str] = {}
    for entry in _array(path.get("parameters")) + _array(operation.get("parameters")):
        parameter = _resolve_component(_object(entry), components, "parameters")
        name = str(parameter.get("name") or "—")
        location = str(parameter.get("in") or "—")
        if name == location == "—":
            continue
        schema = _object(parameter.get("schema"))
        parameters[name, location] = _row(
            f"`{name}`",
            location,
            _required(parameter.get("required")),
            f"`{_schema_type(schema)}`",
            *_schema_cells(schema),
        )
    if not parameters:
        return []
    return [
        "#### Parameters",
        "",
        *_table(("Name", "In", "Required", "Type", *SCHEMA_COLUMNS), list(parameters.values())),
        "",
    ]


def _responses(operation: dict[str, object], components: dict[str, object]) -> list[str]:
    rows = []
    for status, entry in _object(operation.get("responses")).items():
        response = _resolve_component(_object(entry), components, "responses")
        rows.append(_row(f"`{status}`", _description(response) or "—", _media_types(response)))
    return [
        "#### Responses",
        "",
        *_table(("Status", "Description", "Media types and schemas"), rows),
        "",
    ]


def _operation_lines(
    label: str, path: dict[str, object], operation: dict[str, object], components: dict[str, object]
) -> list[str]:
    operation_id = operation.get("operationId")
    identifier = f"`{operation_id}`" if isinstance(operation_id, str) and operation_id else "—"
    lines = [f"### `{label}`", "", f"**Operation ID** {identifier}", ""]
    if summary := operation.get("summary"):
        lines.extend([f"**Summary** {summary}", ""])
    if description := _description(operation):
        lines.extend([description, ""])
    lines.extend(_parameters(path, operation, components))
    request = _resolve_component(_object(operation.get("requestBody")), components, "requestBodies")
    if request:
        required = "Required. " if request.get("required") is True else ""
        lines.extend(["#### Request body", "", f"{required}{_media_types(request)}", ""])
    lines.extend(_responses(operation, components))
    return lines


def _schema_properties(
    schema: dict[str, object],
    components: dict[str, object],
    seen: frozenset[str] = frozenset(),
) -> tuple[dict[str, object], set[str]]:
    properties: dict[str, object] = {}
    required: set[str] = set()
    members = _array(schema.get("allOf"))
    reference = schema.get("$ref")
    if isinstance(reference, str) and reference not in seen:
        target = _resolve_component(schema, components, "schemas")
        if target is not schema:
            members = [target, *members]
            seen = seen | {reference}
    for member in members:
        member_properties, member_required = _schema_properties(_object(member), components, seen)
        properties.update(member_properties)
        required.update(member_required)
    properties.update(_object(schema.get("properties")))
    required.update(name for name in _array(schema.get("required")) if isinstance(name, str))
    return properties, required


def _schema_lines(name: str, schema: dict[str, object], components: dict[str, object]) -> list[str]:
    lines = [f"### `{name}`", ""]
    for detail in (_description(schema), *_schema_details(schema)):
        if detail:
            lines.extend([detail, ""])
    properties, required = _schema_properties(schema, components)
    rows = []
    for property_name, entry in properties.items():
        prop = _object(entry)
        rows.append(
            _row(
                f"`{property_name}`",
                f"`{_schema_type(prop)}`",
                _required(property_name in required),
                _description(prop) or "—",
                *_schema_cells(prop),
            )
        )
    if rows:
        columns = ("Name", "Type", "Required", "Description", *SCHEMA_COLUMNS)
        lines.extend([*_table(columns, rows), ""])
    else:
        lines.extend([f"**Type** `{_schema_type(schema)}`", ""])
    if schema.get("additionalProperties") is False:
        lines.extend(["No additional properties.", ""])
    return lines


def _toc_entry(label: str) -> str:
    # Match GitHub's heading anchors for API paths and OpenAPI component names.
    anchor = "".join(char for char in label.lower() if char.isalnum() or char in "-_ ")
    return f"  - [`{label}`](#{anchor.replace(' ', '-')})"


def render(document: dict[str, object]) -> str:
    """Render operations and schemas from an OpenAPI document."""
    version = _object(document.get("info")).get("version") or "—"
    components = _object(document.get("components"))
    schemas = _object(components.get("schemas"))
    operations: list[tuple[str, dict[str, object], dict[str, object]]] = []
    for url, entry in _object(document.get("paths")).items():
        path = _object(entry)
        operations.extend(
            (f"{method.upper()} {url}", path, _object(operation))
            for method, operation in path.items()
            if method in HTTP_METHODS
        )

    lines = [
        "# API reference",
        "",
        (
            f"> Generated from `contracts/openapi.json` for API version {version}. "
            f"Regenerate with `{REGENERATE}` and check with `{REGENERATE} --check`."
        ),
        "",
        "## Contents",
        "",
        "- [Operations](#operations)",
        *(_toc_entry(label) for label, _, _ in operations),
        "- [Schemas](#schemas)",
        *(_toc_entry(name) for name in sorted(schemas)),
        "",
        "## Operations",
        "",
    ]
    for label, path, operation in operations:
        lines.extend(_operation_lines(label, path, operation, components))
    lines.extend(["## Schemas", ""])
    for name, schema in sorted(schemas.items()):
        lines.extend(_schema_lines(name, _object(schema), components))
    return "\n".join(lines).replace("\r\n", "\n").replace("\r", "\n").rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    """Write the generated reference or report drift."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the reference for drift.")
    parser.add_argument("--output", type=Path, default=REFERENCE, help="Markdown output path.")
    args = parser.parse_args(argv)
    output: Path = args.output
    document = _object(json.loads(CONTRACT.read_text(encoding="utf-8")))
    expected = render(document).encode("utf-8")
    if args.check:
        if output.is_file() and output.read_bytes() == expected:
            return 0
        print(f"API reference is out of date. Regenerate with `{REGENERATE}`.")
        return 1
    output.write_bytes(expected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
