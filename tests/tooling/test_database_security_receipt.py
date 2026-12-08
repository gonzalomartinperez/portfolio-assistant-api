"""Full Java inventory and artifact binding are required for vendor receipts."""

import json

import pytest

from scripts.database_security_receipt import receipt

ID = "sha256:" + "a" * 64
REFERENCE = "neo4j:5.26.32-community-trixie@sha256:" + "b" * 64
EXPECTED = {
    "reference": REFERENCE,
    "platform": "linux/amd64",
    "manifest_digest": "sha256:" + "d" * 64,
    "config_digest": ID,
}
SCANNER = {
    "Version": "0.75.0",
    "JavaDB": {"Version": 1, "UpdatedAt": "2026-10-17T01:00:00Z"},
    "VulnerabilityDB": {"Version": 2, "UpdatedAt": "2026-10-17T01:00:00Z"},
}


def report():
    return {
        "SchemaVersion": 2,
        "ArtifactType": "container_image",
        "ArtifactName": REFERENCE,
        "Metadata": {"ImageID": ID, "RepoDigests": ["neo4j@sha256:" + "b" * 64]},
        "CreatedAt": "2026-10-17T00:00:00Z",
        "Results": [
            {
                "Class": "os-pkgs",
                "Vulnerabilities": [
                    {
                        "VulnerabilityID": "CVE-synthetic-header",
                        "PkgName": "linux-libc-dev",
                        "Severity": "CRITICAL",
                        "FixedVersion": "",
                    }
                ],
            },
            {
                "Class": "lang-pkgs",
                "Type": "jar",
                "Packages": [
                    {
                        "Name": "com.fasterxml.jackson.core:jackson-core",
                        "Version": "2.22.3",
                    }
                ],
                "Vulnerabilities": [],
            },
        ],
    }


def test_unfixed_header_remains_visible_and_is_not_production_acceptance():
    result = receipt(json.dumps(report()), ID, REFERENCE, SCANNER, EXPECTED)
    assert result["production_accepted"] is False
    assert result["counts"]["critical"] == 1
    assert result["counts"]["fixable_critical"] == 0
    assert result["jackson_packages"][0]["Version"] == "2.22.3"
    assert result["relevant_findings"][0]["PkgName"] == "linux-libc-dev"


def test_missing_java_os_scanner_or_wrong_image_cannot_produce_release_receipt():
    for mode in ("java", "packages", "os", "image", "scanner"):
        value = report()
        scanner = SCANNER
        identifier = ID
        if mode == "java":
            value["Results"] = value["Results"][:1]
        if mode == "packages":
            value["Results"][1]["Packages"] = []
        if mode == "os":
            value["Results"] = value["Results"][1:]
        if mode == "image":
            identifier = "sha256:" + "c" * 64
        if mode == "scanner":
            scanner = {}
        with pytest.raises(
            ValueError,
            match=r"Java inventory is required|bounded Jackson package inventory required|Scanner report omits the operating system|Scanner report does not match the tested image|missing scanner provenance",
        ):
            receipt(json.dumps(value), identifier, REFERENCE, scanner, EXPECTED)


