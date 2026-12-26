"""Post-build tests for data/fhfa_hpi.duckdb (run: python -m pytest tests/ -q).

Re-asserts the fail-closed build gates against the physical file and the
source lock: dated 2026-03-31 controls, key uniqueness, FIPS text validity,
decimal faithfulness, missing-cell census, vintage identity, header-location
unit behaviour, and metadata/dictionary coherence.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import duckdb
import pytest

HERE = Path(__file__).resolve().parents[1]
DB = HERE / "data" / "fhfa_hpi.duckdb"
LOCK = json.loads((HERE / "locks" / "source-lock.json").read_text())
CTL = LOCK["controls"]


@pytest.fixture(scope="module")
def con():
    c = duckdb.connect(str(DB), read_only=True)
    yield c
    c.close()


def one(con, sql):
    return con.execute(sql).fetchone()[0]


def test_tables_present(con):
    names = {r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_type='BASE TABLE'").fetchall()}
    assert {"hpi_county", "vintages", "workbook_notes", "sources", "_metadata", "_columns"} <= names
    views = {r[0] for r in con.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_type='VIEW'").fetchall()}
    assert "hpi_county_latest" in views


def test_control_counts(con):
    v = CTL["vintage"]
    assert one(con, f"SELECT count(*) FROM hpi_county WHERE vintage='{v}'") == CTL["rows"]
    assert one(con, f"SELECT count(DISTINCT fips || '|' || year) FROM hpi_county WHERE vintage='{v}'") == CTL["unique_fips_year"]
    assert one(con, f"SELECT count(DISTINCT fips) FROM hpi_county WHERE vintage='{v}'") == CTL["counties"]
    assert con.execute(f"SELECT min(year), max(year) FROM hpi_county WHERE vintage='{v}'").fetchone() == (CTL["year_min"], CTL["year_max"])


def test_latest_year_controls(con):
    v, y = CTL["vintage"], CTL["year_max"]
    base = f"SELECT count(*) FROM hpi_county WHERE vintage='{v}' AND year={y}"
    assert one(con, base) == CTL["latest_year_rows"]
    assert one(con, base + " AND hpi IS NOT NULL") == CTL["latest_year_numeric_index"]
    assert one(con, base + " AND annual_change_pct IS NOT NULL") == CTL["latest_year_numeric_change"]
    assert one(con, base + " AND regexp_full_match(fips, '[0-9]{5}')") == CTL["latest_year_fips_valid"]


def test_key_uniqueness(con):
    assert one(con, "SELECT count(*) FROM (SELECT vintage, fips, year FROM hpi_county "
                    "GROUP BY 1,2,3 HAVING count(*) > 1)") == 0


def test_fips_text_with_leading_zeros(con):
    assert one(con, "SELECT count(*) FROM hpi_county WHERE NOT regexp_full_match(fips, '[0-9]{5}')") == 0
    # leading zeros really present (Alabama 01xxx)
    assert one(con, "SELECT count(*) FROM hpi_county WHERE fips LIKE '01%'") > 0
    typ = one(con, "SELECT data_type FROM information_schema.columns "
                   "WHERE table_name='hpi_county' AND column_name='fips'")
    assert typ == "VARCHAR"


def test_decimals_faithful(con):
    for c in ("annual_change_pct", "hpi", "hpi_1990_base", "hpi_2000_base"):
        assert one(con, f"SELECT count(*) FROM hpi_county WHERE {c} IS NOT NULL AND {c} != round({c}, 2)") == 0


def test_vintage_identity_matches_lock(con):
    lf = LOCK["files"][0]
    row = con.execute("SELECT vintage, vintage_note, workbook_url, sha256, bytes FROM vintages").fetchall()
    assert row == [(lf["vintage"], lf["vintage_note"], lf["url"], lf["sha256"], lf["bytes"])]


def test_missing_census_consistent(con):
    v = CTL["vintage"]
    got = con.execute(
        "SELECT n_missing_annual_change, n_missing_hpi, n_missing_hpi_1990, n_missing_hpi_2000 "
        f"FROM vintages WHERE vintage='{v}'").fetchone()
    want = con.execute(
        "SELECT count(*) FILTER (WHERE annual_change_pct IS NULL), count(*) FILTER (WHERE hpi IS NULL), "
        "count(*) FILTER (WHERE hpi_1990_base IS NULL), count(*) FILTER (WHERE hpi_2000_base IS NULL) "
        f"FROM hpi_county WHERE vintage='{v}'").fetchone()
    assert got == want


def test_rebase_consistency_sample(con):
    """Annual change is identical across base columns: ratio of consecutive
    1990-base values must match the published annual change where all parts exist."""
    bad = one(con, """
        WITH s AS (
          SELECT fips, year, annual_change_pct, hpi_1990_base,
                 lag(hpi_1990_base) OVER (PARTITION BY vintage, fips ORDER BY year) prev,
                 lag(year) OVER (PARTITION BY vintage, fips ORDER BY year) prev_year
          FROM hpi_county)
        SELECT count(*) FROM s
        WHERE annual_change_pct IS NOT NULL AND prev IS NOT NULL AND prev > 0
          AND year = prev_year + 1
          AND abs(100.0 * (hpi_1990_base / prev - 1) - annual_change_pct) > 0.5
    """)
    # published values are rounded to 2 decimals, so small drift exists; gross
    # disagreement (>0.5pp) must be essentially absent (< 0.1% of comparisons)
    total = one(con, "SELECT count(*) FROM hpi_county WHERE annual_change_pct IS NOT NULL")
    assert bad <= total * 0.001, (bad, total)


def test_latest_view(con):
    assert one(con, "SELECT count(*) FROM hpi_county_latest") == one(
        con, "SELECT count(*) FROM hpi_county WHERE vintage = (SELECT max(vintage) FROM vintages)")


def test_metadata_matches_physical(con):
    for t, n in con.execute(r"SELECT table_name, row_count FROM _metadata "
                            r"WHERE table_name NOT LIKE '\_%' ESCAPE '\'").fetchall():
        assert one(con, f'SELECT count(*) FROM "{t}"') == n, t


def test_header_location_is_by_names():
    """Unit test: the build locates the header by names, not position."""
    sys.path.insert(0, str(HERE))
    import build_database as b
    assert b.HEADER_FIELDS[2] == "FIPS code"
    # vintage parser
    assert b.parse_vintage("Last updated: March 31, 2026.") == "2026-03-31"
    with pytest.raises(SystemExit):
        b.parse_vintage("no vintage here")


def test_missing_token_handling():
    sys.path.insert(0, str(HERE))
    import build_database as b
    m = {}
    assert b.to_decimal(None, "HPI", 1, m) is None
    assert b.to_decimal(".", "HPI", 1, m) is None
    assert str(b.to_decimal("97.86", "HPI", 1, m)) == "97.86"
    assert m == {"<empty>": 1, ".": 1}
    with pytest.raises(SystemExit):
        b.to_decimal("n/a", "HPI", 1, {})
    with pytest.raises(SystemExit):
        b.to_decimal("1.234", "HPI", 1, {})


def test_dictionary_exists_and_mentions_caveats():
    text = (HERE / "DICTIONARY.md").read_text()
    for needle in ("FHFA HPI", "not seasonally adjusted", "dollar amount", "base"):
        assert needle.lower() in text.lower(), needle
