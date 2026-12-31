"""Offline crosswalk for the public development cases and their source records."""

from __future__ import annotations

from pathlib import Path

from ..fieldchecks import hermes, openclaw
from ..incidents import snapshot, study
from ..lab.catalog import hash_value
from ..lab.guest import canonical, parse
from . import events, reuse, software

INDEX = Path("studies/casebook/index.json")
RECEIPT = "ec61674a6a2aff651b309779d8fbe99413adf605b1807500db7aa880a4481eb6"


def build() -> dict:
    """Resolve only public repository records, without downloading or executing upstream code."""
    changes, totals, design, later = events.inventory()
    packages, shared = software.packages()
    formats = software.formats()
    return {
        "schema": "upkeepbench.casebook/1",
        "applies_to_all_entries": {
            "public": True,
            "used_for_development": True,
            "blind_eligible": False,
            "real_user_outcomes": None,
            "independent_review": None,
            "independent_replication": None,
            "original_software_documentation_and_synthetic_fixtures": "Apache-2.0",
            "third_party_terms": "Check each upstream source separately.",
            "upstream_redistribution_permission": None,
            "license_record": "docs/STUDIES.md#license-and-provenance",
            "review_criteria": "CONTRIBUTING.md#a-historical-regression",
        },
        "receipts": {
            "historical": study.RECEIPT,
            "snapshot": snapshot.RECEIPT,
            "openclaw": {
                "observations": openclaw.RECEIPT,
                "source_lock": "studies/fieldchecks/openclaw/sources.json",
            },
            "hermes": {
                "observations": hermes.RECEIPT,
                "source_lock": "studies/fieldchecks/hermes/manifest.json",
            },
        },
        "counts": {
            "component_changes": totals,
            "package_version_pairs": len(packages),
            "standards_based_fixtures": len(formats),
        },
        "evidence_types": {
            "component_changes": {
                "unit": "repository and repair commit",
                "observed": "component output on authored inputs",
                "expected": "authored state and historical symptom",
            },
            "package_version_pairs": {
                "unit": "pair of package releases",
                "observed": "worker output on authored requests",
                "array_order": "versions",
            },
            "standards_based_fixtures": {
                "unit": "authored format generator",
                "expected": "selected rules inferred from specifications",
                "upstream_application_run": False,
            },
        },
        "component_changes": changes,
        "package_version_pairs": packages,
        "standards_based_fixtures": formats,
        "reuse": {
            **reuse.crosswalk(changes, design, later),
            "watch_and_methods": shared,
            "attention_source": "studies/rounds-v0.9/sha256.json",
        },
    }


def audit(path: Path = INDEX) -> dict:
    """Rebuild the crosswalk and require the same canonical record as the supplied index."""
    published = parse(path.read_bytes())
    if hash_value(published) != RECEIPT:
        raise ValueError("casebook index differs from the published receipt")
    actual = build()
    if canonical(actual) != canonical(published):
        raise ValueError("public sources and casebook index disagree")
    return actual
