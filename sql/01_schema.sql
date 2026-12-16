-- =============================================================================
-- DLIS Well Log ETL Pipeline - Azure SQL Database Schema
-- Supports: Incremental file manifest, SCD Type 2 well_metadata, log channels,
--           high-volume log_readings, data contract quality_alerts, & parse audit
-- =============================================================================

IF NOT EXISTS (SELECT 1 FROM sys.schemas WHERE name = N'stg')
BEGIN
    EXEC(N'CREATE SCHEMA stg');
END;
GO

-- 1. Incremental Load Metadata Table (keyed on SHA-256 of NSTA/UKCS DLIS binary)
IF OBJECT_ID(N'dbo.etl_file_manifest', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.etl_file_manifest (
        source_file_hash CHAR(64)       NOT NULL CONSTRAINT PK_etl_file_manifest PRIMARY KEY,
        source_file_name NVARCHAR(260)  NOT NULL,
        well_uwi         NVARCHAR(100)  NOT NULL,
        status           NVARCHAR(32)   NOT NULL,
        adf_run_id       NVARCHAR(64)   NULL,
        ingested_at_utc  DATETIME2(3)   NOT NULL CONSTRAINT DF_manifest_ingested DEFAULT SYSUTCDATETIME()
    );
END;
GO

-- 2. Well Metadata Dimension (SCD Type 2: tracks operator & field changes over time)
IF OBJECT_ID(N'dbo.well_metadata', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.well_metadata (
        well_sk          BIGINT         IDENTITY(1,1) NOT NULL CONSTRAINT PK_well_metadata PRIMARY KEY,
        well_uwi         NVARCHAR(100)  NOT NULL,
        well_name        NVARCHAR(150)  NOT NULL,
        operator         NVARCHAR(150)  NOT NULL,
        field            NVARCHAR(150)  NOT NULL,
        location         NVARCHAR(250)  NOT NULL,
        effective_from   DATETIME2(3)   NOT NULL,
        effective_to     DATETIME2(3)   NULL,
        is_current       BIT            NOT NULL CONSTRAINT DF_well_is_current DEFAULT (1),
        record_hash      CHAR(64)       NOT NULL,
        source_file_hash CHAR(64)       NOT NULL
    );

    CREATE INDEX IX_well_metadata_uwi_current
        ON dbo.well_metadata (well_uwi, is_current)
        INCLUDE (operator, field, record_hash);
END;
GO

-- 3. Log Channels Dimension / Metadata
IF OBJECT_ID(N'dbo.log_channels', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.log_channels (
        channel_sk       BIGINT         IDENTITY(1,1) NOT NULL CONSTRAINT PK_log_channels PRIMARY KEY,
        channel_id       CHAR(16)       NOT NULL,
        well_sk          BIGINT         NOT NULL CONSTRAINT FK_log_channels_well REFERENCES dbo.well_metadata (well_sk),
        well_uwi         NVARCHAR(100)  NOT NULL,
        frame_name       NVARCHAR(64)   NOT NULL,
        channel_name     NVARCHAR(64)   NOT NULL,
        canonical_name   NVARCHAR(64)   NOT NULL,
        long_name        NVARCHAR(255)  NULL,
        unit             NVARCHAR(32)   NOT NULL,
        start_depth      FLOAT          NULL,
        stop_depth       FLOAT          NULL,
        depth_unit       NVARCHAR(16)   NOT NULL,
        data_type        NVARCHAR(32)   NOT NULL,
        dimension        NVARCHAR(32)   NOT NULL,
        null_value       FLOAT          NULL,
        sample_count     INT            NOT NULL,
        valid_count      INT            NOT NULL,
        completeness_pct DECIMAL(5,2)   NOT NULL
    );

    CREATE UNIQUE INDEX UX_log_channels_id
        ON dbo.log_channels (channel_id);

    CREATE INDEX IX_log_channels_well_canonical
        ON dbo.log_channels (well_sk, canonical_name);
END;
GO

-- 4. Log Readings Fact Table
IF OBJECT_ID(N'dbo.log_readings', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.log_readings (
        reading_id       BIGINT         IDENTITY(1,1) NOT NULL CONSTRAINT PK_log_readings PRIMARY KEY,
        channel_sk       BIGINT         NOT NULL CONSTRAINT FK_log_readings_channel REFERENCES dbo.log_channels (channel_sk),
        channel_id       CHAR(16)       NOT NULL,
        measured_depth   FLOAT          NOT NULL,
        value            FLOAT          NULL,
        is_null_sentinel BIT            NOT NULL
    );

    CREATE INDEX IX_log_readings_channel_depth
        ON dbo.log_readings (channel_sk, measured_depth)
        INCLUDE (value, is_null_sentinel);
END;
GO

-- 5. Data Contract Quality Alerts & Schema Drift Breach Audit
IF OBJECT_ID(N'dbo.quality_alerts', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.quality_alerts (
        alert_id         CHAR(16)       NOT NULL CONSTRAINT PK_quality_alerts PRIMARY KEY,
        source_file_name NVARCHAR(260)  NOT NULL,
        source_file_hash CHAR(64)       NOT NULL,
        well_uwi         NVARCHAR(100)  NOT NULL,
        frame_name       NVARCHAR(64)   NOT NULL,
        channel_name     NVARCHAR(64)   NOT NULL,
        rule_name        NVARCHAR(64)   NOT NULL,
        severity         NVARCHAR(16)   NOT NULL,
        message          NVARCHAR(1000) NOT NULL,
        observed_value   NVARCHAR(255)  NOT NULL,
        expected_rule    NVARCHAR(255)  NOT NULL,
        detected_at_utc  DATETIME2(3)   NOT NULL
    );

    CREATE INDEX IX_quality_alerts_severity_time
        ON dbo.quality_alerts (severity, detected_at_utc DESC);
END;
GO

-- 6. Frame-Level Parse Telemetry
IF OBJECT_ID(N'dbo.dlis_parse_audit', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.dlis_parse_audit (
        audit_id           BIGINT        IDENTITY(1,1) NOT NULL CONSTRAINT PK_dlis_parse_audit PRIMARY KEY,
        file_name          NVARCHAR(260) NOT NULL,
        file_hash          CHAR(64)      NOT NULL,
        logical_file_index INT           NOT NULL,
        frame_index        INT           NOT NULL,
        frame_name         NVARCHAR(64)  NOT NULL,
        status             NVARCHAR(16)  NOT NULL,
        error_type         NVARCHAR(128) NOT NULL,
        error_message      NVARCHAR(1000) NOT NULL,
        row_count          INT           NOT NULL,
        audited_at_utc     DATETIME2(3)  NOT NULL
    );
END;
GO

-- =============================================================================
-- Staging Tables (ADF Copy Activity targets from ADLS Gen2 Parquet files)
-- =============================================================================
IF OBJECT_ID(N'stg.well_metadata', N'U') IS NULL
BEGIN
    CREATE TABLE stg.well_metadata (
        well_uwi         NVARCHAR(100) NOT NULL,
        well_name        NVARCHAR(150) NOT NULL,
        operator         NVARCHAR(150) NOT NULL,
        field            NVARCHAR(150) NOT NULL,
        location         NVARCHAR(250) NOT NULL,
        source_file_name NVARCHAR(260) NOT NULL,
        source_file_hash CHAR(64)      NOT NULL,
        logical_file_id  NVARCHAR(100) NOT NULL,
        ingested_at_utc  NVARCHAR(64)  NOT NULL
    );
END;
GO

IF OBJECT_ID(N'stg.log_channels', N'U') IS NULL
BEGIN
    CREATE TABLE stg.log_channels (
        channel_id       CHAR(16)      NOT NULL,
        well_uwi         NVARCHAR(100) NOT NULL,
        frame_name       NVARCHAR(64)  NOT NULL,
        channel_name     NVARCHAR(64)  NOT NULL,
        canonical_name   NVARCHAR(64)  NOT NULL,
        long_name        NVARCHAR(255) NULL,
        unit             NVARCHAR(32)  NOT NULL,
        start_depth      FLOAT         NULL,
        stop_depth       FLOAT         NULL,
        depth_unit       NVARCHAR(16)  NOT NULL,
        data_type        NVARCHAR(32)  NOT NULL,
        dimension        NVARCHAR(32)  NOT NULL,
        null_value       FLOAT         NULL,
        sample_count     INT           NOT NULL,
        valid_count      INT           NOT NULL,
        completeness_pct FLOAT         NOT NULL
    );
END;
GO

IF OBJECT_ID(N'stg.log_readings', N'U') IS NULL
BEGIN
    CREATE TABLE stg.log_readings (
        channel_id       CHAR(16)      NOT NULL,
        well_uwi         NVARCHAR(100) NOT NULL,
        frame_name       NVARCHAR(64)  NOT NULL,
        measured_depth   FLOAT         NOT NULL,
        value            FLOAT         NULL,
        is_null_sentinel BIT           NOT NULL
    );
END;
GO

IF OBJECT_ID(N'stg.quality_alerts', N'U') IS NULL
BEGIN
    CREATE TABLE stg.quality_alerts (
        alert_id         CHAR(16)       NOT NULL,
        source_file_name NVARCHAR(260)  NOT NULL,
        source_file_hash CHAR(64)       NOT NULL,
        well_uwi         NVARCHAR(100)  NOT NULL,
        frame_name       NVARCHAR(64)   NOT NULL,
        channel_name     NVARCHAR(64)   NOT NULL,
        rule_name        NVARCHAR(64)   NOT NULL,
        severity         NVARCHAR(16)   NOT NULL,
        message          NVARCHAR(1000) NOT NULL,
        observed_value   NVARCHAR(255)  NOT NULL,
        expected_rule    NVARCHAR(255)  NOT NULL,
        detected_at_utc  NVARCHAR(64)   NOT NULL
    );
END;
GO
