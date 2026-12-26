#!/usr/bin/env python3
"""Publish data/fhfa_hpi.duckdb to Nason/fhfa-hpi-database (registry id: fhfa-hpi).

Uses datapond-build ``publish_release``: fail-closed physical inventory and
dataset-id gates, both-reader (Python + R duckdb) checks on the exact file
before upload, data + dictionary + release manifest in one commit, card
pinned to that immutable revision, every uploaded file content-verified at
the final revision.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, "/home/inason/datapond-maintenance/datapond-build/src")
import datapond_build.publish as pub  # noqa: E402


def main() -> int:
    here = Path(__file__).resolve().parent
    spec = pub.load_card_spec(here / "card.yaml")
    source_manifest = json.loads((here / "evidence" / "source-manifest.json").read_text())
    build_receipt = json.loads((here / "evidence" / "build-receipt.json").read_text())
    result = pub.publish_release(
        here / "data" / "fhfa_hpi.duckdb", spec,
        dictionary_path=here / "DICTIONARY.md",
        dataset_id="fhfa-hpi",
        sources=source_manifest,
        coverage=source_manifest["coverage"],
        build=build_receipt,
        changelog_path=here / "CHANGELOG.md",
        manifest_out=here / "evidence" / "release-manifest.json",
    )
    print(f"verified revision: {result.revision}")
    print(f"data revision:     {result.data_revision}")
    print(f"attach url:        {result.attach_url}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
