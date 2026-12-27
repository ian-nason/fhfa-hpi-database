-- 2025 FHFA county price changes in the ACS county universe
-- Every county with a NUMERIC 2025 annual change in the FHFA county HPI
-- (March 31, 2026 vintage) must appear in the live census-acs5 county
-- universe (sumlevel 50). Expected: 2,612 and 2,612.
--
-- Period note: census-acs5 is the 2020-2024 FIVE-YEAR estimate window;
-- the FHFA value is a SINGLE-YEAR (2025) price change. They describe
-- different periods; this join is a geography-universe check, not a
-- same-period comparison.
-- Runs as is in a fresh DuckDB session. Every input is attached at a fixed revision.
INSTALL httpfs;
LOAD httpfs;
ATTACH 'https://huggingface.co/datasets/Nason/fhfa-hpi-database/resolve/7c87a10dedc80fb827b1b9e57412f85fd19a6e31/fhfa_hpi.duckdb' AS db (READ_ONLY);
ATTACH 'https://huggingface.co/datasets/Nason/census-acs5-database/resolve/51ada103fd8ea080c18f02868df1f1b33d3f9f7c/census_acs5.duckdb' AS acs (READ_ONLY);

WITH f AS (
    SELECT fips AS geoid
    FROM db.hpi_county
    WHERE year = 2025 AND annual_change_pct IS NOT NULL
),
ids AS (
    SELECT DISTINCT county_geoid AS geoid
    FROM acs.geographies
    WHERE sumlevel::int = 50
)
SELECT count(*)         AS fhfa_counties_numeric_change_2025,
       count(ids.geoid) AS found_in_acs_county_universe
FROM f LEFT JOIN ids USING (geoid);
