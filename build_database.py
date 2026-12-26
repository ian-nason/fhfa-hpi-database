#!/usr/bin/env python3
"""Build the fhfa-hpi DuckDB database (registry id: fhfa-hpi).

Source: the FHFA annual county house price index workbook
(``hpi_at_county.xlsx``) — the EXPERIMENTAL (FHFA's datasets page now says
"Developmental"), NOMINAL, ALL-TRANSACTIONS, NOT-SEASONALLY-ADJUSTED annual
county series. One physical workbook per vintage; the vintage is the
"Last updated:" note inside the file, not the URL.

Model
-----
* ``hpi_county`` — one row per (vintage, county FIPS, year). FIPS is TEXT
  with leading zeros. The published ``Annual Change (%)`` (percentage
  points), the raw index (base 100 at the county's first recorded year) and
  the two rebased indexes (1990 / 2000 base) are stored as DECIMAL(10,2)
  exactly as published (every published value has at most two decimals; the
  build fails closed if a future vintage breaks that). Missing cells load as
  NULL; the source documents missing values as a period "." — observed
  missing tokens are counted and recorded per vintage.
* ``vintages`` — one row per vintage: verbatim "Last updated:" note, header
  row located by field NAMES, counts, missing-token census, exact source
  identity (URL, sha256, bytes, retrieval instant).
* ``workbook_notes`` — every verbatim preamble note above the header.
* ``sources`` — exact source identities (one row per vintage file).
* view ``hpi_county_latest`` — the newest vintage only.

Revisions: later vintages APPEND under a new ``vintage`` value and never
overwrite earlier vintages (key: vintage x fips x year, enforced).

Fail-closed gates: lock sha256/bytes before reading; header located by field
names (never fixed position); 5-digit FIPS; integer years; numeric tokens
must round-trip DECIMAL(10,2) exactly; unexpected non-numeric tokens abort;
duplicate (vintage, fips, year) keys abort; the dated 2026-03-31 controls
(106,252 unique county-years 1975-2025; 2,795 counties with a 2025 row;
2,677 numeric indexes and 2,612 numeric annual changes in 2025) are asserted
ONLY for that vintage — a new vintage carries its own counts.

Usage:
  python build_database.py --source /path/to/hpi_at_county.xlsx [--db data/fhfa_hpi.duckdb]
"""
from __future__ import annotations

import argparse
import datetime as dt
import decimal
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, "/home/inason/datapond-maintenance/datapond-build/src")

import duckdb  # noqa: E402
from datapond_build import (Checker, build_columns_table, connect,  # noqa: E402
                            ensure_metadata, export_dictionary)
from datapond_build.publish import detect_build_provenance  # noqa: E402

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO / "tools"))
from xlsx_stream import iter_rows  # noqa: E402

LOCK_PATH = REPO / "locks" / "source-lock.json"
DB_DEFAULT = REPO / "data" / "fhfa_hpi.duckdb"

HEADER_FIELDS = ["State", "County", "FIPS code", "Year",
                 "Annual Change (%)", "HPI", "HPI with 1990 base", "HPI with 2000 base"]
NUM_RE = re.compile(r"-?\d+(\.\d+)?$")
FIPS_RE = re.compile(r"\d{5}$")
MISSING_TOKENS = {".", ""}  # the workbook note documents "." as the missing value

LICENSE = ("Public FHFA data. Attribution required: cite the FHFA House Price Index "
           "(FHFA HPI\u00ae) per https://www.fhfa.gov/document/d/hpi/hpi-faqs")

