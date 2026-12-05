"""Gate the complete scanner report without hiding unresolved OS findings."""

import argparse
import json
import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError


class Vulnerability(BaseModel):
    """Vulnerability entry from a scanner report."""

    vulnerability_id: str = Field(alias="VulnerabilityID", min_length=1)
    package: str = Field(default="", alias="PkgName")
    installed_version: str = Field(default="", alias="InstalledVersion")
    severity: Literal["UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"] = Field(alias="Severity")
    fixed_version: str = Field(default="", alias="FixedVersion")


class Result(BaseModel):
    """Scan result for one target class in a scanner report."""

    category: str = Field(alias="Class")
    vulnerabilities: list[Vulnerability] = Field(default_factory=list, alias="Vulnerabilities")


class Metadata(BaseModel):
    """Image metadata from a scanner report."""

    image_id: str = Field(alias="ImageID", pattern=r"^sha256:[0-9a-f]{64}$")


class Report(BaseModel):
    """Strictly validated container image scanner report."""

    schema_version: Literal[2] = Field(alias="SchemaVersion")
    artifact_type: Literal["container_image"] = Field(alias="ArtifactType")
    metadata: Metadata = Field(alias="Metadata")
    results: list[Result] = Field(alias="Results", min_length=1)


def blocking_findings(raw: str) -> list[str]:
    """Return a description of each blocking vulnerability in a scanner report."""
    report = Report.model_validate_json(raw, strict=True)
    return [
        f"{item.severity} {item.package} {item.installed_version} -> "
        f"{item.fixed_version} {item.vulnerability_id}"
        for result in report.results
        for item in result.vulnerabilities
        if item.severity == "CRITICAL" or (item.severity == "HIGH" and item.fixed_version.strip())
    ]


def evaluate(raw: str, image_id: str) -> dict[str, int]:
    """Validate a scanner report against the tested image and summarize its findings."""
    report = Report.model_validate_json(raw, strict=True)
    if report.metadata.image_id != image_id:
        raise ValueError("Scanner report does not match the tested image")
    if not any(result.category == "os-pkgs" for result in report.results):
        raise ValueError("Scanner report omits the operating system")
    findings = [item for result in report.results for item in result.vulnerabilities]
    return {
        "critical": sum(item.severity == "CRITICAL" for item in findings),
        "fixable_critical": sum(
            item.severity == "CRITICAL" and bool(item.fixed_version.strip()) for item in findings
        ),
        "fixable_high": sum(
            item.severity == "HIGH" and bool(item.fixed_version.strip()) for item in findings
        ),
        "unresolved_high": sum(
            item.severity == "HIGH" and not item.fixed_version.strip() for item in findings
        ),
        "total": len(findings),
    }


def main() -> None:
    """Evaluate the scanner report for an image and report the result."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", required=True, type=Path)
    parser.add_argument("--image-id", required=True)
    args = parser.parse_args()
    try:
        summary = evaluate(args.report.read_text(), args.image_id)
    except OSError, ValueError, ValidationError:
        raise SystemExit("Image security report is missing, invalid or mismatched") from None
    print(json.dumps(summary, sort_keys=True))
    if summary["critical"] or summary["fixable_high"]:
        print(*blocking_findings(args.report.read_text()), sep="\n", file=sys.stderr)
        raise SystemExit("Image contains critical or fixable high vulnerabilities")


if __name__ == "__main__":
    main()
