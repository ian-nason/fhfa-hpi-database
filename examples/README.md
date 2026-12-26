# fhfa-hpi examples

Both examples run against **pinned live datapond artifacts** (the registry
attach URLs recorded in the SQL headers). The tested run of 2026-12-26 used
local copies of those exact revisions, hash-verified against the Hub's LFS
SHA-256 before querying (`run_examples.py --fhfa ... --acs ... --hmda ...`);
`results.json` is its verbatim output.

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

* By decile of 2025 annual price change, purchase-application volume is
  hump-shaped: the middle deciles carry the most applications (decile 3:
  707k), both tails the least (decile 1, price declines to −1.10pp: 226k;
  decile 10, +9.69pp and above: 64k — mostly small counties, median 184
  applications). Origination share is lowest (72.9%) and denial share
  highest (21.8%) in the top-appreciation decile.
* Rank correlations are weak: Spearman(annual change, purchase
  applications) = **−0.10** over 2,612 counties;
  Spearman(annual change, denial rate) = **−0.04** over the 2,554 counties
  with ≥ 50 decisioned purchase applications.

**Reading notes.** These are cross-sectional descriptive associations only —
nothing here identifies a causal effect of price changes on application
behaviour or vice versa. The FHFA figure is a calendar-2025 repeat-valuation
price movement; HMDA counts are activity-year-2025 application flows; the
companion census-acs5 dataset is a 2020–2024 five-year window — three
different periods and concepts. The FHFA county series is experimental, and
index levels must never be compared across different base years.
