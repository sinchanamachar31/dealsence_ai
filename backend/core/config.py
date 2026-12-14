
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"


class Settings:
    app_env: str = os.getenv("APP_ENV", "development")

    sim_database_url: str = os.getenv(
        "SIM_DATABASE_URL",
        "sqlite:///./.local/dealsense-data/dealsense_sim.dev.db",
    )

    cors_origins: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000",
        ).split(",")
        if origin.strip()
    ]

    secret_key: str = os.getenv(
        "SECRET_KEY",
        "development-secret-key-change-before-production",
    )

    algorithm: str = "HS256"

    access_token_expire_minutes: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60")
    )

    static_dir: Path = BACKEND_ROOT / "static"

    preload_ai_engine: bool = (
        os.getenv("DEALSENSE_PRELOAD_AI", "false").strip().lower() in {"1", "true", "yes", "on"}
    )


settings = Settings()
