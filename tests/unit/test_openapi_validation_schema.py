"""The OpenAPI document describes the 422 body clients actually receive."""

import json

from portfolio_assistant.main import app


def test_422_uses_the_problem_body_not_the_framework_default():
    schema = app.openapi()
    assert "HTTPValidationError" not in json.dumps(schema)
    assert "ValidationError" not in schema["components"]["schemas"]
    seen = 0
    for operations in schema["paths"].values():
        for operation in operations.values():
            documented = operation.get("responses", {}).get("422")
            if documented:
                seen += 1
                for media in ("application/json", "application/problem+json"):
                    assert documented["content"][media]["schema"] == {
                        "$ref": "#/components/schemas/ErrorBody"
                    }
    assert seen > 0
