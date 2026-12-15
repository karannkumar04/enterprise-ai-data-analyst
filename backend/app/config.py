"""Settings, read from environment variables (or the project's .env file)."""
import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class Settings:
    db_engine: str = field(default_factory=lambda: os.getenv("DB_ENGINE", "mysql").strip().lower())
    sqlite_path: str = field(default_factory=lambda: os.getenv("SQLITE_PATH", str(ROOT / "storage" / "local.db")))
    mysql_host: str = field(default_factory=lambda: os.getenv("MYSQL_HOST", "127.0.0.1"))
    mysql_port: int = field(default_factory=lambda: int(os.getenv("MYSQL_PORT", "3306")))
    mysql_user: str = field(default_factory=lambda: os.getenv("MYSQL_USER", "analyst"))
    mysql_password: str = field(default_factory=lambda: os.getenv("MYSQL_PASSWORD", ""), repr=False)
    mysql_database: str = field(default_factory=lambda: os.getenv("MYSQL_DATABASE", "ai_data_analyst"))
    storage_dir: Path = field(default_factory=lambda: Path(os.getenv("STORAGE_DIR", str(ROOT / "storage"))))
    anthropic_api_key: str = field(default_factory=lambda: os.getenv("ANTHROPIC_API_KEY", "").strip(), repr=False)
    anthropic_model: str = field(default_factory=lambda: os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5").strip())
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "25")))
    max_rows: int = field(default_factory=lambda: int(os.getenv("MAX_ROWS", "300000")))
    max_columns: int = field(default_factory=lambda: int(os.getenv("MAX_COLUMNS", "200")))
    date_dayfirst: bool = field(default_factory=lambda: _bool("DATE_DAYFIRST", True))


settings = Settings()
MIGRATIONS_DIR = ROOT / "database" / "migrations"
FRONTEND_DIST = ROOT / "frontend" / "dist"