@pytest.mark.parametrize(
    ("header", "java_severity", "java_fixed", "blocked", "counts"),
    [
        pytest.param(True, None, "", True, (1, 0, 0), id="unfixed-header-critical"),
        pytest.param(False, "CRITICAL", "", True, (1, 0, 0), id="unfixed-java-critical"),
        pytest.param(False, "CRITICAL", "2.22.3", True, (1, 0, 0), id="fixable-critical"),
        pytest.param(True, "HIGH", "2.22.3", True, (1, 1, 0), id="mixed-critical-high"),
        pytest.param(False, "HIGH", "2.22.3", True, (0, 1, 0), id="fixable-high"),
        pytest.param(False, "HIGH", "", False, (0, 0, 1), id="unfixed-high-visible"),
        pytest.param(False, None, "", False, (0, 0, 0), id="no-findings-not-approval"),
    ],
)
def test_cli_vendor_gate_preserves_complete_findings(
    tmp_path, monkeypatch, capsys, header, java_severity, java_fixed, blocked, counts
):
    from scripts.database_security_receipt import main

    monkeypatch.setattr("scripts.database_security_receipt.verify_registry", lambda _: None)

    monkeypatch.setattr(
        "scripts.database_security_receipt.receipt",
        lambda raw, image_id, reference, scanner, expected: receipt(
            raw, image_id, reference, scanner, EXPECTED
        ),
    )

    value = report()
    if not header:
        value["Results"][0]["Vulnerabilities"] = []
    value["Results"][1]["Vulnerabilities"] = (
        [
            {
                "VulnerabilityID": "CVE-synthetic-java",
                "PkgName": "jackson-core",
                "InstalledVersion": "2.22.2",
                "Severity": java_severity,
                "FixedVersion": java_fixed,
            }
        ]
        if java_severity is not None
        else []
    )
    paths = [tmp_path / name for name in ("report.json", "id.txt", "scanner.json")]
    paths[0].write_text(json.dumps(value))
    paths[1].write_text(ID)
    paths[2].write_text(json.dumps(SCANNER))
    monkeypatch.setattr(
        "sys.argv",
        [
            "receipt",
            "--report",
            str(paths[0]),
            "--image-id-file",
            str(paths[1]),
            "--scanner-version",
            str(paths[2]),
            "--reference",
            REFERENCE,
        ],
    )
    if blocked:
        with pytest.raises(SystemExit, match="findings"):
            main()
    else:
        main()
    output = json.loads(capsys.readouterr().out)
    assert output["counts"]["critical"] == counts[0]
    assert output["counts"]["fixable_high"] == counts[1]
    assert output["counts"]["unresolved_high"] == counts[2]
    assert output["production_accepted"] is False


def test_other_artifact_or_relabelled_report_cannot_match_reviewed_descriptor():
    for mode in ("name", "digests", "config", "reference"):
        value = report()
        identifier = ID
        reference = REFERENCE
        if mode == "name":
            value["ArtifactName"] = "other-image@sha256:" + "b" * 64
        if mode == "digests":
            value["Metadata"]["RepoDigests"] = ["neo4j@sha256:" + "c" * 64]
        if mode == "config":
            identifier = "sha256:" + "c" * 64
            value["Metadata"]["ImageID"] = identifier
        if mode == "reference":
            reference = "neo4j:5.26.32-community-trixie@sha256:" + "c" * 64
        with pytest.raises(
            ValueError,
            match=r"vendor image provenance mismatch|vendor manifest chain mismatch|unexpected vendor reference",
        ):
            receipt(json.dumps(value), identifier, reference, SCANNER, EXPECTED)


def test_committed_descriptor_matches_both_tested_service_references():
    from pathlib import Path

    import yaml

    expected = json.loads(Path("deploy/neo4j-image.json").read_text())
    compose = yaml.safe_load(Path("infra/compose/local.yaml").read_text())
    workflow = yaml.safe_load(Path(".github/workflows/ci.yml").read_text())
    assert compose["services"]["neo4j"]["image"] == expected["reference"]
    for job in ("database", "container"):
        assert workflow["jobs"][job]["services"]["neo4j"]["image"] == expected["reference"]


def test_optional_database_dates_are_bounded_and_timezone_aware():
    from scripts.database_security_receipt import database_metadata

    for timestamp in ("x" * 1000, "2026-10-17T00:00:00", None, {}, 17):
        for key in ("UpdatedAt", "NextUpdate", "DownloadedAt"):
            if timestamp is None and key != "UpdatedAt":
                continue
            with pytest.raises(ValueError, match=r"invalid database timestamp"):
                database_metadata(
                    {"Version": 1, "UpdatedAt": "2026-10-17T01:00:00Z", key: timestamp}
                )


def test_registry_chain_checks_actual_content_and_amd64_configuration():
    import hashlib

    from scripts.database_security_receipt import verify_manifest_chain

    manifest = json.dumps({"config": {"digest": ID}}).encode()
    manifest_digest = "sha256:" + hashlib.sha256(manifest).hexdigest()
    index = json.dumps(
        {
            "manifests": [
                {
                    "digest": manifest_digest,
                    "platform": {"architecture": "amd64", "os": "linux"},
                }
            ]
        }
    ).encode()
    expected = {
        "reference": "neo4j:5.26.32-community-trixie@sha256:" + hashlib.sha256(index).hexdigest(),
        "manifest_digest": manifest_digest,
        "config_digest": ID,
    }
    verify_manifest_chain(index, manifest, expected)
    for first, second, descriptor in [
        (index + b" ", manifest, expected),
        (index, manifest + b" ", expected),
        (index, manifest, {**expected, "config_digest": "sha256:" + "c" * 64}),
    ]:
        with pytest.raises(
            ValueError, match=r"vendor manifest checksum mismatch|vendor config chain mismatch"
        ):
            verify_manifest_chain(first, second, descriptor)


