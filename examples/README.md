# fhfa-hpi examples

Each SQL file runs as is in a fresh DuckDB session: it attaches its own inputs
from Hugging Face at fixed revisions. Paste it into the DuckDB CLI, or run
`python examples/run_examples.py`, which also compares the output with
`results.json`. The HMDA file scans four columns of 13.5 million records, so it
takes longer than the ACS one. `--fhfa`, `--acs` and `--hmda` accept local copies
of the same files.

## 1. `acs_county_universe.sql` — ACS county-universe membership

All **2,612** counties with a numeric 2025 annual change in the FHFA county
HPI (2026-03-31 vintage) appear in the live `census-acs5` county universe
(sumlevel 50): **2,612 / 2,612**.

Period note: census-acs5 is a **2020–2024 five-year** estimate window; the
FHFA value is a **single-year (2025)** price change. They describe different
periods — this is a geography-universe check, not a same-period comparison.

## 2. `hmda_purchase_linkage.sql` — HMDA linkage

**Part A — linkage denominator across the FULL 2025 HMDA loan file** (every
loan purpose and action): of **13,543,606** total records, **13,241,683**
carry a well-formed 5-digit county code and **13,126,765** fall in the 2,612
FHFA numeric-change counties.

**Part B — documented purchase-loan universe**: `loan_purpose = 1` (home
purchase) **and** `action_taken IN (1,2,3)` (decisioned applications:
originated / approved-not-accepted / denied — the decisioned-denominator
convention the hmda dataset itself documents). Exclusions reconcile exactly:

| bucket | records |
|---|---:|
| not home purchase | 6,856,501 |
| purchase but not decisioned (withdrawn 4 / incomplete 5 / purchased loan 6 / preapproval 7,8) | 2,328,389 |
| decisioned purchase, missing or malformed county code | 66,496 |
| decisioned purchase, county without a numeric 2025 FHFA change | 52,908 |
| **included** | **4,239,312** |
| **total (exact)** | **13,543,606** |

Applications are **aggregated by county before joining** to the single 2025
FHFA annual change. Descriptive results (all 2,612 counties joined):

| decile of 2025 price change | counties | change, pp | applications | median per county | originated, % | denied, % |
|---:|---:|---|---:|---:|---:|---:|
| 1 | 262 | −23.97 to −1.10 | 226,181 | 215 | 79.26 | 17.16 |
| 2 | 262 | −1.07 to 0.75 | 737,009 | 483 | 82.88 | 13.64 |
| 3 | 261 | 0.75 to 1.89 | 707,461 | 776 | 83.84 | 12.59 |
| 4 | 261 | 1.89 to 2.92 | 569,045 | 759 | 83.92 | 12.69 |
| 5 | 261 | 2.92 to 3.82 | 537,646 | 775 | 85.15 | 11.65 |
| 6 | 261 | 3.82 to 4.65 | 395,090 | 566 | 83.90 | 12.82 |
| 7 | 261 | 4.66 to 5.58 | 416,050 | 652 | 84.83 | 12.03 |
| 8 | 261 | 5.59 to 6.94 | 432,276 | 709 | 85.08 | 11.67 |
| 9 | 261 | 6.94 to 9.69 | 154,759 | 326 | 80.78 | 15.22 |
| 10 | 261 | 9.69 to 53.04 | 63,795 | 184 | 72.88 | 21.81 |

* Applications are concentrated in deciles 2 and 3 and lowest in decile 10,
  which is mostly small counties. That decile also has the lowest origination
  share and the highest denial share.
* Rank correlations are weak: Spearman(annual change, purchase
  applications) = **−0.10305** over 2,612 counties;
  Spearman(annual change, denial rate) = **−0.03534** over the 2,554 counties
  with ≥ 50 decisioned purchase applications.

**How ties are handled.** Published changes have two decimals, so many counties
share the same value. Deciles hold equal numbers of counties, which means a
boundary can split a group of tied counties (deciles 2 and 3 both contain
counties at 0.75). Tied counties are ordered by FIPS, so the split is the same
on every run but carries no economic meaning. The Spearman correlations give tied
counties their average rank.

**Reading notes.** These are cross-sectional descriptive associations only —
nothing here identifies a causal effect of price changes on application
behaviour or vice versa. The FHFA figure is a calendar-2025 repeat-valuation
price movement; HMDA counts are activity-year-2025 application flows; the
companion census-acs5 dataset is a 2020–2024 five-year window — three
different periods and concepts. The FHFA county series is experimental, and
index levels must never be compared across different base years.
