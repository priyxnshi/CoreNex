import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
LOCAL = DATA / "phase2-local"
REGISTRY = ROOT / "config" / "phase1.toml"
CONFIG = tomllib.loads((ROOT / "config" / "phase2.toml").read_text(encoding="utf-8"))
