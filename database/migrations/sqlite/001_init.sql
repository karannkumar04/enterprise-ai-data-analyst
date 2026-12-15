-- Initial schema (SQLite, for tests and local evaluation)
CREATE TABLE IF NOT EXISTS datasets (
  id CHAR(32) PRIMARY KEY,
  name VARCHAR(200) NOT NULL,
  original_filename VARCHAR(255) NOT NULL,
  file_type VARCHAR(10) NOT NULL,
  sheet_name VARCHAR(200) NULL,
  size_bytes BIGINT NOT NULL,
  sha256 CHAR(64) NOT NULL,
  created_at TEXT NOT NULL
);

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
  profile_json TEXT NOT NULL,
  quality_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  CONSTRAINT uq_version UNIQUE (dataset_id, version_no),
  CONSTRAINT ck_version_kind CHECK (kind IN ('raw', 'cleaned')),
  CONSTRAINT fk_version_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
);

CREATE TABLE IF NOT EXISTS cleaning_plans (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  source_version_id CHAR(32) NOT NULL,
  result_version_id CHAR(32) NULL,
  status VARCHAR(12) NOT NULL,
  operations_json TEXT NOT NULL,
  preview_json TEXT NOT NULL,
  approved_operations_json TEXT NULL,
  created_at TEXT NOT NULL,
  decided_at TEXT NULL,
  CONSTRAINT ck_plan_status CHECK (status IN ('pending', 'applying', 'applied', 'rejected', 'failed')),
  CONSTRAINT fk_plan_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id),
  CONSTRAINT fk_plan_source FOREIGN KEY (source_version_id) REFERENCES dataset_versions (id)
);

CREATE TABLE IF NOT EXISTS cleaning_logs (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  plan_id CHAR(32) NOT NULL,
  source_version_id CHAR(32) NOT NULL,
  result_version_id CHAR(32) NOT NULL,
  step_no INT NOT NULL,
  operation VARCHAR(40) NOT NULL,
  column_name VARCHAR(255) NULL,
  params_json TEXT NOT NULL,
  risk VARCHAR(10) NOT NULL,
  description VARCHAR(600) NOT NULL,
  affected_count INT NOT NULL,
  created_at TEXT NOT NULL,
  CONSTRAINT fk_log_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id),
  CONSTRAINT fk_log_plan FOREIGN KEY (plan_id) REFERENCES cleaning_plans (id)
);

CREATE TABLE IF NOT EXISTS analyses (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  version_id CHAR(32) NOT NULL,
  kind VARCHAR(20) NOT NULL,
  title VARCHAR(300) NOT NULL,
  params_json TEXT NOT NULL,
  result_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  CONSTRAINT fk_analysis_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
);

CREATE TABLE IF NOT EXISTS conversations (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  version_id CHAR(32) NOT NULL,
  title VARCHAR(200) NOT NULL,
  created_at TEXT NOT NULL,
  CONSTRAINT fk_conversation_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
);

CREATE TABLE IF NOT EXISTS messages (
  id CHAR(32) PRIMARY KEY,
  conversation_id CHAR(32) NOT NULL,
  seq INT NOT NULL,
  sender VARCHAR(10) NOT NULL,
  content TEXT NOT NULL,
  evidence_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  CONSTRAINT uq_message UNIQUE (conversation_id, seq),
  CONSTRAINT fk_message_conversation FOREIGN KEY (conversation_id) REFERENCES conversations (id)
);

CREATE TABLE IF NOT EXISTS reports (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NOT NULL,
  version_id CHAR(32) NOT NULL,
  title VARCHAR(200) NOT NULL,
  format VARCHAR(5) NOT NULL,
  file_path VARCHAR(400) NOT NULL,
  size_bytes BIGINT NOT NULL,
  params_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  CONSTRAINT fk_report_dataset FOREIGN KEY (dataset_id) REFERENCES datasets (id)
);

CREATE TABLE IF NOT EXISTS activity_log (
  id CHAR(32) PRIMARY KEY,
  dataset_id CHAR(32) NULL,
  kind VARCHAR(30) NOT NULL,
  message VARCHAR(500) NOT NULL,
  details_json TEXT NOT NULL,
  created_at TEXT NOT NULL
);