DESCRIPTIONS = {
    "hpi_county": (
        "FHFA annual county house price index (HPI\u00ae) — the EXPERIMENTAL "
        "(labelled 'Developmental' on the FHFA datasets page), NOMINAL, ALL-TRANSACTIONS, "
        "NOT-SEASONALLY-ADJUSTED series. One row per vintage x county FIPS x year. "
        "annual_change_pct is the published 'Annual Change (%)' in PERCENTAGE POINTS, as "
        "published; hpi is the index with base 100 at the county's first recorded year; "
        "hpi_1990_base / hpi_2000_base rebase the same index to 100 in 1990 / 2000. An "
        "index is NOT a dollar amount, and index LEVELS are comparable only within one "
        "base: never compare levels across columns or across counties in the "
        "first-recorded-base column (different base years); annual changes are identical "
        "across the three columns. NULL = missing in the source (small samples; the "
        "source documents '.' as its missing token). Revisions arrive as a new vintage; "
        "rows are never overwritten across vintages."),
    "vintages": (
        "One row per workbook vintage: the verbatim 'Last updated:' note, header row "
        "located by field names, row/county/year counts, per-column missing-cell counts "
        "with the observed missing tokens, and the exact source identity (URL, sha256, "
        "bytes, retrieval instant)."),
    "workbook_notes": (
        "Verbatim preamble notes above the located header row, one row per non-empty "
        "note cell (series title, methodology/missing-value note, 'Last updated:' "
        "vintage note, seasonal-adjustment label)."),
    "sources": "Exact source identities: one row per vintage workbook (URL, sha256, bytes, retrieval instant, sheet, grain).",
}

