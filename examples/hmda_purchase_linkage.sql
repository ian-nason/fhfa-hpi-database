-- fhfa-hpi example 2: HMDA linkage.
--
-- PART A - linkage DENOMINATOR across the FULL 2025 HMDA loan file (all
-- 13,543,606 records, every loan purpose and action): how many records fall
-- in the 2,612 counties that have a numeric 2025 FHFA annual change.
-- Expected (2026-12-26, hmda revision 80f422b0..., fhfa vintage 2026-03-31):
--   total 13,543,606 | in FHFA counties 13,126,765 |
--   counties 2,612   | well-formed 5-digit county codes 13,241,683.
--
-- PART B - substantive example on a DOCUMENTED PURCHASE-LOAN UNIVERSE:
--   loan_purpose = 1 (Home purchase) AND action_taken IN (1,2,3)
--   (originated / approved-not-accepted / denied = decisioned applications;
--   purchased loans (6), withdrawals (4), incomplete files (5) and
--   preapproval actions (7,8) are excluded - the same decisioned-denominator
--   convention the hmda dataset documents for its county_outcomes view).
-- County codes are separated into well-formed 5-digit codes vs missing/'NA'.
-- Applications are AGGREGATED BY COUNTY FIRST, then joined to the single
-- 2025 FHFA annual change. Exclusions reconcile exactly to the total.
--
-- Reading notes (descriptive only, no causal claims): the FHFA change is a
-- calendar-2025 house-price movement from a repeat-valuation index; HMDA
-- counts are activity-year-2025 application flows. A cross-sectional
-- association between them describes where applications and price changes
-- co-occur; it does not say one causes the other. The census-acs5 companion
-- dataset is a 2020-2024 FIVE-YEAR window - a different period from this
-- single-year change.
--
-- ATTACH 'https://huggingface.co/datasets/Nason/fhfa-hpi-database/resolve/7c87a10dedc80fb827b1b9e57412f85fd19a6e31/fhfa_hpi.duckdb' AS db (READ_ONLY);
-- ATTACH 'https://huggingface.co/datasets/Nason/hmda-database/resolve/80f422b08719c2d21b900fd7d55cbe5da0b9e1e9/hmda.duckdb' AS hmda (READ_ONLY);

-- ---------- PART A: full-file linkage denominator ----------
WITH x AS (
    SELECT county_code AS geoid, count(*) AS n
    FROM hmda.applications
    GROUP BY 1
),
y AS (
    SELECT fips AS geoid
    FROM db.hpi_county
    WHERE year = 2025 AND annual_change_pct IS NOT NULL
)
SELECT sum(n)                                                 AS hmda_total_records,
       sum(n) FILTER (WHERE y.geoid IS NOT NULL)              AS in_fhfa_numeric_change_counties,
       count(y.geoid)                                         AS fhfa_counties_matched,
       sum(n) FILTER (WHERE regexp_full_match(x.geoid, '[0-9]{5}')) AS well_formed_county_codes
FROM x LEFT JOIN y USING (geoid);

-- ---------- PART B1: purchase-universe exclusion reconciliation ----------
WITH fhfa AS (
    SELECT fips AS geoid, annual_change_pct
    FROM db.hpi_county
    WHERE year = 2025 AND annual_change_pct IS NOT NULL
),
cls AS (
    SELECT CASE
        WHEN loan_purpose != 1                    THEN '1_excluded_not_home_purchase'
        WHEN action_taken NOT IN (1, 2, 3)        THEN '2_excluded_not_decisioned (4 withdrawn, 5 incomplete, 6 purchased loan, 7/8 preapproval)'
        WHEN NOT regexp_full_match(county_code, '[0-9]{5}')
                                                  THEN '3_excluded_missing_or_malformed_county_code'
        WHEN fhfa.geoid IS NULL                   THEN '4_excluded_county_without_numeric_2025_fhfa_change'
        ELSE '5_included'
        END AS bucket
    FROM hmda.applications a
    LEFT JOIN fhfa ON a.county_code = fhfa.geoid
)
SELECT bucket, count(*) AS records,
       sum(count(*)) OVER () AS reconciles_to_total
FROM cls GROUP BY 1 ORDER BY 1;

-- ---------- PART B2: aggregate by county FIRST, then join; deciles ----------
WITH fhfa AS (
    SELECT fips AS geoid, annual_change_pct
    FROM db.hpi_county
    WHERE year = 2025 AND annual_change_pct IS NOT NULL
),
by_county AS (                       -- aggregation happens BEFORE the join
    SELECT county_code AS geoid,
           count(*)                                   AS purchase_applications,
           count(*) FILTER (WHERE action_taken = 1)   AS originated,
           count(*) FILTER (WHERE action_taken = 3)   AS denied
    FROM hmda.applications
    WHERE loan_purpose = 1 AND action_taken IN (1, 2, 3)
      AND regexp_full_match(county_code, '[0-9]{5}')
    GROUP BY 1
),
joined AS (
    SELECT f.annual_change_pct, c.*
    FROM by_county c JOIN fhfa f USING (geoid)
),
deciled AS (
    SELECT *, ntile(10) OVER (ORDER BY annual_change_pct) AS change_decile
    FROM joined
)
SELECT change_decile,
       count(*)                                    AS counties,
       min(annual_change_pct)                      AS change_min,
       max(annual_change_pct)                      AS change_max,
       sum(purchase_applications)                  AS purchase_applications,
       median(purchase_applications)               AS median_apps_per_county,
       round(sum(originated) * 100.0 / sum(purchase_applications), 2) AS origination_pct,
       round(sum(denied)     * 100.0 / sum(purchase_applications), 2) AS denial_pct
FROM deciled
GROUP BY 1 ORDER BY 1;

-- ---------- PART B3: rank correlation (descriptive association) ----------
WITH fhfa AS (
    SELECT fips AS geoid, annual_change_pct
    FROM db.hpi_county
    WHERE year = 2025 AND annual_change_pct IS NOT NULL
),
by_county AS (
    SELECT county_code AS geoid,
           count(*)                                 AS purchase_applications,
           count(*) FILTER (WHERE action_taken = 3) AS denied
    FROM hmda.applications
    WHERE loan_purpose = 1 AND action_taken IN (1, 2, 3)
      AND regexp_full_match(county_code, '[0-9]{5}')
    GROUP BY 1
),
joined AS (
    SELECT f.annual_change_pct::DOUBLE AS chg, c.purchase_applications,
           c.denied * 1.0 / c.purchase_applications AS denial_rate
    FROM by_county c JOIN fhfa f USING (geoid)
),
ranked_all AS (        -- Spearman = Pearson over ranks
    SELECT rank() OVER (ORDER BY chg) AS r_chg,
           rank() OVER (ORDER BY purchase_applications) AS r_apps
    FROM joined
),
ranked_ge50 AS (       -- denial-rate association only where >= 50 decisioned
    SELECT rank() OVER (ORDER BY chg) AS r_chg,
           rank() OVER (ORDER BY denial_rate) AS r_den
    FROM joined WHERE purchase_applications >= 50
)
SELECT (SELECT count(*) FROM joined)                       AS counties,
       (SELECT corr(r_chg, r_apps) FROM ranked_all)        AS spearman_change_vs_apps,
       (SELECT count(*) FROM ranked_ge50)                  AS counties_ge50_decisioned,
       (SELECT corr(r_chg, r_den) FROM ranked_ge50)        AS spearman_change_vs_denial_rate_ge50;
