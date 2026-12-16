-- =============================================================================
-- DLIS Well Log ETL Pipeline - Azure SQL Stored Procedures
-- =============================================================================

CREATE OR ALTER PROCEDURE dbo.usp_merge_well_metadata_scd2
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    DECLARE @now DATETIME2(3) = SYSUTCDATETIME();

    BEGIN TRAN;

    -- Compute SHA-256 record hash on SCD Type 2 tracked attributes
    ;WITH staged AS (
        SELECT DISTINCT
            well_uwi,
            well_name,
            operator,
            field,
            location,
            source_file_hash,
            LOWER(CONVERT(CHAR(64), HASHBYTES('SHA2_256',
                CONCAT(well_name, '|', operator, '|', field, '|', location)), 2)) AS record_hash
        FROM stg.well_metadata
    )
    -- Step 1: Close out active rows whose operator/field/location changed
    UPDATE tgt
       SET tgt.effective_to = @now,
           tgt.is_current   = 0
    FROM dbo.well_metadata AS tgt
    INNER JOIN staged AS src
        ON tgt.well_uwi = src.well_uwi
       AND tgt.is_current = 1
    WHERE tgt.record_hash <> src.record_hash;

    -- Step 2: Insert new active versions (brand new wells OR changed attributes)
    ;WITH staged AS (
        SELECT DISTINCT
            well_uwi,
            well_name,
            operator,
            field,
            location,
            source_file_hash,
            LOWER(CONVERT(CHAR(64), HASHBYTES('SHA2_256',
                CONCAT(well_name, '|', operator, '|', field, '|', location)), 2)) AS record_hash
        FROM stg.well_metadata
    )
    INSERT INTO dbo.well_metadata (
        well_uwi, well_name, operator, field, location,
        effective_from, effective_to, is_current, record_hash, source_file_hash
    )
    SELECT
        src.well_uwi,
        src.well_name,
        src.operator,
        src.field,
        src.location,
        @now,
        NULL,
        1,
        src.record_hash,
        src.source_file_hash
    FROM staged AS src
    WHERE NOT EXISTS (
        SELECT 1
        FROM dbo.well_metadata AS tgt
        WHERE tgt.well_uwi = src.well_uwi
          AND tgt.is_current = 1
    );

    COMMIT TRAN;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_load_channels_and_readings
AS
BEGIN
    SET NOCOUNT ON;
    SET XACT_ABORT ON;

    BEGIN TRAN;

    INSERT INTO dbo.log_channels (
        channel_id, well_sk, well_uwi, frame_name, channel_name, canonical_name,
        long_name, unit, start_depth, stop_depth, depth_unit, data_type,
        dimension, null_value, sample_count, valid_count, completeness_pct
    )
    SELECT
        s.channel_id,
        w.well_sk,
        s.well_uwi,
        s.frame_name,
        s.channel_name,
        s.canonical_name,
        s.long_name,
        s.unit,
        s.start_depth,
        s.stop_depth,
        s.depth_unit,
        s.data_type,
        s.dimension,
        s.null_value,
        s.sample_count,
        s.valid_count,
        s.completeness_pct
    FROM stg.log_channels AS s
    INNER JOIN dbo.well_metadata AS w
        ON w.well_uwi = s.well_uwi
       AND w.is_current = 1
    WHERE NOT EXISTS (
        SELECT 1 FROM dbo.log_channels AS c WHERE c.channel_id = s.channel_id
    );

    INSERT INTO dbo.log_readings (
        channel_sk, channel_id, measured_depth, value, is_null_sentinel
    )
    SELECT
        c.channel_sk,
        r.channel_id,
        r.measured_depth,
        r.value,
        r.is_null_sentinel
    FROM stg.log_readings AS r
    INNER JOIN dbo.log_channels AS c
        ON c.channel_id = r.channel_id;

    -- Persist any warning-level contract alerts from staging
    MERGE dbo.quality_alerts AS tgt
    USING (
        SELECT
            alert_id, source_file_name, source_file_hash, well_uwi, frame_name,
            channel_name, rule_name, severity, message, observed_value, expected_rule,
            TRY_CAST(detected_at_utc AS DATETIME2(3)) AS detected_at_utc
        FROM stg.quality_alerts
    ) AS src
    ON tgt.alert_id = src.alert_id
    WHEN NOT MATCHED THEN
        INSERT (
            alert_id, source_file_name, source_file_hash, well_uwi, frame_name,
            channel_name, rule_name, severity, message, observed_value,
            expected_rule, detected_at_utc
        )
        VALUES (
            src.alert_id, src.source_file_name, src.source_file_hash, src.well_uwi, src.frame_name,
            src.channel_name, src.rule_name, src.severity, src.message, src.observed_value,
            src.expected_rule, COALESCE(src.detected_at_utc, SYSUTCDATETIME())
        );

    -- Clear staging tables for next ADF run
    TRUNCATE TABLE stg.log_readings;
    TRUNCATE TABLE stg.log_channels;
    TRUNCATE TABLE stg.well_metadata;
    TRUNCATE TABLE stg.quality_alerts;

    COMMIT TRAN;
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_record_file_manifest
    @source_file_hash CHAR(64),
    @source_file_name NVARCHAR(260),
    @well_uwi         NVARCHAR(100),
    @status           NVARCHAR(32),
    @adf_run_id       NVARCHAR(64) = NULL
AS
BEGIN
    SET NOCOUNT ON;

    MERGE dbo.etl_file_manifest AS tgt
    USING (SELECT @source_file_hash AS source_file_hash) AS src
       ON tgt.source_file_hash = src.source_file_hash
    WHEN MATCHED THEN
        UPDATE SET
            status = @status,
            adf_run_id = @adf_run_id,
            ingested_at_utc = SYSUTCDATETIME()
    WHEN NOT MATCHED THEN
        INSERT (source_file_hash, source_file_name, well_uwi, status, adf_run_id)
        VALUES (@source_file_hash, @source_file_name, @well_uwi, @status, @adf_run_id);
END;
GO
