# fhfa-hpi-database

Build pipeline for [`Nason/fhfa-hpi-database`](https://huggingface.co/datasets/Nason/fhfa-hpi-database)
(registry id **`fhfa-hpi`**): the FHFA **annual county house price index**
(FHFA HPI®) — the **experimental** (labelled *"Developmental Index"* on the
current FHFA datasets page), **nominal**, **all-transactions**,
**not-seasonally-adjusted** county series, 1975–2025, from the official
workbook [`hpi_at_county.xlsx`](https://www.fhfa.gov/hpi/download/annual/hpi_at_county.xlsx).

## Model

| table | grain |
|---|---|
| `hpi_county` | one row per **vintage × county FIPS × year** (106,252 county-years, 2,795 counties in the 2026-03-31 vintage) |
| `vintages` | one row per workbook vintage: verbatim `Last updated:` note, counts, missing-cell census, exact source identity |
| `workbook_notes` | verbatim preamble notes above the located header |
| `sources` | exact source identities (URL, sha256, bytes, retrieval instant) |
| view `hpi_county_latest` | the newest vintage only |

FHFA revises earlier years; revisions ship as a **new vintage appended under
a new `vintage` value** — earlier vintages are never overwritten (key
`(vintage, fips, year)`, enforced).

## Rules enforced by the build (fail closed)

* source verified sha256 + bytes against `locks/source-lock.json` before reading;
* header located by **field names** (never a fixed row position); unexpected
  layout aborts;
* FIPS kept as TEXT with leading zeros, validated `[0-9]{5}`;
* `Annual Change (%)` preserved in **percentage points as published**; all
  four numeric columns DECIMAL(10,2) with an exact text round-trip gate
  (more than two decimals aborts — never rounds);
* missing cells load as NULL; the source documents `.` as its missing token
  (in this vintage missing values are empty cells); any OTHER non-numeric
  token aborts; the per-column missing census is stored in `vintages`;
* duplicate `(vintage, fips, year)` keys abort;
* dated controls for the 2026-03-31 vintage (106,252 unique county-years
  1975–2025; 2,795 counties with a 2025 row; 2,677 numeric indexes and
  2,612 numeric annual changes in 2025; 2,795 valid 5-digit FIPS) are
  asserted **only for that vintage** — a new vintage carries its own counts
  and is never forced to match these.

## Caveats (also on the dataset card)

The series is **experimental/developmental**. An index is **not a dollar
amount**. Never compare index **levels** across different base years: the
plain `hpi` column is based at each county's first recorded year; use the
1990-/2000-base columns for cross-county level work. Annual changes are
identical across the three index columns.

## Usage

Dependencies are pinned in `pyproject.toml` and `uv.lock`, including the shared
[`datapond-build`](https://github.com/datapond-db/datapond-build) library.

```
uv sync --locked
uv run python build_database.py --source /path/to/hpi_at_county.xlsx
uv run pytest -q
uv run python publish_to_hf.py
```

## Attribution

Public FHFA data. Cite the **FHFA House Price Index (FHFA HPI®)** per the
[HPI FAQ citation guidance](https://www.fhfa.gov/document/d/hpi/hpi-faqs).

## Examples

`examples/` holds SQL that runs as is in a fresh DuckDB session, linking to the
`census-acs5` and `hmda` datapond datasets (coverage denominator across the
full 2025 HMDA loan file, and a documented purchase-loan example with full
exclusion reconciliation).
