import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
CONFIG = tomllib.loads((ROOT / "config" / "phase3.toml").read_text(encoding="utf-8"))
POLICY = CONFIG["forecast"]
