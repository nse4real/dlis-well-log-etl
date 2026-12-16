-- =============================================================================
-- DLIS Well Log ETL Pipeline - Petrophysical & Data Quality Analytical Queries
-- =============================================================================

-- 1. Current Active Wells + Operator History (SCD Type 2 Audit)
SELECT
    well_sk,
    well_uwi,
    well_name,
    operator,
    field,
    location,
    effective_from,
    effective_to,
    is_current
FROM dbo.well_metadata
ORDER BY well_uwi, effective_from DESC;

-- 2. Channel Completeness & Depth Coverage Summary by Well
SELECT
    w.well_uwi,
    w.operator,
    c.frame_name,
    c.channel_name,
    c.canonical_name,
    c.unit,
    ROUND(c.start_depth, 2) AS start_depth_m,
    ROUND(c.stop_depth, 2)  AS stop_depth_m,
    c.sample_count,
    c.valid_count,
    c.completeness_pct
FROM dbo.log_channels AS c
INNER JOIN dbo.well_metadata AS w
    ON c.well_sk = w.well_sk
WHERE w.is_current = 1
ORDER BY c.frame_name, c.completeness_pct ASC, c.channel_name;

-- 3. Formation Depth Interval Slice (e.g., 2,170m - 2,200m Measured Depth)
SELECT
    w.well_uwi,
    c.channel_name,
    c.unit,
    r.measured_depth,
    r.value
FROM dbo.log_readings AS r
INNER JOIN dbo.log_channels AS c
    ON r.channel_sk = c.channel_sk
INNER JOIN dbo.well_metadata AS w
    ON c.well_sk = w.well_sk
WHERE w.is_current = 1
  AND r.is_null_sentinel = 0
  AND r.measured_depth BETWEEN 2170.0 AND 2200.0
ORDER BY r.measured_depth, c.channel_name;

-- 4. Data Contract Breaches & Schema Drift Summary
SELECT
    severity,
    rule_name,
    COUNT(*) AS alert_count,
    MAX(detected_at_utc) AS last_seen_utc
FROM dbo.quality_alerts
GROUP BY severity, rule_name
ORDER BY severity, alert_count DESC;
