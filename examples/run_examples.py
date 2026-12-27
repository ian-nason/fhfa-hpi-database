#!/usr/bin/env python3
"""Run the example SQL files and compare them with results.json.

  python examples/run_examples.py                     # both files, all threads
  python examples/run_examples.py --threads 1 acs_county_universe
  python examples/run_examples.py --out results.json  # write results instead

Each file runs in its own DuckDB session and attaches its own inputs from
Hugging Face at fixed revisions. To use local copies of those same files:

  python examples/run_examples.py --fhfa fhfa_hpi.duckdb \
      --acs census_acs5.duckdb --hmda hmda.duckdb

Only duckdb is required.
"""
import argparse
import json
import re
from decimal import Decimal
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent
EXPECTED = HERE / "results.json"
NAMES = ("acs_county_universe", "hmda_purchase_linkage")
ALIASES = {"fhfa": "db", "acs": "acs", "hmda": "hmda"}


def localize(sql, paths):
    """Point an ATTACH already in the file at a local copy; never add a second one."""
    for option, path in paths.items():
        pattern = rf"^ATTACH '[^']+' AS {ALIASES[option]} \(READ_ONLY\);"
        if path and re.search(pattern, sql, re.M):
            quoted = str(path).replace("'", "''")
            sql = re.sub(pattern, lambda m: f"ATTACH '{quoted}' AS {ALIASES[option]} (READ_ONLY);",
                         sql, flags=re.M)
    return sql


def run_sql(sql, threads=None):
    """Result sets of every SELECT in sql, from one fresh session."""
    con = duckdb.connect(config={"threads": threads} if threads else {})
    out = []
    for stmt in con.extract_statements(sql):
        cur = con.execute(stmt)
        if stmt.type == duckdb.StatementType.SELECT:
            out.append({"columns": [d[0] for d in cur.description],
                        "rows": [[str(v) if isinstance(v, Decimal) else v for v in r]
                                 for r in cur.fetchall()]})
    con.close()
    return out


def same(a, b):
    """Exact comparison, except 1e-12 between floating-point values."""
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= 1e-12
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(same, a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def check_totals(name, results):
    """The denominators must close, whatever the expected file says."""
    if name == "acs_county_universe":
        found, total = results[0]["rows"][0]
        assert found == total, results[0]
    else:
        total = results[0]["rows"][0][0]
        assert sum(r[1] for r in results[1]["rows"]) == total, results[1]
        included = results[1]["rows"][-1][1]
        assert sum(r[4] for r in results[2]["rows"]) == included, results[2]


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", metavar="example", help=", ".join(NAMES))
    for option in ALIASES:
        ap.add_argument(f"--{option}", help="local copy of this input")
    ap.add_argument("--threads", type=int)
    ap.add_argument("--out", help="write results here instead of comparing")
    args = ap.parse_args()
    paths = {k: getattr(args, k) for k in ALIASES}
    expected, results, failed = json.loads(EXPECTED.read_text()), {}, []
    for name in args.names or NAMES:
        sql = localize((HERE / f"{name}.sql").read_text(), paths)
        got = results[name] = run_sql(sql, args.threads)
        check_totals(name, got)
        ok = same(got, expected[name])
        print(f"{name}: {len(got)} result sets, {'match' if ok else 'DIFFERENT'}")
        if not ok:
            failed.append(name)
    if args.out:
        Path(args.out).write_text(json.dumps(results, indent=1, ensure_ascii=False) + "\n")
        return 0
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
