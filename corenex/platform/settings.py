import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def secret(name):
    file = os.getenv(f"{name}_FILE")
    return Path(file).read_text(encoding="utf-8").strip() if file else os.getenv(name)


@dataclass(frozen=True)
class Settings:
    mode: str
    dsn: str | None
    session_seconds: int = 3600

    @classmethod
    def load(cls):
        mode = os.getenv("CORENEX_MODE", "development")
        if mode not in {"development", "demonstration", "production"}:
            raise ValueError("Invalid CORENEX_MODE")
        return cls(mode, secret("CORENEX_APP_DSN"))
