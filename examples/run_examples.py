#!/usr/bin/env python3
"""Execute the fhfa-hpi examples and write examples/results.json.

By default attaches the PUBLIC pinned artifacts over httpfs. For a local run,
pass hash-verified local copies of the SAME pinned revisions:

  python run_examples.py --fhfa ../data/fhfa_hpi.duckdb \
      --acs /path/census_acs5.duckdb --hmda /path/hmda.duckdb

The SQL files are the documentation of record; this runner splits them on
';' and replays every statement, recording each result set.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from decimal import Decimal
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent

PINS = {
    "acs": "https://huggingface.co/datasets/Nason/census-acs5-database/resolve/51ada103fd8ea080c18f02868df1f1b33d3f9f7c/census_acs5.duckdb",
    "hmda": "https://huggingface.co/datasets/Nason/hmda-database/resolve/80f422b08719c2d21b900fd7d55cbe5da0b9e1e9/hmda.duckdb",
}


def jsonable(v):
    if isinstance(v, Decimal):
        return str(v)
    return v


def run_file(con, path: Path) -> list:
    # strip -- comment lines BEFORE splitting (comments may contain ';')
    sql = re.sub(r"^\s*--.*$", "", path.read_text(), flags=re.M)
    out = []
    for stmt in sql.split(";"):
        body = stmt.strip()
        if not body:
            continue
        cur = con.execute(body)
        cols = [d[0] for d in cur.description]
        rows = [[jsonable(v) for v in r] for r in cur.fetchall()]
        out.append({"columns": cols, "rows": rows})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fhfa", default=str(HERE.parent / "data" / "fhfa_hpi.duckdb"))
    ap.add_argument("--acs", default=PINS["acs"])
    ap.add_argument("--hmda", default=PINS["hmda"])
    ap.add_argument("--out", default=str(HERE / "results.json"))
    args = ap.parse_args()

    con = duckdb.connect()
    con.execute(f"ATTACH '{args.fhfa}' AS db (READ_ONLY)")
    con.execute(f"ATTACH '{args.acs}' AS acs (READ_ONLY)")
    con.execute(f"ATTACH '{args.hmda}' AS hmda (READ_ONLY)")

    results = {
        "run_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "inputs": {"fhfa": args.fhfa, "acs": args.acs, "hmda": args.hmda},
        "pinned_revisions": PINS,
        "acs_county_universe": run_file(con, HERE / "acs_county_universe.sql"),
        "hmda_purchase_linkage": run_file(con, HERE / "hmda_purchase_linkage.sql"),
    }

    # reconciliation gate: exclusion buckets must sum exactly to the total
    recon = results["hmda_purchase_linkage"][1]
    total = sum(r[1] for r in recon["rows"])
    denom = results["hmda_purchase_linkage"][0]["rows"][0][0]
    assert total == denom, (total, denom)
    results["reconciliation"] = {"sum_of_buckets": total, "hmda_total_records": denom, "exact": True}

    # acceptance gate: ACS universe full membership
    a = results["acs_county_universe"][0]["rows"][0]
    assert a[0] == a[1], a

    Path(args.out).write_text(json.dumps(results, indent=1))
    print(f"wrote {args.out}; buckets reconcile to {total:,}; ACS membership {a[0]}/{a[1]}")
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
