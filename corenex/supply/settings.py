import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LOCAL = ROOT / "data" / "phase4-local"
PUBLIC = ROOT / "data" / "phase4-public"
POLICY = tomllib.loads((ROOT / "config" / "phase4.toml").read_text(encoding="utf-8"))["policy"]