def test_large_unfixed_header_inventory_keeps_all_counts_without_unbounded_detail():
    value = report()
    value["Results"][0]["Vulnerabilities"] += [
        {
            "VulnerabilityID": f"CVE-synthetic-{index}",
            "PkgName": "linux-libc-dev",
            "Severity": "LOW",
            "FixedVersion": "",
        }
        for index in range(1000)
    ]
    result = receipt(json.dumps(value), ID, REFERENCE, SCANNER, EXPECTED)
    assert result["counts"]["total"] == 1001
    assert result["counts"]["critical"] == 1
    assert len(result["relevant_findings"]) == 1


def test_vendor_assessment_is_explicit_and_cannot_be_softened():
    from pathlib import Path

    import yaml

    workflow = yaml.safe_load(Path(".github/workflows/ci.yml").read_text())
    triggers = workflow.get("on", workflow.get(True))
    option = triggers["workflow_dispatch"]["inputs"]["verify_vendor_image"]
    assert option["type"] == "boolean"
    assert option["default"] is False
    steps = workflow["jobs"]["container"]["steps"]
    deep = next(step for step in steps if "Deep-scan" in step.get("name", ""))
    assert deep["if"] == "github.event_name == 'workflow_dispatch' && inputs.verify_vendor_image"
    assert not deep.get("continue-on-error", False)
    assert "--ignorefile" in deep["run"]
    assert "--list-all-pkgs" in deep["run"]
    assert "scripts.database_security_receipt" in deep["run"]
    selected = json.loads(Path("deploy/neo4j-image.json").read_text())
    compose = yaml.safe_load(Path("infra/compose/local.yaml").read_text())
    assert selected["reference"] == compose["services"]["neo4j"]["image"]


@pytest.mark.parametrize(
    "failure",
    [
        KeyError("synthetic-private"),
        IndexError("synthetic-private"),
        AttributeError("synthetic-private"),
    ],
)
def test_malformed_registry_descriptor_has_bounded_cli_diagnostics(monkeypatch, capsys, failure):
    import sys

    import scripts.database_security_receipt as module

    def invalid(expected):
        raise failure

    monkeypatch.setattr(module, "verify_registry", invalid)
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "receipt",
            "--report",
            "unused",
            "--image-id-file",
            "unused",
            "--scanner-version",
            "unused",
            "--reference",
            REFERENCE,
        ],
    )
    with pytest.raises(SystemExit) as result:
        module.main()
    assert str(result.value) == "Missing, incomplete or mismatched vendor security receipt"
    assert "synthetic-private" not in capsys.readouterr().out


def build(value=None, *, identifier=ID, reference=REFERENCE, scanner=SCANNER, expected=EXPECTED):
    return receipt(json.dumps(value or report()), identifier, reference, scanner, expected)


