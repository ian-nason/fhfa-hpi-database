# fhfa-hpi Data Dictionary

FHFA annual county house price index (FHFA HPI®) — experimental ('Developmental' on the current FHFA datasets page), nominal, all-transactions, not seasonally adjusted. One row per vintage x county FIPS x year; later vintages append under a new `vintage` value and never overwrite earlier ones.

Caveats: an index is NOT a dollar amount; never compare index LEVELS across different base years (the first-recorded-year base differs by county); annual changes are in percentage points and identical across the three index columns; the series is experimental and revised — small-sample county-years are missing (NULL; the source documents '.' as its missing token).

Attribution: public FHFA data; cite the FHFA House Price Index (FHFA HPI®), https://www.fhfa.gov/document/d/hpi/hpi-faqs

## hpi_county

FHFA annual county house price index (HPI®) — the EXPERIMENTAL (labelled 'Developmental' on the FHFA datasets page), NOMINAL, ALL-TRANSACTIONS, NOT-SEASONALLY-ADJUSTED series. One row per vintage x county FIPS x year. annual_change_pct is the published 'Annual Change (%)' in PERCENTAGE POINTS, as published; hpi is the index with base 100 at the county's first recorded year; hpi_1990_base / hpi_2000_base rebase the same index to 100 in 1990 / 2000. An index is NOT a dollar amount, and index LEVELS are comparable only within one base: never compare levels across columns or across counties in the first-recorded-base column (different base years); annual changes are identical across the three columns. NULL = missing in the source (small samples; the source documents '.' as its missing token). Revisions arrive as a new vintage; rows are never overwritten across vintages.

Rows: 106,252

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| vintage | VARCHAR | 0.0% | 2026-03-31 | workbook vintage (ISO date from the 'Last updated:' note); joins vintages.vintage |
| state | VARCHAR | 0.0% | AK | two-letter state/DC postal code as published |
| county | VARCHAR | 0.0% | Abbeville |  |
| fips | VARCHAR | 0.0% | 01001 | five-digit county FIPS (TEXT, leading zeros); joins census-acs5 base.geographies.county_geoid (sumlevel 50) and hmda base.applications.county_code |
| year | INTEGER | 0.0% | 1975 | calendar year of the annual index observation; the vintage is the publication date, not the observed year |
| annual_change_pct | DECIMAL(10,2) | 4.1% | -0.01 |  |
| hpi | DECIMAL(10,2) | 1.0% | 100.00 |  |
| hpi_1990_base | DECIMAL(10,2) | 37.6% | 100.00 |  |
| hpi_2000_base | DECIMAL(10,2) | 8.5% | 10.60 |  |
| source_row | INTEGER | 0.0% | 10 |  |

## sources

Exact source identities: one row per vintage workbook (URL, sha256, bytes, retrieval instant, sheet, grain).

Rows: 1

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| file | VARCHAR | 0.0% | hpi_at_county.xlsx |  |
| url | VARCHAR | 0.0% | https://www.fhfa.gov/hpi/download/annual/hpi_at_county.xlsx |  |
| sha256 | VARCHAR | 0.0% | 534e9fd3224c4d9365300cc1be471bcfe4455b72311263a35e9cb50adf79afd1 |  |
| bytes | BIGINT | 0.0% | 5334194 |  |
| retrieved_utc | VARCHAR | 0.0% | 2026-12-26T19:44:29Z |  |
| vintage | VARCHAR | 0.0% | 2026-03-31 | workbook vintage (ISO date from the 'Last updated:' note); joins vintages.vintage |
| sheet | VARCHAR | 0.0% | county |  |
| grain | VARCHAR | 0.0% | one row per vintage x county FIPS x year |  |

## vintages

One row per workbook vintage: the verbatim 'Last updated:' note, header row located by field names, row/county/year counts, per-column missing-cell counts with the observed missing tokens, and the exact source identity (URL, sha256, bytes, retrieval instant).

Rows: 1

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| vintage | VARCHAR | 0.0% | 2026-03-31 | workbook vintage (ISO date from the 'Last updated:' note); joins vintages.vintage |
| vintage_note | VARCHAR | 0.0% | Last updated: March 31, 2026. |  |
| workbook_url | VARCHAR | 0.0% | https://www.fhfa.gov/hpi/download/annual/hpi_at_county.xlsx |  |
| sha256 | VARCHAR | 0.0% | 534e9fd3224c4d9365300cc1be471bcfe4455b72311263a35e9cb50adf79afd1 |  |
| bytes | BIGINT | 0.0% | 5334194 |  |
| retrieved_utc | VARCHAR | 0.0% | 2026-12-26T19:44:29Z |  |
| sheet | VARCHAR | 0.0% | county |  |
| header_row | INTEGER | 0.0% | 6 |  |
| data_rows | BIGINT | 0.0% | 106252 |  |
| counties | BIGINT | 0.0% | 2795 |  |
| year_min | INTEGER | 0.0% | 1975 |  |
| year_max | INTEGER | 0.0% | 2025 |  |
| missing_tokens_observed | VARCHAR | 0.0% | ["<empty>"] |  |
| n_missing_annual_change | BIGINT | 0.0% | 4371 |  |
| n_missing_hpi | BIGINT | 0.0% | 1057 |  |
| n_missing_hpi_1990 | BIGINT | 0.0% | 39939 |  |
| n_missing_hpi_2000 | BIGINT | 0.0% | 9043 |  |

## workbook_notes

Verbatim preamble notes above the located header row, one row per non-empty note cell (series title, methodology/missing-value note, 'Last updated:' vintage note, seasonal-adjustment label).

Rows: 4

| Column | Type | Nulls | Example | Join |
|--------|------|-------|---------|------|
| vintage | VARCHAR | 0.0% | 2026-03-31 | workbook vintage (ISO date from the 'Last updated:' note); joins vintages.vintage |
| workbook_row | INTEGER | 0.0% | 1 |  |
| note | VARCHAR | 0.0% | * These annual county indexes should be considered developmental. As with the... |  |
