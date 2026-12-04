import argparse
import json
from pathlib import Path

from .linking import build_index
from .mapping_eval import evaluate_mapping
from .taxonomy import compile_taxonomy

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build the versioned ESCO skill index and evaluate retrieval")
    parser.add_argument("--scope", choices=("phase1", "linked", "full"), default="linked")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--concepts-only", action="store_true")
    args = parser.parse_args()
    folder = compile_taxonomy(args.scope, args.output)
    if args.concepts_only:
        print(folder)
    else:
        version = build_index(folder)
        result = evaluate_mapping(folder)
        print(json.dumps({"index": version, "threshold": result["threshold"], "test": result["test"]}, indent=2))