def test_the_full_receipt_for_the_reviewed_report_is_stable():
    # Pinned from the code before `receipt` was split into helpers.
    result = build()
    assert result == {
        "reference": REFERENCE,
        "source_descriptor": EXPECTED,
        "image_id": ID,
        "created_at": "2026-10-17T00:00:00Z",
        "scanner": {
            "Version": "0.75.0",
            "VulnerabilityDB": {"Version": 2, "UpdatedAt": "2026-10-17T01:00:00Z"},
            "JavaDB": {"Version": 1, "UpdatedAt": "2026-10-17T01:00:00Z"},
        },
        "jackson_packages": [
            {"Name": "com.fasterxml.jackson.core:jackson-core", "Version": "2.22.3"}
        ],
        "counts": {
            "critical": 1,
            "fixable_critical": 0,
            "fixable_high": 0,
            "unresolved_high": 0,
            "total": 1,
        },
        "relevant_findings": [
            {
                "VulnerabilityID": "CVE-synthetic-header",
                "PkgName": "linux-libc-dev",
                "InstalledVersion": None,
                "FixedVersion": "",
                "Severity": "CRITICAL",
            }
        ],
        "relevant_selection": "Critical or fixable high findings in linux-libc-dev/Jackson; complete severity totals include every package and finding.",
        "production_accepted": False,
        "scope": "Full OS and Java inventory; header findings do not identify the running host kernel.",
    }


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"extra": "x"}, "invalid vendor descriptor"),
        ({"platform": "linux/arm64"}, "invalid vendor descriptor"),
        ({"manifest_digest": "sha256:short"}, "invalid vendor digest"),
        ({"config_digest": "not-a-digest"}, "invalid vendor digest"),
        ({"manifest_digest": 7}, "invalid vendor digest"),
    ],
)
def test_the_vendor_descriptor_must_be_exact(change, message):
    expected = {**EXPECTED, **change}
    if "extra" in change:
        expected = {**EXPECTED, "extra": "x"}
    with pytest.raises(ValueError, match=message):
        build(expected=expected)


@pytest.mark.parametrize(
    "reference",
    [
        "neo4j:4.4.0-community-trixie@sha256:" + "b" * 64,
        "neo4j:5.26.32-community-trixie@sha256:" + "c" * 64,
        "other:5.26.32-community-trixie@sha256:" + "b" * 64,
    ],
)
def test_only_the_descriptor_reference_is_accepted(reference):
    with pytest.raises(ValueError, match="unexpected vendor reference"):
        build(reference=reference)


def test_the_report_must_name_the_reference_and_a_matching_repo_digest():
    value = report()
    value["ArtifactName"] = "neo4j:5.26.32-community-trixie@sha256:" + "c" * 64
    with pytest.raises(ValueError, match="provenance mismatch"):
        build(value)
    for digests in (None, "text", [], ["neo4j@sha256:" + "e" * 64], [7]):
        value = report()
        value["Metadata"]["RepoDigests"] = digests
        with pytest.raises(ValueError, match="manifest chain mismatch"):
            build(value)
    value = report()
    value["Metadata"]["RepoDigests"] = ["docker.io/library/neo4j@" + EXPECTED["manifest_digest"]]
    assert build(value)["image_id"] == ID


@pytest.mark.parametrize(
    "scanner",
    [
        {},
        {**SCANNER, "Version": "0.74.0"},
        {**SCANNER, "JavaDB": None},
        {**SCANNER, "VulnerabilityDB": {}},
    ],
)
def test_scanner_provenance_is_required(scanner):
    with pytest.raises(ValueError, match="missing scanner provenance"):
        build(scanner=scanner)


def test_package_and_finding_inventories_are_bounded():
    value = report()
    value["Results"][1]["Packages"] = [
        {"Name": f"jackson-{index}", "Version": "1"} for index in range(101)
    ]
    with pytest.raises(ValueError, match="bounded Jackson package inventory required"):
        build(value)
    value = report()
    value["Results"][0]["Vulnerabilities"] = [
        {"VulnerabilityID": f"CVE-{index}", "PkgName": "linux-libc-dev", "Severity": "CRITICAL"}
        for index in range(101)
    ]
    with pytest.raises(ValueError, match="unbounded relevant findings"):
        build(value)


def test_only_actionable_findings_of_relevant_packages_are_listed():
    value = report()
    value["Results"][0]["Vulnerabilities"] = [
        {
            "VulnerabilityID": "A",
            "PkgName": "linux-libc-dev",
            "Severity": "HIGH",
            "FixedVersion": " ",
        },
        {
            "VulnerabilityID": "B",
            "PkgName": "linux-libc-dev",
            "Severity": "HIGH",
            "FixedVersion": "1.2",
        },
        {"VulnerabilityID": "C", "PkgName": "openssl", "Severity": "CRITICAL", "FixedVersion": "9"},
        {"VulnerabilityID": "D", "PkgName": "Jackson-Databind", "Severity": "CRITICAL"},
        {
            "VulnerabilityID": "E",
            "PkgName": "linux-libc-dev",
            "Severity": "MEDIUM",
            "FixedVersion": "3",
        },
    ]
    ids = [item["VulnerabilityID"] for item in build(value)["relevant_findings"]]
    assert ids == ["B", "D"]
