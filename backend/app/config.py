from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def _env_path(name: str, default: Path) -> Path:
    value = os.getenv(name)
    if value:
        return Path(value).expanduser().resolve()
    return default


@dataclass(slots=True)
class Settings:
    app_name: str = "IENIM Schedule Builder API"
    api_prefix: str = "/api"
    database_url: str = os.getenv(
        "DATABASE_URL",
        f"sqlite:///{(ROOT / 'runs' / 'web_mvp.sqlite3').as_posix()}",
    )
    redis_url: str = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    storage_dir: Path = _env_path("STORAGE_DIR", ROOT / "runs" / "web_storage")
    cors_origins: list[str] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.cors_origins is None:
            raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
            self.cors_origins = [item.strip() for item in raw.split(",") if item.strip()]
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        # Ensure SQLite parent dir exists for default/local file URLs.
        if self.database_url.startswith("sqlite:///"):
            db_path = self.database_url.removeprefix("sqlite:///")
            # Handle sqlite:////abs/path and relative paths.
            if db_path and not db_path.startswith(":memory:"):
                Path(db_path).parent.mkdir(parents=True, exist_ok=True)


settings = Settings()