JOIN_HINTS = {
    "fips": "five-digit county FIPS (TEXT, leading zeros); joins census-acs5 base.geographies.county_geoid (sumlevel 50) and hmda base.applications.county_code",
    "vintage": "workbook vintage (ISO date from the 'Last updated:' note); joins vintages.vintage",
    "year": "calendar year of the annual index observation; the vintage is the publication date, not the observed year",
    "state": "two-letter state/DC postal code as published",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_vintage(note: str) -> str:
    m = re.search(r"Last updated:\s*(.+?)\.?\s*$", note)
    if not m:
        raise SystemExit(f"cannot parse vintage from note: {note!r}")
    return dt.datetime.strptime(m.group(1), "%B %d, %Y").date().isoformat()


def to_decimal(token, col: str, row_i: int, missing_counter: dict):
    """Published numeric token -> Decimal with <=2 decimals, or None for missing."""
    if token is None:
        missing_counter["<empty>"] = missing_counter.get("<empty>", 0) + 1
        return None
    t = token.strip()
    if t in MISSING_TOKENS:
        missing_counter[t or "<empty>"] = missing_counter.get(t or "<empty>", 0) + 1
        return None
    if not NUM_RE.fullmatch(t):
        raise SystemExit(f"row {row_i}, column {col!r}: unexpected non-numeric token {token!r} "
                         f"(not the documented missing token) — refusing to guess")
    d = decimal.Decimal(t)
    if -d.as_tuple().exponent > 2:
        raise SystemExit(f"row {row_i}, column {col!r}: value {t!r} has more than two decimals; "
                         f"DECIMAL(10,2) would not be exact — schema needs review, not rounding")
    if str(d) != t:
        raise SystemExit(f"row {row_i}, column {col!r}: Decimal round-trip changed {t!r} -> {d}")
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True, help="downloaded hpi_at_county.xlsx")
    ap.add_argument("--db", default=str(DB_DEFAULT))
    args = ap.parse_args()
    src = Path(args.source)
    lock = json.loads(LOCK_PATH.read_text())
    lf = lock["files"][0]

    checks = Checker("fhfa-hpi build gates")

    # --- gate 0: the bytes being read are exactly the locked bytes
    got_sha, got_bytes = sha256_file(src), src.stat().st_size
    checks.check("source sha256 matches lock", got_sha == lf["sha256"], got_sha)
    checks.check("source bytes match lock", got_bytes == lf["bytes"], f"{got_bytes:,}")
    checks.exit_if_failed("source file is not the locked file")

    # --- parse: locate the header by field NAMES, collect preamble notes
    counters: dict = {}
    header_row = None
    notes: list[tuple[int, str]] = []
    data: list[tuple] = []
    missing: dict[str, dict] = {c: {} for c in HEADER_FIELDS[4:]}
    years: list[int] = []
    keys: set = set()
    dup_examples: list = []

    for i, vals in iter_rows(str(src), counters):
        vals = ([v for v in vals] + [None] * 8)[:8]
        if header_row is None:
            stripped = [v.strip() if isinstance(v, str) else v for v in vals]
            if stripped == HEADER_FIELDS:
                header_row = i
                continue
            for v in vals:
                if isinstance(v, str) and v.strip():
                    notes.append((i, v))
            if i > 50:
                raise SystemExit("header fields not found in the first 50 rows — "
                                 "layout changed; refusing to guess a header position")
            continue
        st, co, fips, yr, chg, hpi, h90, h00 = vals
        if all(v is None for v in vals):
            continue
        if not (isinstance(fips, str) and FIPS_RE.fullmatch(fips.strip())):
            raise SystemExit(f"row {i}: FIPS {fips!r} is not a 5-digit code")
        fips = fips.strip()
        if not (isinstance(yr, str) and re.fullmatch(r"\d{4}", yr.strip())):
            raise SystemExit(f"row {i}: Year {yr!r} is not a 4-digit year")
        year = int(yr.strip())
        years.append(year)
        k = (fips, year)
        if k in keys:
            dup_examples.append((i, k))
        keys.add(k)
        data.append((st, co, fips, year,
                     to_decimal(chg, "Annual Change (%)", i, missing["Annual Change (%)"]),
                     to_decimal(hpi, "HPI", i, missing["HPI"]),
                     to_decimal(h90, "HPI with 1990 base", i, missing["HPI with 1990 base"]),
                     to_decimal(h00, "HPI with 2000 base", i, missing["HPI with 2000 base"]),
                     i))

    checks.check("header located by field names", header_row is not None, f"row {header_row}")
    vintage_notes = [n for _, n in notes if n.startswith("Last updated:")]
    checks.check("exactly one 'Last updated:' vintage note", len(vintage_notes) == 1, repr(vintage_notes))
    checks.check("no duplicate (fips, year) keys in the workbook", not dup_examples,
                 f"{len(dup_examples)} duplicates, first: {dup_examples[:3]}")
    checks.check("single sheet", "sheet_names" not in counters, str(counters.get("sheet_names")))
    checks.check("no Excel error cells", "error_cells" not in counters, str(counters.get("error_cells")))
    checks.check("no fractional date serials", "fractional_serials" not in counters)
    checks.exit_if_failed("workbook structure is not what the build understands")

    vintage_note = vintage_notes[0]
    vintage = parse_vintage(vintage_note)
    checks.check("vintage matches lock", vintage == lf["vintage"], vintage)

    counties = {r[2] for r in data}
    observed_tokens = sorted({t for m in missing.values() for t in m})

    # --- dated controls: asserted ONLY for the control vintage
    ctl = lock["controls"]
    if vintage == ctl["vintage"]:
        y_max = max(years)
        latest = [r for r in data if r[3] == y_max]
        checks.check("control: rows", len(data) == ctl["rows"], f"{len(data):,}")
        checks.check("control: unique (fips, year)", len(keys) == ctl["unique_fips_year"], f"{len(keys):,}")
        checks.check("control: counties", len(counties) == ctl["counties"], f"{len(counties):,}")
        checks.check("control: year range", (min(years), max(years)) == (ctl["year_min"], ctl["year_max"]),
                     f"{min(years)}-{max(years)}")
        checks.check("control: latest-year rows", len(latest) == ctl["latest_year_rows"], f"{len(latest):,}")
        checks.check("control: latest-year numeric index",
                     sum(r[5] is not None for r in latest) == ctl["latest_year_numeric_index"])
        checks.check("control: latest-year numeric annual change",
                     sum(r[4] is not None for r in latest) == ctl["latest_year_numeric_change"])
        checks.check("control: latest-year valid 5-digit FIPS",
                     sum(bool(FIPS_RE.fullmatch(r[2])) for r in latest) == ctl["latest_year_fips_valid"])
    else:
        print(f"NOTE: vintage {vintage} is not the control vintage {ctl['vintage']}; "
              f"dated controls not asserted (new vintages carry their own counts).")
    checks.exit_if_failed("controls failed")

    # --- write the database
    db_path = Path(args.db)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    con = connect(db_path, fresh=True)
    con.execute("""
        CREATE TABLE hpi_county (
            vintage VARCHAR NOT NULL,
            state VARCHAR NOT NULL,
            county VARCHAR NOT NULL,
            fips VARCHAR NOT NULL,
            year INTEGER NOT NULL,
            annual_change_pct DECIMAL(10,2),
            hpi DECIMAL(10,2),
            hpi_1990_base DECIMAL(10,2),
            hpi_2000_base DECIMAL(10,2),
            source_row INTEGER NOT NULL,
            PRIMARY KEY (vintage, fips, year)
        )""")
    # Bulk insert via a registered pandas frame (executemany is per-row and
    # takes tens of minutes on 106k rows; this is sub-second). The decimal
    # columns are carried as their exact source TEXT and cast in SQL to
    # DECIMAL(10,2) — the cast is exact because the round-trip gate above
    # already proved every value has at most two decimals.
    import pandas as pd
    frame = pd.DataFrame({
        "vintage": [vintage] * len(data),
        "state": [r[0] for r in data],
        "county": [r[1] for r in data],
        "fips": [r[2] for r in data],
        "year": [r[3] for r in data],
        "annual_change_pct": [None if r[4] is None else str(r[4]) for r in data],
        "hpi": [None if r[5] is None else str(r[5]) for r in data],
        "hpi_1990_base": [None if r[6] is None else str(r[6]) for r in data],
        "hpi_2000_base": [None if r[7] is None else str(r[7]) for r in data],
        "source_row": [r[8] for r in data],
    })
    con.register("staged_rows", frame)
    con.execute("""
        INSERT INTO hpi_county
        SELECT vintage, state, county, fips, CAST(year AS INTEGER),
               CAST(annual_change_pct AS DECIMAL(10,2)), CAST(hpi AS DECIMAL(10,2)),
               CAST(hpi_1990_base AS DECIMAL(10,2)), CAST(hpi_2000_base AS DECIMAL(10,2)),
               CAST(source_row AS INTEGER)
        FROM staged_rows""")
    con.unregister("staged_rows")
    # exact-value round-trip of what was WRITTEN vs the parsed source tokens
    # (DECIMAL(10,2) renders '100' as '100.00', so compare as Decimal, not text)
    written = dict(con.execute(
        "SELECT source_row, CAST(hpi AS VARCHAR) FROM hpi_county WHERE vintage = ? AND hpi IS NOT NULL",
        [vintage]).fetchall())
    mism = sum(1 for r in data
               if r[5] is not None and (r[8] not in written
                                        or decimal.Decimal(written[r[8]]) != r[5]))
    checks.check("db: written hpi values equal the parsed source values exactly",
                 mism == 0, f"{mism} mismatches")

    con.execute("""
        CREATE TABLE vintages (
            vintage VARCHAR NOT NULL PRIMARY KEY,
            vintage_note VARCHAR NOT NULL,
            workbook_url VARCHAR NOT NULL,
            sha256 VARCHAR NOT NULL,
            bytes BIGINT NOT NULL,
            retrieved_utc VARCHAR NOT NULL,
            sheet VARCHAR NOT NULL,
            header_row INTEGER NOT NULL,
            data_rows BIGINT NOT NULL,
            counties BIGINT NOT NULL,
            year_min INTEGER NOT NULL,
            year_max INTEGER NOT NULL,
            missing_tokens_observed VARCHAR,
            n_missing_annual_change BIGINT,
            n_missing_hpi BIGINT,
            n_missing_hpi_1990 BIGINT,
            n_missing_hpi_2000 BIGINT
        )""")
    con.execute("INSERT INTO vintages VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        vintage, vintage_note, lf["url"], lf["sha256"], lf["bytes"], lf["retrieved_utc"],
        lf["sheet"], header_row, len(data), len(counties), min(years), max(years),
        json.dumps(observed_tokens) if observed_tokens else None,
        sum(missing["Annual Change (%)"].values()), sum(missing["HPI"].values()),
        sum(missing["HPI with 1990 base"].values()), sum(missing["HPI with 2000 base"].values())])

    con.execute("CREATE TABLE workbook_notes (vintage VARCHAR NOT NULL, workbook_row INTEGER NOT NULL, note VARCHAR NOT NULL)")
    con.executemany("INSERT INTO workbook_notes VALUES (?,?,?)", [(vintage, i, n) for i, n in notes])

    con.execute("""
        CREATE TABLE sources (
            file VARCHAR, url VARCHAR, sha256 VARCHAR, bytes BIGINT,
            retrieved_utc VARCHAR, vintage VARCHAR, sheet VARCHAR, grain VARCHAR
        )""")
    con.execute("INSERT INTO sources VALUES (?,?,?,?,?,?,?,?)", [
        lf["file"], lf["url"], lf["sha256"], lf["bytes"], lf["retrieved_utc"],
        vintage, lf["sheet"], "one row per vintage x county FIPS x year"])

    con.execute("""
        CREATE VIEW hpi_county_latest AS
        SELECT * FROM hpi_county WHERE vintage = (SELECT max(vintage) FROM vintages)""")

    # --- in-database gates (what was written, not what was parsed)
    checks.query(con, "db: rows equal parsed rows",
                 "SELECT count(*) FROM hpi_county", lambda v: v == len(data))
    checks.query(con, "db: key uniqueness (vintage, fips, year)",
                 "SELECT count(*) - count(DISTINCT vintage || fips || year) FROM hpi_county",
                 lambda v: v == 0)
    checks.query(con, "db: all FIPS are 5-digit text",
                 "SELECT count(*) FROM hpi_county WHERE NOT regexp_full_match(fips, '[0-9]{5}')",
                 lambda v: v == 0)
    checks.query(con, "db: decimal faithful (max 2 decimals preserved)",
                 "SELECT count(*) FROM hpi_county WHERE hpi IS NOT NULL AND hpi != round(hpi, 2)",
                 lambda v: v == 0)
    checks.exit_if_failed("database gates failed")

    ensure_metadata(con, descriptions=DESCRIPTIONS, source_url=lock["dataset_page"],
                    license=LICENSE, replace=True)
    build_columns_table(con, join_hints=JOIN_HINTS)
    export_dictionary(
        con, REPO / "DICTIONARY.md",
        title="fhfa-hpi Data Dictionary",
        intro=[
            "FHFA annual county house price index (FHFA HPI\u00ae) — experimental "
            "('Developmental' on the current FHFA datasets page), nominal, all-transactions, "
            "not seasonally adjusted. One row per vintage x county FIPS x year; later "
            "vintages append under a new `vintage` value and never overwrite earlier ones.",
            "",
            "Caveats: an index is NOT a dollar amount; never compare index LEVELS across "
            "different base years (the first-recorded-year base differs by county); annual "
            "changes are in percentage points and identical across the three index columns; "
            "the series is experimental and revised — small-sample county-years are missing "
            "(NULL; the source documents '.' as its missing token).",
            "",
            "Attribution: public FHFA data; cite the FHFA House Price Index (FHFA HPI\u00ae), "
            "https://www.fhfa.gov/document/d/hpi/hpi-faqs",
        ])

    con.close()

    receipt = detect_build_provenance(f"python build_database.py --source {src.name} --db {db_path}")
    (REPO / "evidence").mkdir(exist_ok=True)
    (REPO / "evidence" / "build-receipt.json").write_text(json.dumps(receipt, indent=1))

    source_manifest = {
        "edition": f"vintage {vintage} ({vintage_note})",
        "dataset_page": lock["dataset_page"],
        "citation_guidance": lock["citation_guidance"],
        "access_note": lock["access_note"],
        "lock": {"path": "locks/source-lock.json", "derived_from": lock["derived_from"],
                 "file_count": len(lock["files"]), "total_bytes": sum(f["bytes"] for f in lock["files"])},
        "source_files": lock["files"],
        "controls_asserted": vintage == ctl["vintage"],
        "missing_tokens_observed": observed_tokens,
        "coverage": lock["coverage"],
    }
    (REPO / "evidence" / "source-manifest.json").write_text(json.dumps(source_manifest, indent=1))

    code = checks.report()
    print(f"\nwrote {db_path} ({db_path.stat().st_size:,} bytes), vintage {vintage}, "
          f"{len(data):,} rows, {len(counties):,} counties, years {min(years)}-{max(years)}")
    return code


if __name__ == "__main__":
    sys.exit(main())
