-- Initial schema (MySQL 8)
CREATE TABLE IF NOT EXISTS datasets (
  id CHAR(32) PRIMARY KEY,
  name VARCHAR(200) NOT NULL,
  original_filename VARCHAR(255) NOT NULL,
  file_type VARCHAR(10) NOT NULL,
  sheet_name VARCHAR(200) NULL,
  size_bytes BIGINT NOT NULL,
  sha256 CHAR(64) NOT NULL,
  created_at DATETIME(6) NOT NULL,
  INDEX ix_datasets_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- version_no 0 is always the raw upload; cleaned versions count up from 1
CREATE TABLE IF NOT EXISTS dataset_versions (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  version_no INT NOT NULL,
  kind VARCHAR(10) NOT NULL,
  source_version_id CHAR(32) NULL,
  file_path VARCHAR(400) NOT NULL,
  row_count INT NOT NULL,
  column_count INT NOT NULL,
  quality_score DOUBLE NOT NULL,
  profile_json JSON NOT NULL,
  quality_json JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  CONSTRAINT uq_version UNIQUE (dataset_id, version_no),
  CONSTRAINT ck_version_kind CHECK (kind IN ('raw', 'cleaned')),
  CONSTRAINT fk_version_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS cleaning_plans (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  source_version_id CHAR(32) NOT NULL,
  result_version_id CHAR(32) NULL,
  status VARCHAR(12) NOT NULL,
  operations_json JSON NOT NULL,
  preview_json JSON NOT NULL,
  approved_operations_json JSON NULL,
  created_at DATETIME(6) NOT NULL,
  decided_at DATETIME(6) NULL,
  CONSTRAINT ck_plan_status CHECK (status IN ('pending', 'applying', 'applied', 'rejected', 'failed')),
  CONSTRAINT fk_plan_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id),
  CONSTRAINT fk_plan_source FOREIGN KEY (source_version_id) REFERENCES dataset_versions (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS cleaning_logs (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  plan_id CHAR(32) NOT NULL,
  source_version_id CHAR(32) NOT NULL,
  result_version_id CHAR(32) NOT NULL,
  step_no INT NOT NULL,
  operation VARCHAR(40) NOT NULL,
  column_name VARCHAR(255) NULL,
  params_json JSON NOT NULL,
  risk VARCHAR(10) NOT NULL,
  description VARCHAR(600) NOT NULL,
  affected_count INT NOT NULL,
  created_at DATETIME(6) NOT NULL,
  CONSTRAINT fk_log_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id),
  CONSTRAINT fk_log_plan FOREIGN KEY (plan_id) REFERENCES cleaning_plans (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS analyses (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  version_id CHAR(32) NOT NULL,
  kind VARCHAR(20) NOT NULL,
  title VARCHAR(300) NOT NULL,
  params_json JSON NOT NULL,
  result_json JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  CONSTRAINT fk_analysis_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS conversations (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  version_id CHAR(32) NOT NULL,
  title VARCHAR(200) NOT NULL,
  created_at DATETIME(6) NOT NULL,
  CONSTRAINT fk_conversation_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS messages (
  id CHAR(32) PRIMARY KEY,
  conversation_id CHAR(32) NOT NULL,
  seq INT NOT NULL,
  sender VARCHAR(10) NOT NULL,
  content MEDIUMTEXT NOT NULL,
  evidence_json JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  CONSTRAINT uq_message UNIQUE (conversation_id, seq),
  CONSTRAINT fk_message_conversation FOREIGN KEY (conversation_id) REFERENCES conversations (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS reports (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  version_id CHAR(32) NOT NULL,
  title VARCHAR(200) NOT NULL,
  format VARCHAR(5) NOT NULL,
  file_path VARCHAR(400) NOT NULL,
  size_bytes BIGINT NOT NULL,
  params_json JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  CONSTRAINT fk_report_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS activity_log (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NULL,
  kind VARCHAR(30) NOT NULL,
  message VARCHAR(500) NOT NULL,
  details_json JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  INDEX ix_activity_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
