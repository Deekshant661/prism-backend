import os
from pathlib import Path

from pydantic_settings import BaseSettings
from dotenv import load_dotenv

# Load .env file from project root

env_path = Path(__file__).resolve().parent.parent / ".env"
load_dotenv(dotenv_path=env_path)

class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    DATABASE_URL: str = os.getenv("DATABASE_URL")
    UPLOAD_DIR: str = "./uploads"
    LOG_LEVEL: str = "INFO"

    # Derived paths
    @property
    def factsheets_dir(self) -> Path:
        return Path(self.UPLOAD_DIR) / "factsheets"

    @property
    def nav_csvs_dir(self) -> Path:
        return Path(self.UPLOAD_DIR) / "nav_csvs"

    def ensure_upload_dirs(self) -> None:
        """Create upload directories if they don't exist."""
        self.factsheets_dir.mkdir(parents=True, exist_ok=True)
        self.nav_csvs_dir.mkdir(parents=True, exist_ok=True)

if not os.getenv("DATABASE_URL"):
    raise RuntimeError(
        "DATABASE_URL is not set. Copy .env.example to .env and set it, "
        "e.g. postgresql+asyncpg://user:pass@localhost:5432/prism"
    )

settings = Settings()

