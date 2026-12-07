import json
from pathlib import Path
from typing import TYPE_CHECKING

from scripts import render_api_reference

if TYPE_CHECKING:
    import pytest

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = ROOT / "contracts/openapi.json"
REFERENCE = ROOT / "docs/reference/api-reference.md"
HTTP_METHODS = {"get", "put", "post", "delete", "options", "head", "patch", "trace"}


def load_contract() -> dict:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_committed_reference_matches_fresh_render() -> None:
    assert REFERENCE.read_bytes() == render_api_reference.render(load_contract()).encode("utf-8")


def test_rendering_twice_is_byte_identical() -> None:
    document = load_contract()
    first = render_api_reference.render(document).encode("utf-8")
    second = render_api_reference.render(document).encode("utf-8")

    assert first == second
    assert b"\r" not in first
    assert first.endswith(b"\n")
    assert not first.endswith(b"\n\n")


def test_every_operation_appears_with_its_id() -> None:
    document = load_contract()
    markdown = render_api_reference.render(document)
    sections = {
        heading: body
        for heading, _, body in (section.partition("\n") for section in markdown.split("\n### "))
    }

    for path, path_item in document["paths"].items():
        for method, operation in path_item.items():
            if method in HTTP_METHODS:
                body = sections[f"`{method.upper()} {path}`"]
                assert f"**Operation ID** `{operation['operationId']}`" in body.splitlines()


def test_every_component_schema_appears_under_schemas() -> None:
    document = load_contract()
    markdown = render_api_reference.render(document)
    schema_lines = markdown.split("\n## Schemas\n", 1)[1].splitlines()

    for name in document["components"]["schemas"]:
        assert f"### `{name}`" in schema_lines


def test_synthetic_schema_rendering() -> None:
    document = {
        "info": {"version": "0.1.0"},
        "paths": {
            "/pets": {
                "parameters": [
                    {
                        "name": "limit",
                        "in": "query",
                        "schema": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50},
                    }
                ],
                "get": {
                    "summary": "List pets",
                    "parameters": [
                        {"$ref": "#/components/parameters/Tenant~1ID"},
                        {"$ref": "#/components/parameters/Missing"},
                    ],
                    "requestBody": {"$ref": "#/components/requestBodies/PetFilter"},
                    "responses": {
                        "200": {"$ref": "#/components/responses/Pets"},
                        "404": {"$ref": "#/components/responses/Missing"},
                    },
                },
            }
        },
        "components": {
            "parameters": {
                "Tenant/ID": {
                    "name": "X-Tenant-ID",
                    "in": "header",
                    "required": True,
                    "schema": {"type": "string", "format": "uuid"},
                }
            },
            "requestBodies": {
                "PetFilter": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "allOf": [
                                    {"$ref": "#/components/schemas/Pet"},
                                    {"properties": {"name": {"type": "string"}}},
                                ]
                            }
                        }
                    },
                }
            },
            "responses": {
                "Pets": {
                    "description": "Pets",
                    "content": {
                        "application/json": {"schema": {"$ref": "#/components/schemas/PetPage"}}
                    },
                }
            },
            "schemas": {
                "PetPage": {
                    "additionalProperties": False,
                    "required": ["pets"],
                    "properties": {
                        "pets": {
                            "type": "array",
                            "items": {"$ref": "#/components/schemas/Pet"},
                            "description": "Available pets",
                        },
                        "cursor": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                    },
                },
                "Pet": {
                    "properties": {
                        "kind": {"type": "string", "enum": ["dog", "cat"]},
                        "version": {"type": "integer", "const": 1},
                        "created_at": {"type": "string", "format": "date-time"},
                    },
                    "required": ["version"],
                },
                "NamedPet": {
                    "allOf": [
                        {"$ref": "#/components/schemas/Pet"},
                        {
                            "properties": {
                                "name": {
                                    "type": "string",
                                    "minLength": 1,
                                    "maxLength": 50,
                                    "pattern": "^[A-Z]",
                                }
                            },
                            "required": ["name"],
                        },
                    ],
                    "properties": {
                        "tag": {"oneOf": [{"type": "string"}, {"type": "integer"}]},
                    },
                },
            },
        },
    }

    markdown = render_api_reference.render(document)
    sections = {
        heading: body.splitlines()
        for heading, _, body in (section.partition("\n") for section in markdown.split("\n### "))
    }

    operation = sections["`GET /pets`"]
    assert "**Operation ID** —" in operation
    assert (
        "| `limit` | query | No | `integer` | — | Default `10` | Minimum `1`, maximum `50` |"
        in operation
    )
    assert "| `X-Tenant-ID` | header | Yes | `string (uuid)` | — | — | — |" in operation
    assert "Required. `application/json` (`Pet & object`)" in operation
    assert "| `200` | Pets | `application/json` (`PetPage`) |" in operation
    assert "| `404` | — | — |" in operation

    page = sections["`PetPage`"]
    assert "| `pets` | `array<Pet>` | Yes | Available pets | — | — | — |" in page
    assert r"| `cursor` | `string \| null` | No | — | — | — | — |" in page
    assert page[-1] == "No additional properties."

    pet = sections["`Pet`"]
    assert '| `kind` | `string` | No | — | Allowed values are `"dog"`, `"cat"` | — | — |' in pet
    version = "| `version` | `integer` | Yes | — | Constant value `1` | — | — |"
    assert version in pet
    assert "| `created_at` | `string (date-time)` | No | — | — | — | — |" in pet

    named_pet = sections["`NamedPet`"]
    assert version in named_pet
    assert (
        '| `name` | `string` | Yes | — | — | — | Min length `1`, max length `50`, pattern `"^[A-Z]"` |'
        in named_pet
    )
    assert r"| `tag` | `string \| integer` | No | — | — | — | — |" in named_pet


def test_check_reports_drift_for_altered_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    output = tmp_path / "reference.md"
    args = ["--output", str(output)]
    assert render_api_reference.main(args) == 0
    assert render_api_reference.main([*args, "--check"]) == 0
    altered = output.read_bytes() + b"\nChanged\n"
    output.write_bytes(altered)

    assert render_api_reference.main([*args, "--check"]) == 1
    assert output.read_bytes() == altered
    assert capsys.readouterr().out.splitlines() == [
        "API reference is out of date. Regenerate with `python -m scripts.render_api_reference`."
    ]
