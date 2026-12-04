"""Phase 1 command line entry point."""

import argparse
import json
import logging
import os
from pathlib import Path

from . import database, pipeline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("config/phase1.toml"))
    parser.add_argument("--root", type=Path, default=Path("data"))
    parser.add_argument("command", choices=(
        "acquire", "build", "migrate", "load", "flow", "benchmark", "track",
    ))
    parser.add_argument("--with-db", action="store_true", help="load PostgreSQL in the Prefect flow")
    args = parser.parse_args()
    dsn = os.getenv("CORENEX_DATABASE_URL")
    if (args.command in {"load", "migrate"} or args.with_db) and not dsn:
        parser.error("set CORENEX_DATABASE_URL in the process environment")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.command == "acquire":
        pipeline.acquire(args.config, args.root)
    elif args.command == "build":
        pipeline.build(args.config, args.root)
    elif args.command == "benchmark":
        pipeline.acquire(args.config, args.root, "benchmark")
        report = pipeline.validate_benchmark(args.config, args.root)
        print(report)
        details = json.loads(report.read_text(encoding="utf-8"))
        if any(item["quality"]["label_validation"] == "review_required" for item in details.values()):
            parser.exit(1, "SkillSpan label validation requires review of orphan I tags. See the report.\n")
    elif args.command == "migrate":
        database.migrate(dsn)
    elif args.command == "load":
        print(database.load(dsn, args.root / "processed"))
    elif args.command == "flow":
        from .orchestration import phase1

        print(phase1(args.config, args.root, with_db=args.with_db))
    else:
        from .tracking import record

        print(record(args.root / "processed"))


if __name__ == "__main__":
    main()
