-- Immutable SQLite baseline reviewed 2026-08-28. No application ORM imports.
-- Future schema changes require a new revision, not edits to this snapshot.
CREATE TABLE admin_users (
    id INTEGER NOT NULL, username VARCHAR(64) NOT NULL,
    password_hash VARCHAR(256) NOT NULL, role VARCHAR(32) NOT NULL,
    created_at DATETIME NOT NULL, PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_admin_users_username ON admin_users (username);
CREATE TABLE dataset_releases (
    id VARCHAR(64) NOT NULL, name VARCHAR(256) NOT NULL,
    created_at DATETIME NOT NULL, is_active BOOLEAN NOT NULL,
    source_hashes JSON NOT NULL, policies JSON NOT NULL, summary JSON NOT NULL,
    PRIMARY KEY (id)
);
CREATE TABLE functional_features (
    id INTEGER NOT NULL, feature_type VARCHAR(64) NOT NULL,
    feature_id VARCHAR(128) NOT NULL, feature_name VARCHAR(512),
    stratification VARCHAR(512) NOT NULL, raw_name VARCHAR(1024) NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_functional_feature_type_id_stratification
        UNIQUE (feature_type, feature_id, stratification)
);
CREATE INDEX ix_functional_features_feature_id ON functional_features (feature_id);
CREATE INDEX ix_functional_features_feature_type ON functional_features (feature_type);
CREATE TABLE samples (
    id INTEGER NOT NULL, sample_id VARCHAR(64) NOT NULL,
    province VARCHAR(64), region VARCHAR(64), dynasty VARCHAR(64),
    period VARCHAR(64), estimated_year INTEGER, sex VARCHAR(32),
    subsistence_pattern VARCHAR(64), site_name VARCHAR(128),
    latitude FLOAT, longitude FLOAT, source VARCHAR(256), PRIMARY KEY (id)
);
CREATE INDEX ix_samples_dynasty ON samples (dynasty);
CREATE INDEX ix_samples_province ON samples (province);
CREATE INDEX ix_samples_region ON samples (region);
CREATE UNIQUE INDEX ix_samples_sample_id ON samples (sample_id);
CREATE INDEX ix_samples_sex ON samples (sex);
CREATE INDEX ix_samples_subsistence_pattern ON samples (subsistence_pattern);
CREATE TABLE taxa (
    id INTEGER NOT NULL, taxid VARCHAR(32) NOT NULL, name VARCHAR(256) NOT NULL,
    lvl_type VARCHAR(8) NOT NULL, rank VARCHAR(32) NOT NULL, PRIMARY KEY (id),
    CONSTRAINT uq_taxon_taxid_name_rank UNIQUE (taxid, name, rank)
);
CREATE INDEX ix_taxa_name ON taxa (name);
CREATE INDEX ix_taxa_rank ON taxa (rank);
CREATE INDEX ix_taxa_taxid ON taxa (taxid);
CREATE TABLE admin_sessions (
    id INTEGER NOT NULL, token_hash VARCHAR(128) NOT NULL,
    user_id INTEGER NOT NULL, created_at DATETIME NOT NULL,
    expires_at DATETIME NOT NULL, PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES admin_users (id) ON DELETE CASCADE
);
CREATE UNIQUE INDEX ix_admin_sessions_token_hash ON admin_sessions (token_hash);
CREATE TABLE admin_uploads (
    id INTEGER NOT NULL, original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL, path VARCHAR(512) NOT NULL,
    content_type VARCHAR(128), size_bytes INTEGER NOT NULL,
    data_type VARCHAR(64) NOT NULL, uploaded_by INTEGER NOT NULL,
    created_at DATETIME NOT NULL, PRIMARY KEY (id),
    FOREIGN KEY(uploaded_by) REFERENCES admin_users (id) ON DELETE SET NULL
);
CREATE TABLE audit_logs (
    id INTEGER NOT NULL, user_id INTEGER, username VARCHAR(64),
    action VARCHAR(64) NOT NULL, target_type VARCHAR(64), target_id VARCHAR(128),
    status VARCHAR(32) NOT NULL, detail TEXT, created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES admin_users (id) ON DELETE SET NULL
);
CREATE INDEX ix_audit_logs_action ON audit_logs (action);
CREATE INDEX ix_audit_logs_target_id ON audit_logs (target_id);
CREATE INDEX ix_audit_logs_target_type ON audit_logs (target_type);
CREATE INDEX ix_audit_logs_username ON audit_logs (username);
CREATE TABLE backup_jobs (
    id INTEGER NOT NULL, status VARCHAR(32) NOT NULL, action VARCHAR(32) NOT NULL,
    filename VARCHAR(255) NOT NULL, path VARCHAR(512) NOT NULL,
    size_bytes INTEGER NOT NULL, message TEXT, created_by INTEGER NOT NULL,
    created_at DATETIME NOT NULL, PRIMARY KEY (id),
    FOREIGN KEY(created_by) REFERENCES admin_users (id) ON DELETE SET NULL
);
CREATE TABLE sample_evidence (
    sample_id INTEGER NOT NULL, dataset_id VARCHAR(64) NOT NULL,
    estimated_year_raw VARCHAR(256) NOT NULL, date_status VARCHAR(64) NOT NULL,
    total_fragments INTEGER NOT NULL, classified_fragments INTEGER NOT NULL,
    flags JSON NOT NULL, sheet2 JSON NOT NULL, sheet1 JSON NOT NULL,
    PRIMARY KEY (sample_id),
    FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE CASCADE,
    FOREIGN KEY(dataset_id) REFERENCES dataset_releases (id)
);
CREATE INDEX ix_sample_evidence_dataset_id ON sample_evidence (dataset_id);
CREATE TABLE taxonomy_abundance (
    id INTEGER NOT NULL, sample_id INTEGER NOT NULL, taxon_id INTEGER NOT NULL,
    reads_all FLOAT NOT NULL, reads_lvl FLOAT NOT NULL,
    relative_abundance_all FLOAT NOT NULL, relative_abundance_lvl FLOAT NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE CASCADE,
    FOREIGN KEY(taxon_id) REFERENCES taxa (id) ON DELETE CASCADE
);
CREATE INDEX ix_ta_sample_taxon ON taxonomy_abundance (sample_id, taxon_id);
CREATE INDEX ix_ta_taxon_sample ON taxonomy_abundance (taxon_id, sample_id);
CREATE INDEX ix_taxonomy_abundance_sample_id ON taxonomy_abundance (sample_id);
CREATE INDEX ix_taxonomy_abundance_taxon_id ON taxonomy_abundance (taxon_id);
CREATE TABLE data_import_jobs (
    id INTEGER NOT NULL, upload_id INTEGER NOT NULL, data_type VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL, message TEXT, field_mapping TEXT,
    log_path VARCHAR(512), error_report_path VARCHAR(512), created_by INTEGER NOT NULL,
    created_at DATETIME NOT NULL, completed_at DATETIME, PRIMARY KEY (id),
    FOREIGN KEY(upload_id) REFERENCES admin_uploads (id) ON DELETE CASCADE,
    FOREIGN KEY(created_by) REFERENCES admin_users (id) ON DELETE SET NULL
);
CREATE TABLE functional_abundance (
    id INTEGER NOT NULL, sample_id INTEGER NOT NULL, feature_id INTEGER NOT NULL,
    abundance FLOAT NOT NULL, source_upload_id INTEGER NOT NULL, PRIMARY KEY (id),
    FOREIGN KEY(sample_id) REFERENCES samples (id) ON DELETE CASCADE,
    FOREIGN KEY(feature_id) REFERENCES functional_features (id) ON DELETE CASCADE,
    FOREIGN KEY(source_upload_id) REFERENCES admin_uploads (id) ON DELETE CASCADE
);
CREATE INDEX ix_functional_abundance_feature_id ON functional_abundance (feature_id);
CREATE INDEX ix_functional_abundance_sample_id ON functional_abundance (sample_id);
CREATE INDEX ix_functional_abundance_source_upload_id ON functional_abundance (source_upload_id);
