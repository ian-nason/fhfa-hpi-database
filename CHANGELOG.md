# Changelog

## 2026-12-26 — initial release (vintage 2026-03-31)

First release: the FHFA annual county house price index (experimental /
developmental, nominal, all-transactions, not seasonally adjusted),
March 31, 2026 vintage. 106,252 county-years (2,795 counties, 1975–2025)
as one row per vintage × county FIPS × year, with the published annual
change in percentage points, the first-recorded-year-base index and the
1990-/2000-base rebasings preserved exactly (DECIMAL(10,2), exact
round-trip), missing cells as NULL with the source's missing-token
convention recorded, verbatim workbook notes, and the exact source identity
(URL, SHA-256, bytes, retrieval instant). Later vintages will append under
a new `vintage` value; earlier vintages are never overwritten.
