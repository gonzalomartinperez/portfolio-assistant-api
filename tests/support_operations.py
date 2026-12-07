"""Shared operational-snapshot fixtures for the private operations tests."""

OPS_KEY = "fixture-only-operational-token-0000"


def example():
    return {
        "schema_version": 1,
        "observed_at": "2026-10-12T12:00:00+00:00",
        "api_commit": "a" * 40,
        "availability": "ready",
        "knowledge": {
            "state": "fresh",
            "source_commit": "b" * 40,
            "corpus_version": "fixture-v1",
            "indexed_at": "2026-10-12T11:00:00+00:00",
        },
        "executions": {
            "total": 3,
            "completed": 1,
            "cancelled": 1,
            "failed": 1,
            "first_token_p50_ms": 100.0,
            "first_token_p95_ms": 200.0,
        },
        "usage": {
            "input_tokens": 100,
            "output_tokens": 20,
            "settled_usd": 0.01,
            "reserved_usd": 0.05,
            "budget_usd": 10.0,
            "pricing_revision": "configured-fixture",
        },
        "traces": [
            {
                "id": "c" * 32,
                "started_at": "2026-10-12T12:00:00+00:00",
                "outcome": "completed",
                "duration_ms": 200.0,
                "stages": [{"name": "generation", "duration_ms": 150.0}],
            }
        ],
    }
